"""Portable advisory-only service over already captured frames. No game/capture dependencies."""
import queue,threading,time
import numpy as np
PREFIX='NectarAI SHADOW • '
LABELS={'multi_visible':'ряд ульев','single_feature_only':'один улей','none_visible':'нет ряда','abstain':'не уверен'}
def format_status(z,old,stage):
 cls=z['observer'];base=z['baseline_observer']
 if z.get('advisory_only') is not True or z.get('movement')!='not_evaluated' or z.get('own_hive')!='not_evaluated':raise ValueError('Unsafe observer result')
 if (cls=='multi_visible')!=(base=='multi_visible'):raise ValueError('Row permission changed')
 prob=z['auxiliary_scores'] if cls!=base else z['baseline_scores']
 confidence='воздержание' if cls=='abstain' else f"{prob[cls]:.0%}"
 legacy='—' if old is None else f"{old['row']:.0%}"
 return PREFIX+f"{stage} | старая {legacy} | база {LABELS[base]} → новая {LABELS[cls]} ({confidence}) | не управляет"
class _Service:
 def __init__(self):
  self.jobs=queue.Queue(maxsize=1);self.lock=threading.Lock();self.generation=0;self.active=None;self.next_at=0;self.thread=None;self.model=None
 def begin(self,enabled):
  with self.lock:
   self.generation+=1;t=self.generation
   self.active=t if enabled else None;self.next_at=0
   try:self.jobs.get_nowait()
   except queue.Empty:pass
  return t
 def stop(self,t):
  with self.lock:
   if self.active==t:self.active=None
 def offer(self,t,frame,stage,report):
  if not isinstance(frame,np.ndarray) or frame.dtype!=np.uint8 or frame.shape not in ((383,640,3),(1040,1280,3)):return
  # The only synchronous cost is one bounded memory copy at most every 3 s.
  with self.lock:
   now=time.monotonic()
   if self.active!=t or now<self.next_at or self.jobs.full():return
   self.next_at=now+3.;self.jobs.put_nowait((t,frame.copy(),stage,report))
   if self.thread is None:
    self.thread=threading.Thread(target=self.worker,name='NectarAI-advisory',daemon=True);self.thread.start()
 def worker(self):
  while True:
   t,frame,stage,report=self.jobs.get()
   with self.lock:
    if self.active!=t:continue
   try:
    if self.model is None:
     from shadow_runtime import Observer
     self.model=Observer()
    z=self.model.score(frame)
    try:
     import nectarai
     old=nectarai.score(frame)
    except Exception:old=None  # legacy diagnostic optional; never stops control
    text=format_status(z,old,stage)
   except Exception as e:text=PREFIX+'недоступно: '+str(e)
   finally:
    del frame
   with self.lock:
    if self.active!=t:continue  # no stale callback after stop/restart
    try:report(text)
    except Exception:pass  # UI callback failure cannot affect the live macro
_SERVICE=_Service()
class Monitor:
 def __init__(self,report,enabled=False):
  self.report=report;self.token=_SERVICE.begin(bool(enabled))
 def offer(self,frame,stage):
  try:_SERVICE.offer(self.token,frame,stage,self.report)
  except Exception:pass  # analysis failures never affect control
 def close(self):_SERVICE.stop(self.token)
 def __enter__(self):return self
 def __exit__(self,*_):self.close()
def smoke():
 """Packaged self-test with synthetic valid frame; never capture a live window."""
 from shadow_runtime import Observer
 frame=np.zeros((1040,1280,3),np.uint8);o=Observer();z=o.score(frame);assert z['advisory_only'] and z['movement']=='not_evaluated'
 q=queue.Queue()
 with Monitor(q.put,enabled=True) as m:
  for _ in range(10):m.offer(frame,'selftest')
  s=q.get(timeout=12);assert s.startswith(PREFIX) and 'не управляет' in s and 'недоступно' not in s,s
  assert q.empty()
 return True
