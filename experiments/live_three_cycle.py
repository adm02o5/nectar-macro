"""One opt-in, safeguarded live verification run; no changes to saved settings."""
import argparse
from collections import deque
from contextlib import ExitStack
from pathlib import Path
import json
import os
import queue
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cv2
import main
import navigation
import pine
import plans
import quests
import startup
import vision
from isolated import Remote, Session, linked_games
from landing_probe import LandingProbe


class Done(Exception):
    pass


class CycleLedger:
    def __init__(self, target=3, field=pine.NAME):
        self.field=field
        self.done = []
        self.target = target
        self.item = {}

    def event(self, msg):
        if msg == "Возрождение у улья":
            self.item = {}
        if msg.startswith(("Вижу синие цветы", "Поле подтверждено • Pine Tree Forest")):
            self.item["field"] = True
        if self.field=="Dandelion Field" and msg=="Поле по ориентирам • "+self.field:
            self.item.update(field=True,name=self.field,aligned_observations=2)
        if msg=="Поле подтверждено • "+self.field:
            self.item["field"]=True
            self.item["name"]=self.field
            self.item["field_notice"]=True
        if msg.startswith("Рюкзак ") and msg.endswith("%"):
            amount = float(msg.removeprefix("Рюкзак ").removesuffix("%"))
            self.item["peak_percent"] = max(amount, self.item.get("peak_percent", 0.))
        if msg in ("Порог заполнения", "Лимит времени", "Лимит кругов"):
            self.item["gather_end"] = msg
        if msg.startswith("Возврат и конвертация"):
            self.item["returning"] = True
        if msg.startswith("Цикл "):
            fields = ("field", "gather_end", "own_hive", "empty_after", "returning")
            match = re.match(r"^Цикл ([0-9]+) завершён", msg)
            if (not match or int(match[1]) != len(self.done) + 1
                    or not all(self.item.get(key) for key in fields)
                    or not (self.item.get("pollen_before", 0) > 0
                            or self.item.get("peak_percent", 0) > 0)):
                raise RuntimeError("Application reported a cycle without all independent checkpoints")
            self.done.append(self.item.copy())
            if len(self.done) == self.target:
                raise Done


class ShadowSink:
    """One daemon; frames are copied once, only scores are retained, never read by control."""
    def __init__(self, enabled):
        self.scorer = None
        self.q = queue.Queue(maxsize=3)
        self.done = threading.Event()
        self.offers = 0
        self.phase_offers = {}
        self.error = None
        self.thread = None
        if enabled:
            from experiments.pine_landing_v1.shadow_score import ShadowScorer
            self.scorer = ShadowScorer(max_records=32)
            self.thread = threading.Thread(target=self._work, name="shadow-score", daemon=True)
            self.thread.start()

    def _work(self):
        while not (self.done.is_set() and self.q.empty()):
            try:
                frame, stage, elapsed = self.q.get(timeout=.15)
            except queue.Empty:
                continue
            try:
                self.scorer.observe(frame, stage=stage, elapsed_s=elapsed)
            except Exception as exc:
                self.error = type(exc).__name__
                self.done.set()
                return

    def offer(self, frame, stage, elapsed, cycle):
        key = (cycle, stage)
        budget = 2 if stage == "return_recovery" else 1
        if not self.scorer or self.error or self.offers >= 32 or self.phase_offers.get(key,0)>=budget or self.q.full():
            return
        try:
            self.q.put_nowait((frame.copy(), stage, elapsed))
        except queue.Full:
            return
        self.offers += 1
        self.phase_offers[key] = self.phase_offers.get(key,0) + 1

    def export(self, directory):
        if not self.thread:
            return
        self.done.set()
        self.thread.join(1.)
        if self.thread.is_alive():
            return
        try:
            data=self.scorer.to_json()
            if not isinstance(data,str):
                data=json.dumps(data,ensure_ascii=False,indent=2)
            (directory/"shadow-scores.json").write_text(data+"\n",encoding="utf-8")
        except Exception as exc:
            self.error=type(exc).__name__


def sober_ids():
    raw=subprocess.check_output(["flatpak","ps","--columns=instance,pid,application"],
                                text=True,timeout=5)
    return {c[0] for line in raw.splitlines()
            if len(c:=line.split())==3 and c[2]=="org.vinegarhq.Sober"}


def preflight(runtime):
    active=sober_ids()
    if active or any(p.is_socket() for p in runtime.glob("bee-*/game.sock")):
        raise RuntimeError("Existing Sober/private macro session, not touched")


def load_plan(gather_cap):
    cfg=json.loads((ROOT/"config.json").read_text(encoding="utf-8"))
    cfg["plan"]=json.loads((ROOT/"plans.json").read_text(encoding="utf-8"))
    if plans.validate(cfg["plan"])!=[pine.NAME] or plans.active(cfg["plan"],False):
        raise RuntimeError("Expected saved Pine-only plan with no side tasks")
    if not cfg["calibrated"] or cfg.get("quest_mode"):
        raise RuntimeError("Unsupported saved configuration")
    if cfg["plan"][pine.NAME]["back"]!=pine.BACK:
        raise RuntimeError("Unexpected custom return route")
    field=cfg["plan"][pine.NAME]
    saved=field["minutes"]
    field["minutes"]=min(saved,gather_cap) if saved>0 else gather_cap
    cfg["output"]=""
    return cfg


def count_passes(frame, upsample_first=False):
    digits=r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
    fraction=rf"({digits})\s*/\s*({digits})"
    pairs=[]
    crop=frame[31:50,700:910]
    if upsample_first:
        crop=cv2.resize(crop,None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC)
    for threshold in (125,165):
        mask=cv2.inRange(crop,(threshold,)*3,(255,)*3)
        if not upsample_first:
            mask=cv2.resize(mask,None,fx=4,fy=4,interpolation=cv2.INTER_NEAREST)
        pad=cv2.copyMakeBorder(255-mask,16,16,16,16,cv2.BORDER_CONSTANT,value=255)
        text=quests.ocr(pad,7)
        if upsample_first:
            match=re.fullmatch(fraction,text.strip())
            hits=[match.groups()] if match else []
        else:
            hits=re.findall(rf"(?<![0-9,]){fraction}(?![0-9,])",text)
        values=[tuple(int(word.replace(",","")) for word in result) for result in hits]
        pairs.append(values[0] if len(values)==1 and 0<=values[0][0]<=values[0][1]
                     and (values[0][0]>0 or values[0][1]>=100) else None)
    return tuple(pairs)


def agreeing_count(pairs):
    return pairs[0] if pairs[0] is not None and pairs[0]==pairs[1] else None


def strict_count(frame):
    # Existing Reset safety reads exactly the original preprocessing and consensus.
    return agreeing_count(count_passes(frame))


def positive_honey_read(frame, original):
    """Experimental corroboration for old-pollen conversion only, never Reset."""
    existing=[pair for pair in original if pair is not None]
    if (len(existing)!=1 or existing[0][0]<=0 or pine.empty(frame)
            or not pine.hint(frame,"honey") or pine.hint(frame,"stop")
            or optical_prompt(frame)!="Make Honey"):
        return None
    alternative=agreeing_count(count_passes(frame,upsample_first=True))
    return alternative if alternative==existing[0] else None

def overcap_honey_read(frame, original):
    """A separate old-pollen Make Honey exception. Never used to permit Reset."""
    if (any(pair is not None for pair in original) or pine.empty(frame)
            or not pine.hint(frame,"honey") or pine.hint(frame,"idle")
            or pine.hint(frame,"stop") or optical_prompt(frame)!="Make Honey"):
        return None
    from experiments.overcap_honey import read_overcap
    return read_overcap(frame)


def optical_prompt(frame):
    region=frame[57:153,420:860]
    light=cv2.inRange(region,(173,)*3,(255,)*3)
    red=cv2.inRange(cv2.cvtColor(region,cv2.COLOR_BGR2HSV),(0,95,95),(17,255,255))
    label=re.sub(r"[^a-z]","",quests.ocr(cv2.resize(255-(light|red),None,fx=2,fy=2),11).lower())
    if "stopmakinghoney" in label:
        return "Stop Making Honey"
    if "makehoney" in label:
        return "Make Honey"
    return None


def stationary_preflight(io, sample, clock=time.monotonic):
    """At most eight fresh reads; never actuates a key or acts on unknown state."""
    until=clock()+7.0
    previous=None
    for i in range(8):
        if i:
            if clock()>=until: break
            io.hold("",.55)
        evidence=sample()
        count=evidence["count"]
        positive=count is not None and count[0]>0
        state=None
        if evidence["empty"] and not positive:
            state=("empty",None)
        elif positive and not evidence["empty"] and evidence["honey"] and not evidence["stop"]:
            state=("old-pollen",count)
        if state is not None and state==previous:
            return state[0]
        previous=state
    return None


def main_test(args):
    runtime=Path(os.environ["XDG_RUNTIME_DIR"])
    if runtime.stat().st_uid!=os.getuid():
        raise RuntimeError("Wrong runtime directory")
    cfg=load_plan(args.gather_cap)
    npc_test=getattr(args,"black_bear",False)
    npc_confirmed=False
    quest_progress=getattr(args,"quest_progress",False)
    quest_checked=False
    field_name=getattr(args,"field",pine.NAME)
    target=getattr(args,"pine_cycles",3) if field_name==pine.NAME else 1
    if npc_test:
        if field_name!=pine.NAME or not args.visible:
            raise ValueError("Black Bear is a separate visible test")
        if cfg["npc"]!="Black Bear" or cfg["npc_path"]!=plans.parse(quests.BLACK_ROUTE):
            raise ValueError("Expected built-in Black Bear path")
        cfg["hive"]=2
        target=0
    if field_name!=pine.NAME:
        if field_name not in navigation.BACK:
            raise ValueError("Unexpected field")
        if field_name=="Sunflower Field":cfg["hive"]=2
        cfg["plan"][pine.NAME]["enabled"]=False
        candidate=cfg["plan"][field_name]
        candidate.update(enabled=True,minutes=args.gather_cap)
        if (candidate["route"]!=navigation.OUT[field_name] or
                candidate["back"]!=navigation.BACK[field_name] or plans.validate(cfg["plan"])!=[field_name]):
            raise ValueError("Saved route does not match built-in field")
    preflight(runtime)
    if not args.run_live:
        field=cfg["plan"][field_name]
        print(f"Preflight clear; no action. Saved threshold {field['percent']}%, gather cap {field['minutes']}min and {field['rounds']} saved rounds.")
        return 0
    if not os.access(cfg["keyboard"],os.R_OK):
        raise RuntimeError("Configured flight stop keyboard not readable")
    honey_path=ROOT/"make_honey.png"
    if not honey_path.is_file(): honey_path=ROOT/"honey.default.png"
    honey=cv2.imread(str(honey_path))
    if honey is None or honey.std(axis=(0,1)).max()<5:
        raise RuntimeError("Honey sample not usable")
    begun=time.monotonic()
    elapsed=lambda: time.monotonic()-begun
    ledger=CycleLedger(target,field_name)
    prefix="live-three-cycle" if target==3 else "live-"+field_name.split()[0].lower()
    if field_name==pine.NAME and target!=3:prefix="live-pine-series"
    if getattr(args,"return_study",False):prefix="live-return-study"
    if npc_test:prefix="live-black-bear"
    if quest_progress:prefix="live-mushroom-quest"
    output=ROOT/"experiments"/time.strftime(prefix+"-%Y%m%d-%H%M%S")
    shadow=ShadowSink(args.shadow)
    output.mkdir(mode=0o700)
    events=(output/"events.log").open("x",encoding="utf-8")
    def say(msg):
        line=f"{elapsed():06.1f}s {msg}"
        print(line,flush=True)
        print(line,file=events,flush=True)
    def report(msg):
        say(msg)
        if msg.startswith("Цикл ") and not (ledger.item.get("field_notice") or ledger.item.get("aligned_observations")==2):
            if not getattr(args,"return_study",False):
                raise RuntimeError("No field-name evidence for this cycle")
            ledger.item.update(field_notice=False,return_only=True)
            say("Возврат без подтверждения названия поля • не считать полным циклом Pine")
        try:
            ledger.event(msg)
        finally:
            if msg.startswith("Цикл "):
                (output/"cycle-proof.json").write_text(json.dumps(ledger.done,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    s=Session.__new__(Session);s.jobs=[];s.ready=False
    s.tmp=tempfile.TemporaryDirectory(prefix="bee-",dir=runtime)
    s.dir=Path(s.tmp.name);s.address=s.dir/"game.sock"
    s.log=(s.dir/"one-cycle.log").open("w",encoding="utf-8") # read-only preview scope marker
    owned=None
    decision_trace=None
    terminal_trace=None
    startup_trace=None
    await_hud_trace=None
    if args.await_hud_trace:
        from experiments.await_hud_trace import AwaitHudTrace
        await_hud_trace=AwaitHudTrace(elapsed)
    no_leak=False
    def offer(frame, stage):
        shadow.offer(frame,stage,elapsed(),len(ledger.done)+1)
    class LiveLandingProbe(LandingProbe):
        def _save(self,phase,image,detail=None):
            name={"01-pre-fire":"pre_fire","02-early-flight":"early_flight","03-guard-frame":"landing"}.get(phase)
            if name and self._source_is_current():
                offer(image,name)
            super()._save(phase,image,detail)
    class CycleProbe:
        """A fresh local probe for each cycle; never returns anything to steering."""
        def __init__(self):
            self.index=None
            self.child=None
        def matches_env(self,env):
            # Core expects this entry check before the first cycle starts.
            self._next()
            return self.child is not None and self.child.matches_env(env)
        def _next(self):
            index=len(ledger.done)+1
            if index!=self.index:
                self.index=index
                try:
                    self.child=LiveLandingProbe(s,output/f"landing-c{index}")
                except TimeoutError:
                    raise
                except (ValueError,OSError,RuntimeError) as exc:
                    self.child=None
                    say(f"landing telemetry unavailable for cycle {index}: {type(exc).__name__}")
        def before_flight(self,slot):
            self._next()
            if self.child is not None: self.child.before_flight(slot)
        def landing(self,*data):
            if self.child is not None: self.child.landing(*data)
    def alarm(*_):
        raise TimeoutError("Finite verification watchdog")
    from experiments.harness_shutdown import CooperativeStop, CooperativeStopSignals, record_private_run
    stop_signals=CooperativeStopSignals()
    prior_alarm=signal.getsignal(signal.SIGALRM)
    try:
        stop_signals.install()
        signal.signal(signal.SIGALRM,alarm)
        signal.setitimer(signal.ITIMER_REAL,args.watchdog)
        if npc_test:
            say(f"Black Bear route and journal test; evidence {output.name}")
        else:
            say(f"launching bounded test: {target} cycles on {field_name}, gather cap {cfg['plan'][field_name]['minutes']}min; evidence {output.name}")
        s.start()
        if await_hud_trace is not None:
            await_hud_trace.launch_submitted()
        display=s.env.get("WAYLAND_DISPLAY","")
        if display==os.environ.get("WAYLAND_DISPLAY","wayland-0") or not (runtime/display).is_socket() or not s.address.is_socket():
            raise RuntimeError("Cannot prove private display")
        start=time.monotonic()
        while not owned and time.monotonic()-start<12:
            owned=linked_games().get(s.address)
            if not owned: time.sleep(.35)
        if not owned:
            raise RuntimeError("Cannot prove ownership of private game; no input")
        say("owned game + private input socket verified")
        if getattr(args,"visible",False):
            from experiments.row_view import show
            show(s)
            say("visible read-only preview ready")
        # An exact private snapshot is useful only before this harness begins input.
        record_private_run(output,s,runtime,display,owned)
        if args.return_trace or args.startup_trace or await_hud_trace is not None:
            display_socket=runtime/display
            identity=(s.address.stat().st_ino,display_socket.stat().st_ino)
            def scoped_source():
                try:
                    return (s.address.is_socket() and display_socket.is_socket()
                            and identity==(s.address.stat().st_ino,display_socket.stat().st_ino))
                except OSError:
                    return False
            if await_hud_trace is not None:
                await_hud_trace.private_owned(scoped_source)
            if args.return_trace:
                from experiments.return_decision_trace import ReturnDecisionTrace
                from experiments.terminal_detour_trace import TerminalDetourTrace
                decision_trace=ReturnDecisionTrace(scoped_source,elapsed,max_cycles=target)
                terminal_trace=TerminalDetourTrace(scoped_source,elapsed)
            if args.startup_trace:
                from experiments.startup_trace import StartupTrace
                startup_trace=StartupTrace(scoped_source,elapsed,center_tiles=args.startup_center_tiles)
        def capture():
            return vision.capture("",s.env)
        with ExitStack() as stack:
            io=Remote(cfg["keyboard"],stack,s)
            io.active.set()
            def frame():
                io.wait()
                return vision.check_game(capture())
            def empty_frames():
                result=[]
                for index in range(3):
                    if index: io.hold("",.30)
                    result.append(frame())
                return all(pine.empty(f) for f in result),result[-1]
            with ExitStack() as startup_hooks:
                if await_hud_trace is not None:
                    base_check=startup.vision.check_game
                    startup_hooks.enter_context(patch.object(startup.vision,"check_game",
                        lambda image:await_hud_trace.check(base_check,image)))
                if startup_trace is not None:
                    base_calibrate=startup.movespeed.calibrate
                    base_spawn=startup.spawn
                    startup_hooks.enter_context(patch.object(
                        startup.movespeed,"calibrate",lambda control,shot:startup_trace.calibrate(
                            base_calibrate,control,shot)))
                    startup_hooks.enter_context(patch.object(
                        startup,"spawn",lambda image:startup_trace.spawn(base_spawn,image)))
                try:
                    slot=startup.claim(io,cfg,capture,say)
                finally:
                    if await_hud_trace is not None:
                        await_hud_trace.finish_await()
            if slot is None: raise RuntimeError("No fresh owned-hive claim")
            cfg["hive"]=slot
            say(f"claimed slot {slot}")
            io.hold("",1)
            preflight_frames=deque(maxlen=2)
            def startup_sample():
                f=frame()
                passes=count_passes(f)
                count=agreeing_count(passes)
                fallback=positive_honey_read(f,passes) if count is None else None
                overcap=overcap_honey_read(f,passes) if count is None and fallback is None else None
                data={"count":count or fallback or overcap,"positive_fallback":fallback is not None,
                      "overcap_fallback":overcap is not None,
                      "empty":bool(pine.empty(f)),"honey":bool(pine.hint(f,"honey")),
                      "idle":bool(pine.hint(f,"idle")),"stop":bool(pine.hint(f,"stop"))}
                preflight_frames.append((f,data))
                say(f"stationary initial state: {data}")
                return data
            initial=stationary_preflight(io,startup_sample)
            if initial is None:
                # Last two scopes only: experiment HUD number and Make Honey label.
                for i,(f,data) in enumerate(preflight_frames,1):
                    cv2.imwrite(str(output/f"initial-{i}-hud.png"),f[30:51,695:923])
                    cv2.imwrite(str(output/f"initial-{i}-prompt.png"),f[55:155,415:867])
                    say(f"initial optical label {i}: {optical_prompt(f)}; observed={data}")
                raise RuntimeError("Initial backpack or own hive not confirmed; no Reset")
            if initial=="old-pollen":
                count=preflight_frames[-1][1]["count"]
                say(f"preflight converting old pollen ({count[0]}); does not count as a cycle")
                main.convert(io,{**cfg,"pine_mode":True,"return_to_hive":[["@",.1]]},frame,honey,say)
            if not empty_frames()[0]:
                raise RuntimeError("Initial backpack not empty; no Reset")
            original_home=pine.home
            original_convert=main.convert
            original_route=main.route
            def safe_route(io,local,path):
                if npc_test and path==quests.black_route(slot):
                    say(f"built-in Black Bear approach from slot {slot}")
                    for i,step in enumerate(path):
                        original_route(io,local,[step])
                        snap=frame()
                        cv2.imwrite(str(output/f"approach-{i+1}.jpg"),cv2.resize(snap[155:920],(640,383)))
                    return
                if path==cfg["reset"]:
                    if getattr(args,"visible",False) and s.viewer.poll() is not None:raise RuntimeError("Preview was closed")
                    empty,last = empty_frames()
                    current = strict_count(last) if empty else None
                    if not empty or (current is not None and current[0] > 0):
                        raise RuntimeError("Reset refused: fresh empty-backpack proof absent")
                    if not pine.empty(frame()):
                        raise RuntimeError("Reset refused: last-frame empty check failed")
                return original_route(io,local,path)
            def home_observer(io,local,grab,callback):
                frames=deque(maxlen=3)
                wide=deque(maxlen=18)
                def keep_wide(label):
                    if not wide:return
                    prefix=f"c{len(ledger.done)+1}-{label}"
                    for timestamp,image in wide:
                        cv2.imwrite(str(output/f"{prefix}-{timestamp:.2f}.jpg"),image)
                    wide.clear()
                sample_at=0.
                recovering=False
                if terminal_trace is not None:
                    terminal_trace.begin(len(ledger.done)+1)
                def local_report(msg):
                    nonlocal recovering
                    if "обхо" in msg.lower() or "стен" in msg.lower() or "отхожу" in msg.lower():
                        recovering=True
                    if decision_trace is not None:
                        try: decision_trace.event(msg,len(ledger.done)+1)
                        except TimeoutError: raise
                        except Exception: pass
                    if terminal_trace is not None:
                        terminal_trace.note(msg)
                        if msg.startswith("Ищу выход"):
                            keep_wide("before-stall")
                        if target==1 and msg.startswith(("У ряда нет ограды","Цветы перед ульями","Площадки видны")):
                            keep_wide("approach")
                    callback(msg)
                def observed():
                    nonlocal sample_at
                    f=grab()
                    if terminal_trace is not None:
                        terminal_trace.observe(f)
                    now=elapsed()
                    if decision_trace is not None and scoped_source():
                        wide.append((now,cv2.resize(f[155:920],(640,383),interpolation=cv2.INTER_AREA)))
                    if now>=sample_at:
                        sample_at=now+.85
                        if decision_trace is not None and scoped_source():
                            cv2.imwrite(str(output/f"c{len(ledger.done)+1}-route-{now:07.2f}.jpg"),
                                        cv2.resize(f[155:920],(640,383),interpolation=cv2.INTER_AREA))
                        offer(f,"return_recovery" if recovering else "return_approach")
                        frames.append((now,cv2.resize(f[355:872,460:1216],(378,258),interpolation=cv2.INTER_AREA)))
                    return f
                try:
                    with ExitStack() as motion_trace:
                        if decision_trace is not None:
                            base_stalled=pine.stalled
                            motion_trace.enter_context(patch.object(
                                pine,"stalled",lambda a,b:decision_trace.compare(base_stalled,a,b)))
                            base_hold=io.hold
                            def traced_hold(names,seconds,click=False):
                                result=base_hold(names,seconds,click)
                                try: decision_trace.hold(names,seconds)
                                except TimeoutError: raise
                                except Exception: pass
                                return result
                            motion_trace.enter_context(patch.object(io,"hold",traced_hold))
                            motion_trace.callback(decision_trace.end)
                        if terminal_trace is not None:
                            base_detour=pine.detour
                            def traced_detour(control,settings,feed,log,shot,allow_detour=True):
                                try: terminal_trace.select(shot,allow_detour)
                                except TimeoutError: raise
                                except Exception: pass
                                return base_detour(control,settings,feed,log,shot,allow_detour)
                            motion_trace.enter_context(patch.object(pine,"detour",traced_detour))
                        result=original_home(io,local,observed,local_report)
                except Exception:
                    keep_wide("stop")
                    for idx,(t,image) in enumerate(frames,1):
                        cv2.imwrite(str(output/f"c{len(ledger.done)+1}-return-{idx}-{t:.1f}s.png"),image)
                    raise
                f1=grab();io.hold("",.30);f2=grab()
                fact=all(pine.hint(f,"honey") or pine.hint(f,"idle") for f in (f1,f2))
                if not fact:
                    raise RuntimeError("Return observer never got two fresh own-hive prompts; no conversion")
                ledger.item["own_hive"]=True
                say(f"two fresh own-hive prompts confirmed; optical label={optical_prompt(f2)}")
                offer(f2,"hive_prompt")
                return result
            def convert_observer(io,local,grab,template,callback=say):
                tracking=ledger.item.get("returning",False)
                if not tracking:
                    if local.get("return_to_hive")!=[["@",.1]]:
                        raise RuntimeError("Unexpected conversion before return; stop")
                    return original_convert(io,local,grab,template,callback)
                f=grab()
                offer(f,"field_exit")
                amount=strict_count(f)
                if amount: ledger.item["pollen_before"]=amount[0]
                if pine.empty(f) or not (ledger.item.get("pollen_before",0)>0 or ledger.item.get("peak_percent",0)>0):
                    raise RuntimeError("New collection unverified before return")
                say(f"fresh pollen before return: {amount}; peak {ledger.item.get('peak_percent',0):.1f}%")
                checked=0.
                def conversion_frame():
                    nonlocal checked
                    fresh=grab()
                    now=elapsed()
                    if ledger.item.get("own_hive") and now>=checked:
                        checked=now+1.25
                        prompt=optical_prompt(fresh)
                        if prompt: ledger.item["last_optical_prompt"]=prompt
                        if prompt=="Stop Making Honey":ledger.item["converting"]=True
                        say(f"conversion observation: {prompt}, count={strict_count(fresh)}, zero_guard={bool(pine.empty(fresh))}")
                    return fresh
                result=original_convert(io,local,conversion_frame,template,callback)
                empty, final=empty_frames()
                if not empty:
                    raise RuntimeError("No three-frame confirmation of empty backpack after conversion")
                ledger.item["empty_after"]=True
                ledger.item["fresh_empty_reads"]=3
                say(f"newly gathered pollen converted; empty backpack on three fresh frames; count={strict_count(final)}")
                offer(final,"conversion_end")
                return result
            with patch.object(main,"route",safe_route),patch.object(pine,"route",safe_route), \
                 patch.object(pine,"home",home_observer),patch.object(main,"convert",convert_observer):
                if target and field_name==pine.NAME:cfg["_landing_probe"]=CycleProbe()
                if target==1 and field_name!=pine.NAME:
                    landmark=navigation.dandelion_landmarks
                    def collect_landmark(image):
                        found=landmark(image)
                        if found and args.return_trace and scoped_source():
                            cv2.imwrite(str(output/"landmarks.jpg"),cv2.resize(image[155:920],(800,478)))
                        return found
                    stack.enter_context(patch.object(navigation,"dandelion_landmarks",collect_landmark))
                    notice=navigation.field_notice
                    def collect_notice(image):
                        if owned and args.return_trace and scoped_source():
                            cv2.imwrite(str(output/"field-hud.png"),image[842:1030,870:1278])
                        return notice(image)
                    stack.enter_context(patch.object(navigation,"field_notice",collect_notice))
                if getattr(args,"return_study",False):
                    original_notice=navigation.field_notice
                    def observe_notice(image):
                        if args.return_trace and scoped_source():
                            cv2.imwrite(str(output/f"c{len(ledger.done)+1}-notice-{elapsed():07.2f}.png"),image[842:1030,870:1278])
                        return original_notice(image)
                    stack.enter_context(patch.object(navigation,"field_notice",observe_notice))
                if npc_test:
                    import tasks.routes
                    with patch.object(quests,"JOURNAL",output/"journal.txt"), \
                         patch.object(tasks.routes,"route",safe_route):
                        before,old_goals=quests.scan(io,frame,say)
                        (output/"before.txt").write_text(before,encoding="utf-8")
                        if slot not in quests.BLACK_SLOTS:
                            raise RuntimeError("Black Bear route requires slot 2 or 6, only journal checked")
                        def npc_frame():
                            image=frame()
                            if not (output/"dialogue.png").exists():
                                more=quests.white(image[840:902,730:903])
                                if cv2.matchTemplate(more,quests.DIALOG["more"],cv2.TM_CCOEFF_NORMED).max()>.8:
                                    cv2.imwrite(str(output/"dialogue.png"),image[670:906,345:940])
                            return image
                        def note(message):
                            say(message)
                            if message=="Разговор • Black Bear":
                                cv2.imwrite(str(output/"black-bear-prompt.png"),frame()[58:155,420:860])
                        after,goals=quests.visit(io,cfg,npc_frame,note,fresh_claim=not args.after_reset)
                        proof=dict(slot=slot,dialogue_finished=True,initial_targets=old_goals,
                                   current_targets=goals,journal_read=bool(after))
                        (output/"npc-proof.json").write_text(json.dumps(proof,indent=2)+"\n")
                        npc_confirmed=True
                        raise Done
                if quest_progress:
                    # Let the app choose from the journal. A Honey Tokens
                    # fallback must not count as a Mushroom objective.
                    cfg.update(quest_mode=True,auto_npc=False)
                    stack.enter_context(patch.object(quests,"JOURNAL",output/"before.txt"))
                    read_tasks=quests.scan
                    def initial_scan(*params):
                        text,goals=read_tasks(*params)
                        if field_name not in goals:
                            raise RuntimeError("No active Mushroom objective")
                        return text,goals
                    stack.enter_context(patch.object(quests,"scan",initial_scan))
                try:
                    main.run(io,cfg,honey,report,s.env)
                except Done:
                    if quest_progress:
                        with patch.object(quests,"JOURNAL",output/"after.txt"):
                            read_tasks(io,frame,say)
                        say("Quest journals stored for comparison; check counters separately")
                        quest_checked=True
                    raise
                raise RuntimeError("Macro returned before the required cycles")
    except Done:
        if npc_test:say("Black Bear dialogue and journal checked; live input stopped")
        elif getattr(args,"return_study",False):
            say(f"verified {len(ledger.done)} returns; field confirmations: {sum(bool(c.get('field_notice')) for c in ledger.done)}")
        else:say(f"verified {len(ledger.done)} successive cycles on {field_name}; live input stopped")
    except CooperativeStop as exc:
        say(f"cooperative stop requested: {signal.Signals(exc.signum).name}")
    except SystemExit:
        say("control stop requested")
    except (AssertionError, RuntimeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        say(f"safe stop: {type(exc).__name__}: {exc}")
        if owned and s.ready and linked_games().get(s.address)==owned:
            try:
                stop=vision.capture("",s.env)
                if npc_test or args.return_trace:cv2.imwrite(str(output/"stop-prompt.png"),stop[58:155,420:860])
                cv2.imwrite(str(output/"stop-overview.jpg"),cv2.resize(stop[155:920],(800,478)))
            except (RuntimeError,OSError,subprocess.SubprocessError,ValueError):
                pass
    finally:
        stop_signals.begin_cleanup()
        try:
            signal.setitimer(signal.ITIMER_REAL,0)
            if owned is None and s.address.is_socket(): owned=linked_games().get(s.address)
            try:
                s.close()
            except Exception as exc:
                say(f"cleanup error: {type(exc).__name__}: {exc}")
            remaining=sober_ids()
            if owned and owned in remaining:
                subprocess.run(["flatpak","kill",owned],check=True,timeout=8)
            for _ in range(12):
                remaining=sober_ids()
                if not remaining or (owned and owned not in remaining): break
                time.sleep(.25)
            no_leak=not s.jobs and not s.address.exists() and (not remaining or bool(owned and owned not in remaining))
            status=f"black-bear:{npc_confirmed}" if npc_test else f"{len(ledger.done)}/{target}"
            say(f"done={status}; owned jobs={len(s.jobs)}; Sober count={len(remaining)}; private socket remains={s.address.exists()}")
            if not npc_test:
                (output/"cycle-proof.json").write_text(json.dumps(ledger.done,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            shadow.export(output)
            if decision_trace is not None:
                decision_trace.export(output)
            if terminal_trace is not None:
                terminal_trace.export(output)
            if startup_trace is not None:
                startup_trace.export(output)
            if await_hud_trace is not None:
                await_hud_trace.export(output)
            if shadow.error: say(f"score-only observer unavailable: {shadow.error}")
            events.close()
        finally:
            stop_signals.restore()
            signal.signal(signal.SIGALRM,prior_alarm)
    success=npc_confirmed if npc_test else len(ledger.done)==target
    if quest_progress:success=success and quest_checked
    return 0 if no_leak and success else 1


def cli():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-live",action="store_true",help="Explicitly start one live verification")
    parser.add_argument("--field",choices=[pine.NAME,*navigation.BACK],default=pine.NAME)
    parser.add_argument("--visible",action="store_true",help="Require a visible, read-only preview of the private display")
    parser.add_argument("--black-bear",action="store_true",help="Separate built-in Black Bear route, dialogue and journal test")
    parser.add_argument("--quest-progress",action="store_true",help="Check Mushroom in quest mode and save both quest journals")
    parser.add_argument("--after-reset",action="store_true",help="Check the standard NPC route after confirmed empty respawn")
    parser.add_argument("--shadow",action="store_true",help="Use the experimental model for score-only observation")
    parser.add_argument("--return-trace",action="store_true",help="Retain bounded private return decision pairs and terminal detour geometry")
    parser.add_argument("--startup-trace",action="store_true",help="Retain bounded sanitized geometry of existing startup reads")
    parser.add_argument("--await-hud-trace",action="store_true",
                        help="Record bounded aggregate private pre-HUD readiness observations")
    parser.add_argument("--startup-center-tiles",action="store_true",
                        help="Opt in to tiny sanitized center-pad tiles and numeric mask evidence")
    parser.add_argument("--return-study",action="store_true",help="Count returns separately from confirmed field visits")
    parser.add_argument("--pine-cycles",type=int,choices=range(1,11),default=3)
    parser.add_argument("--watchdog",type=int,default=900,choices=range(60,2101),metavar="60..2100")
    parser.add_argument("--gather-cap",type=float,default=3.,metavar="MINUTES")
    args=parser.parse_args()
    if (args.pine_cycles!=3 or args.return_study) and (args.field!=pine.NAME or args.black_bear or not args.visible):
        parser.error("Pine series requires visible verification")
    if args.quest_progress and (args.field!="Mushroom Field" or args.black_bear or not args.visible):
        parser.error("--quest-progress requires a visible Mushroom Field test")
    if args.after_reset and not args.black_bear:
        parser.error("--after-reset requires --black-bear")
    if args.startup_center_tiles and not args.startup_trace:
        parser.error("--startup-center-tiles requires --startup-trace")
    if not .25<=args.gather_cap<=3.:
        parser.error("--gather-cap must be in [.25,3.0]")
    try:
        return main_test(args)
    except (AssertionError,RuntimeError,OSError,ValueError) as exc:
        print(f"No run started / preflight blocked: {exc}",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(cli())
