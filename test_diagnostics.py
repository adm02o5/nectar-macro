import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch, call

import numpy as np

import diagnostics as d
import main
import plans
import pine
import quests


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = json.loads((main.ROOT/"config.default.json").read_text(encoding="utf-8"))
        self.base.update(plan=plans.defaults(self.base), hive=2, quest_mode=True)
        self.io = Mock()
        self.notify = Mock()

    def setup_run(self, name=d.ALL_FIELDS, n=1):
        self.cfg = d.prepare(self.base, name, n, 20)
        self.series = d.Series(self.root, self.cfg, False, self.notify)
        return self.series

    def test_all_destinations_scope(self):
        self.base["plan"]["Wealth Clock"].update(enabled=True, route=[["E",.3]])
        s = self.setup_run(d.ALL_ROUTES)
        self.assertFalse(self.cfg["quest_mode"])
        self.assertTrue(self.base["plan"]["Wealth Clock"]["enabled"])
        self.assertFalse(plans.active(self.cfg["plan"],False))
        self.assertEqual(len(d.FIELDS),17)
        self.assertEqual(len(d.BACK),4)
        self.assertEqual(set(self.cfg["_targets"]),set(self.base["plan"])|set(quests.NPCS))
        self.assertEqual(d.path_for(self.cfg,"Black Bear","NPC")[0],quests.black_route(2))
        self.assertFalse(d.path_for(dict(self.cfg,hive=3),"Black Bear","NPC")[0])
        self.assertFalse(d.path_for(self.cfg,"Wealth Clock","Сбор")[0])
        self.assertEqual(s.data["target"],len(self.cfg["_targets"]))

    def test_all_routes_and_skip_without_running_missing_paths(self):
        self.base["plan"]["Spider"]["route"] = [["W",.2]]
        s = self.setup_run(d.ALL_ROUTES)
        def run(io, cfg, *args):
            r = s.current
            self.assertTrue(d.path_for(cfg,r["field"],r["group"])[0])
            if r["field"] in d.BACK:
                r.update(converted=True, returning=True, fresh_empty_reads=3)
            r["confirmed"] = r["field"] != "Spider"
        with patch("pine.require_empty"):
            s._trials(self.io,self.cfg,None,None,run)
        self.assertEqual(s.data["status"],"Завершено")
        rows = {r["field"]: r["result"] for r in s.data["attempts"]}
        self.assertEqual(rows["Black Bear"],"ok")
        self.assertEqual(rows["Brown Bear"],"skip")
        self.assertEqual(rows["Spider"],"unknown")
        self.assertEqual(rows["Ladybug"],"skip")
        self.assertEqual(sum(r=="ok" for r in rows.values()),18)
        text = (s.folder/"report.txt").read_text(encoding="utf-8")
        for n in rows:
            self.assertIn(n,text)

    def test_all_fields_continue_on_stuck_with_three_zeros(self):
        s = self.setup_run()
        def run(*args):
            s.stage("Выход")
            if s.current["number"] == 1:
                raise RuntimeError("Нет движения после обхода")
            s.current.update(confirmed=True, converted=s.current["field"] in d.BACK)
        with patch("vision.capture"), patch("vision.check_game"), patch("pine.empty",return_value=True) as empty:
            s._trials(self.io,self.cfg,None,None,run)
            self.assertEqual(empty.call_count, 3*16)
        self.io.release.assert_called_once()
        data=json.loads((s.folder/"report.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["attempts"]),17)
        self.assertEqual(data["attempts"][0]["category"],"Застревание")
        self.assertEqual(data["attempts"][1]["result"],"ok")

    def test_no_reset_on_unknown_or_nonempty_and_resume_next(self):
        s=self.setup_run()
        def stuck(*args):
            s.stage("Возврат")
            raise RuntimeError("Не вижу ряд площадок")
        with patch("vision.capture"), patch("vision.check_game"), patch("pine.empty",side_effect=[True,True,False]):
            s._trials(self.io,self.cfg,None,None,stuck)
        self.assertEqual(len(s.data["attempts"]),1)
        self.assertEqual(s.data["status"],"Остановлено")
        self.assertTrue(all(c.args[0]=="" for c in self.io.hold.call_args_list))
        with patch("vision.capture",side_effect=RuntimeError("Нет кадра")):
            s._trials(self.io,self.cfg,None,None,stuck)
        self.assertEqual(s.data["attempts"][-1]["number"],2)
        self.assertNotEqual(s.data["attempts"][0]["field"],s.data["attempts"][1]["field"])
        self.assertIn("Нет кадра",s.data["note"])

    def test_full_real_loop_and_three_fresh_empty_checks(self):
        s=self.setup_run(pine.NAME)
        pollen = False
        def gather(io, cfg, read, *args):
            nonlocal pollen
            pollen=True
            self.assertEqual(cfg["minutes"],20/60)
            self.assertEqual(read(),.27)
            return "Лимит времени"
        def hold(key, seconds, **kw):
            nonlocal pollen
            if key == "E":
                pollen = False
        self.io.hold.side_effect=hold
        with ExitStack() as stack:
            def stub(name,**kw):
                return stack.enter_context(patch("main."+name,**kw))
            stub("vision.capture")
            stub("vision.check_game")
            stub("vision.read_fill",side_effect=lambda *a:(None,.27 if pollen else 0))
            stub("pine.empty",side_effect=lambda shot:not pollen)
            stub("pine.hint",side_effect=lambda f,k:k=="honey" and pollen)
            stub("pine.at_hive",return_value=True)
            stub("route")
            stub("navigation.depart")
            stub("navigation.pickup",return_value=True)
            stub("gather",side_effect=gather)
            stub("pine.home")
            s.run(self.io,self.cfg,None,None)
        row=s.data["attempts"][0]
        self.assertEqual(row["result"],"ok",row)
        self.assertEqual(row["fresh_empty_reads"],3)
        self.assertTrue(row["converted"])
        self.assertEqual(row["peak"],27)
        self.assertEqual(self.io.hold.call_args_list.count(call("",1)),3)

    def test_stop_is_not_failure(self):
        s = self.setup_run()
        with self.assertRaises(SystemExit):
            s._trials(self.io,self.cfg,None,None,Mock(side_effect=SystemExit))
        s.close("Стоп")
        self.assertEqual(s.data["attempts"][0]["result"],"stop")
        self.io.release.assert_not_called()

    def test_outbound_only_no_click(self):
        self.setup_run()
        row = dict(field="Pepper Patch",group=plans.FIELD,confirmed=False)
        with patch("navigation.depart"),patch("navigation.visible",return_value=True),patch("navigation.field_notice",return_value=None):
            d.visit(self.io,self.cfg,Mock(),self.notify,row)
        self.assertFalse(row["confirmed"])
        self.assertEqual(self.io.hold.call_args_list,[call("",.55)]*3)

    def test_recording_and_offline_replay(self):
        recorder=d.Recorder(None)
        shot=np.zeros((1040,1280,3),np.uint8)
        recorder.add(shot,1)
        recorder.add(shot,4)
        recorder.add(shot,18)
        recorder.add(shot,19)
        recorder.save(self.root/"error-003",2,20)
        self.assertEqual(len(list(self.root.glob("error-*/*.jpg"))),2)
        with patch("vision.capture",side_effect=AssertionError):
            self.assertIn("Кадров 2",d.replay(self.root))
        self.assertTrue((self.root/"replay.json").exists())

    def test_no_capture_of_desktop(self):
        s=self.setup_run()
        s.record=True
        with patch.object(s,"_trials"),patch("diagnostics.Recorder") as recorder:
            s.run(self.io,self.cfg,None,{})
            recorder.assert_not_called()

    def test_npc_check_does_not_start_dialogue(self):
        self.setup_run(d.ALL_ROUTES)
        row = dict(field="Black Bear",group="NPC",confirmed=False)
        with patch("quests.offered", return_value=True):
            d.visit(self.io,self.cfg,Mock(),self.notify,row)
        self.assertTrue(row["confirmed"])
        self.assertFalse(any("E" in c.args[0].split() for c in self.io.hold.call_args_list))

    def test_old_notification_does_not_prove_landing(self):
        self.setup_run()
        row = dict(field="Clover Field",group=plans.FIELD,confirmed=False)
        with patch("navigation.depart"),patch("navigation.visible",return_value=True),patch("navigation.field_notice",return_value="Clover Field"):
            d.visit(self.io,self.cfg,Mock(),self.notify,row)
        self.assertFalse(row["confirmed"])

    def test_stuck_mob_records_no_success(self):
        self.base["plan"]["Spider"]["route"] = [["W",.2]]
        self.setup_run(d.ALL_ROUTES)
        row = dict(field="Spider",group="Мобы",confirmed=False)
        shot=np.zeros((1040,1280,3),np.uint8)
        with self.assertRaisesRegex(RuntimeError,"Нет движения"):
            d.visit(self.io,self.cfg,lambda:shot,self.notify,row)
        self.assertFalse(row["confirmed"])
