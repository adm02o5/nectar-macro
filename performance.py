"""Local machine profiling. Never change movement timings or safety checks."""
import os
import platform
from pathlib import Path
import time
import cv2
import numpy as np
import scene
import tokens

MODES=("Auto","Lite","Balanced","Performance")
# OpenCV threads, token scan interval in steps, seconds between preview frames
PROFILES={"Lite":(1,6,.80),"Balanced":(2,4,.48),"Performance":(4,2,.32)}

def hardware():
    threads=len(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else os.cpu_count() or 1
    ram=0
    if os.name=="nt":
        import psutil
        ram=round(psutil.virtual_memory().total/2**30)
        return threads,ram,f"{platform.processor()} · {threads} потоков · {ram} ГБ"
    cpu=platform.machine()
    gpu="GPU не определён"
    try:
        ram=round(os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")/2**30)
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu=line.split(":")[1].split("@")[0].replace("11th Gen ","").replace("(R)","").replace("(TM)","").strip()
                break
        for info in Path("/proc/driver/nvidia/gpus").glob("*/information"):
            gpu=info.read_text().splitlines()[0].split(":",1)[1].strip()
            break
        else:
            for info in Path("/sys/class/drm").glob("card[0-9]*/device/vendor"):
                gpu={"0x1002":"AMD","0x8086":"Intel","0x10de":"NVIDIA"}.get(info.read_text().strip(),gpu)
    except (OSError,AttributeError,IndexError):
        pass
    return threads,ram,f"{cpu} · {threads} потоков · {ram or '—'} ГБ · {gpu}"

def choose(threads,ram,ms):
    if threads<=2 or ram<=4 or ms>35:return "Lite"
    if threads<=6 or ram<=8 or ms>15:return "Balanced"
    return "Performance"

def benchmark():
    threads,ram,description=hardware()
    cv2.setNumThreads(min(2,threads))
    rng=np.random.default_rng(16)
    sample=cv2.resize(rng.integers(0,256,(65,80,3),dtype=np.uint8),(1280,1040))
    times=[]
    for _ in range(6):
        start=time.perf_counter()
        scene.predict(sample)
        tokens.detect(sample)
        times.append((time.perf_counter()-start)*1000)
    ms=float(np.median(times[1:]))
    return choose(threads,ram,ms),description,ms
