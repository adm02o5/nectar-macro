"""Offline experimental Pine landing classifier. Never imported by the macro.

Run from any folder: OPENBLAS_NUM_THREADS=1 python -B train_eval.py
Prerequisites: the original project MP4 recordings under outputs/, OpenCV and NumPy.
No browser, game, network or GPU access. Output stays beside this script.
"""
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
from collections import Counter
import json
from pathlib import Path
import sys

import cv2
import numpy as np

OUT=Path(__file__).resolve().parent
APP=OUT.parents[1]
sys.path.insert(0,str(APP))
import scene
from train_pine import labels as RETURN_LABELS

# Manually audited snapshots + matching timestamped verify-ai{2,4,6}.log.
# t=0 is announcement of the cannon prompt, not in itself proof of firing.
FIRE={'180319':47,'180921':49,'181458':58}
CLASSES=('pine','road','hive','tree')
THRESHOLD=.85  # fixed, same numeric cut as the original advisory Pine score
TEST_RETURN='r174457'  # withheld from original training too
cv2.setNumThreads(1)

def features(im):
    rgb=scene.features(im)
    # Spatial hue histogram, coarse scale only, away from peripheral HUD.
    im=cv2.resize(im,(96,78),interpolation=cv2.INTER_AREA)[17:63,12:84]
    hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
    cells=[]
    for rr in np.array_split(hsv,2,axis=0):
        for cell in np.array_split(rr,3,axis=1):
            h,s,v=cv2.split(cell); usable=(s>55)&(v>40)
            cells.extend(np.bincount((h[usable]//15).ravel(),minlength=12)/h.size)
            cells.extend([float((v<50).mean()),float((s<45).mean())])
    return np.r_[rgb,np.array(cells,dtype='f')]

def read_group(name,labels):
    prefix='return-' if name[0]=='r' else 'Nectar-'
    path=APP.parent/(prefix+name[1:]+'.mp4')
    cap=cv2.VideoCapture(str(path))
    if not cap.isOpened(): raise FileNotFoundError(path)
    fps=cap.get(cv2.CAP_PROP_FPS)
    seconds={t:phase for a,b,phase in labels for t in range(a,b)}
    want={round(t*fps):(t,val) for t,val in seconds.items()}
    samples=[]; i=-1
    while i < max(want) and cap.grab():
        i+=1
        if i in want:
            ok,f=cap.retrieve()
            if not ok: raise ValueError((path,i))
            t,p=want[i]
            kind,conf=scene.predict(f)
            samples.append((t,p,features(f),kind=='pine' and conf>THRESHOLD))
    cap.release()
    if len(samples)!=len(want): raise ValueError(f'{path}: {len(samples)} of {len(want)}')
    return samples

def dataset():
    samples={}
    for key,rl in RETURN_LABELS.items():
        samples['r'+key]=read_group('r'+key,[(a,b,CLASSES[c]) for a,b,c in rl])
    for key,t in FIRE.items():
        # Do not label uncertain touchdown, occluded transition, or cannon prompt.
        samples['n'+key]=read_group('n'+key,[(t-18,t-2,'approach'),(t+2,t+7,'flight'),
                                             (t+11,t+25,'pine')])
    return samples

def fit(data,names):
    records=[(k,phase,f) for k in names for _,phase,f,_ in data[k]]
    x0=np.stack([row[2] for row in records]); y=np.array([row[1]=='pine' for row in records],dtype='f')[:,None]
    mean=x0.mean(axis=0); scale=x0.std(axis=0).clip(.055); x=((x0-mean)/scale).clip(-5,5)
    counts=Counter((k,p) for k,p,_ in records)
    cells=Counter(p=='pine' for k,p in counts)
    weights=np.array([.5/(counts[k,p]*cells[p=='pine']) for k,p,_ in records],dtype='f')[:,None]
    rg=np.random.default_rng(394)
    w=rg.normal(0,x.shape[1]**-.5,(x.shape[1],32)).astype('f')
    b=np.zeros(32,'f'); v=rg.normal(0,32**-.5,(32,1)).astype('f'); c=np.zeros(1,'f')
    for _ in range(450):
        h=np.tanh(x@w+b)
        z=np.clip(h@v+c,-30,30); err=(1/(1+np.exp(-z))-y)*weights
        dh=(err@v.T)*(1-h*h)
        dw=x.T@dh + .0008*w; dv=h.T@err+.0008*v
        w-=.13*dw; b-=.13*dh.sum(0); v-=.13*dv; c-=.13*err.sum(0)
    return dict(mean=mean,scale=scale,w=w,b=b,v=v,c=c)

def score(m,feat):
    x=((feat-m['mean'])/m['scale']).clip(-5,5)
    z=(np.tanh(x@m['w']+m['b'])@m['v']+m['c']).item()
    return 1/(1+np.exp(-np.clip(z,-30,30)))>THRESHOLD

def evaluate(data,key,model):
    count={}
    for t,phase,feat,baseline in data[key]:
        rec=count.setdefault(phase,dict(samples=0,baseline_accepted=0,candidate_accepted=0))
        rec['samples']+=1;rec['baseline_accepted']+=int(baseline)
        rec['candidate_accepted']+=int(score(model,feat))
    return count

def main():
    if scene.MODEL is None: raise RuntimeError('Shipped pine_net.npz missing')
    data=dataset(); available=sorted(set(data)-{TEST_RETURN}); results={}
    for key in ['n'+k for k in FIRE]:
        train=[k for k in available if k!=key]
        results[key]=dict(training_recordings=train,phases=evaluate(data,key,fit(data,train)))
    final=fit(data,available)
    results[TEST_RETURN]=dict(training_recordings=available,phases=evaluate(data,TEST_RETURN,final))
    report=dict(sampling='one sample per second, correlated within recording; fixed .85 threshold, positive = standing in Pine',
        risks=['All three outbound recordings are hive 5 and closely spaced in time. No annotated wrong blue field or failed landing. Do not activate as runtime guard.',
               'Four manually annotated return recordings are part of training; fifth return recording is never used in training or for tuning.',
               'Outbound leave-one-recording-out folds are out-of-fold comparisons; the final staged-on-disk model includes all three outbound training recordings.'],
        holdouts=results)
    np.savez(OUT/'candidate_binary_pine.npz',**final)
    (OUT/'results.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__': main()
