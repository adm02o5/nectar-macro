"""Train from private return videos, keeping entire runs separate."""
import sys
from pathlib import Path
import numpy as np
import cv2
from scene import features

# Seconds annotated on the original recordings. Ignore transitions.
labels={
'172856':[(0,4,0),(5,22,1),(24,56,2)],
'173504':[(1,3,0),(6,31,3)],
'174023':[(0,4,0),(5,23,1),(26,61,2)],
'174311':[(0,2,0),(3,23,1),(26,35,2)],
'174457':[(0,3,0),(4,21,1),(24,61,2)]}

def examples(test):
    rng=np.random.default_rng(42)
    x,y=[],[]
    for name,ranges in labels.items():
        if (name=='174457')!=test:continue
        video=cv2.VideoCapture(str(Path(__file__).resolve().parent.parent/f'return-{name}.mp4'))
        if not video.isOpened():raise FileNotFoundError(name)
        fps=video.get(cv2.CAP_PROP_FPS)
        i=-1
        while video.grab():
            i+=1
            if i%5:continue
            for start,end,cls in ranges:
                if start<=i/fps<end:
                    f=cv2.resize(video.retrieve()[1],(96,78),interpolation=cv2.INTER_AREA)
                    x.append(features(f));y.append(cls)
                    if test:continue
                    for _ in range(5):
                        crop=f[:,rng.integers(0,6):96-rng.integers(0,6)]
                        if rng.random()<.5:crop=crop[:,::-1]
                        x.append(features(cv2.convertScaleAbs(crop,alpha=rng.uniform(.8,1.15))))
                        y.append(cls)
        video.release()
    return np.stack(x),np.array(y)

def train(gpu):
    if gpu:
        import cupy as xp
    else:xp=np
    X,Y=examples(False)
    test,truth=examples(True)
    mean=X.mean(0);scale=X.std(0)+.03
    x=xp.asarray((X-mean)/scale)
    target=xp.asarray(np.eye(4,dtype='f')[Y])
    weights=xp.asarray((.25/np.bincount(Y)[Y]).astype('f')[:,None])
    rng=np.random.default_rng(21)
    def rand(a,b):return xp.asarray(rng.normal(0,a**-.5,(a,b)).astype('f'))
    w,b,v,c=rand(180,48),xp.zeros(48,'f'),rand(48,4),xp.zeros(4,'f')
    for _ in range(450):
        h=xp.tanh(x@w+b)
        out=h@v+c
        p=xp.exp(out-out.max(1,keepdims=True))
        err=(p/p.sum(1,keepdims=True)-target)*weights
        d=(err@v.T)*(1-h*h)
        v-=.15*(h.T@err+.001*v);c-=.15*err.sum(0)
        w-=.15*(x.T@d+.001*w);b-=.15*d.sum(0)
    if gpu:w,b,v,c=[xp.asnumpy(a) for a in (w,b,v,c)]
    pred=(np.tanh((test-mean)/scale@w+b)@v+c).argmax(1)
    print(xp.__name__,len(Y)//6,len(truth),np.mean(pred==truth),np.bincount(truth*4+pred,minlength=16).reshape(4,4))
    np.savez('pine_net.npz',mean=mean,scale=scale,w=w,b=b,v=v,c=c)

if __name__=='__main__':train('--cuda' in sys.argv)
