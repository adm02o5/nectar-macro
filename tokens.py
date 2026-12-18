"""Visual token candidates in the private game frame."""
import cv2
import numpy as np
from pathlib import Path

def proposals(f):
    small=cv2.resize(f,(640,520),interpolation=cv2.INTER_AREA)
    h=cv2.cvtColor(small,cv2.COLOR_BGR2HSV)
    mask=cv2.inRange(h,(13,104,48),(36,255,255))
    mask[:138]=0
    mask[446:]=0
    mask[391:,445:]=0
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((4,4),np.uint8))
    for c in cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,b=cv2.boundingRect(c)
        if not (18<=w<=180 and 29<=b<=200 and .26<w/b<1.6 and cv2.contourArea(c)>.26*w*b):
            continue
        if x<4 or x+w>=636 or y<=138 or y+b>=446:continue
        yield x+w//2,y+b//2,w,b,cv2.resize(small[y-4:y+b+4,x-4:x+w+4],(48,48))

def discs(f):
    small=cv2.resize(f,(640,520),interpolation=cv2.INTER_AREA)
    gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
    edges=cv2.Canny(cv2.GaussianBlur(gray,(3,3),0),25,75)
    seen=[]
    for c in cv2.findContours(edges,cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)[0]:
        x,y,w,h=cv2.boundingRect(c)
        if not (28<=w<=162 and 44<=h<=175 and .45<w/h<=1.28 and x>4 and x+w<636 and y>124 and y+h<450 and not(x>410 and y+h>388)):continue
        hull=cv2.convexHull(c)
        if cv2.contourArea(hull)<.55*w*h or len(hull)<6:continue
        if any(abs(x-u)+abs(y-v)<14 for u,v in seen):continue
        seen.append((x,y))
        yield x+w//2,y+h//2,w,h,cv2.resize(small[y-4:y+h+4,x-4:x+w+4],(48,48))

def features(img,w,h):
    hsv=cv2.cvtColor(img,cv2.COLOR_BGR2HSV)
    values=hsv[:,:,2].astype('float32')
    norm=(values-values.mean())/(values.std()+10)
    norm=cv2.resize(norm,(8,8),interpolation=cv2.INTER_AREA)
    border=np.zeros((48,48),np.uint8)
    cv2.ellipse(border,(24,24),(18,18),0,0,360,255,-1)
    hist=cv2.calcHist([hsv],[0,1],border,[12,3],[0,180,0,256]).ravel()
    return np.r_[norm.ravel(),hist/100, w/h, h/120].astype('float32')

MODEL=dict(np.load(Path(__file__).with_name("token_net.npz")))

def detect(f):
    m=MODEL
    found=[]
    for x,y,w,h,t in discs(f):
        if not (105<x<535 and 160<y<355 and w/h>.48):
            continue
        if abs(x-320)<65 and y>219: continue
        hue,s,v=cv2.split(cv2.cvtColor(t,cv2.COLOR_BGR2HSV))
        gold=((hue>=10)&(hue<=36)&(s>110)&(v>64)).mean()
        glow=((hue>=38)&(hue<85)&(v>134)&(s>165)).mean()
        if gold<.30 and glow<.08:continue
        z=((features(t,w,h)-m["avg"])/m["scale"]).clip(-4,4)
        score=float((np.tanh(z@m["W"]+m["b"])@m["V"]+m["c"])[0])
        if score>2.2:
            found.append((x,y,w,h,score))
    return sorted(found,key=lambda d:abs(d[0]-320)+abs(d[1]-273))

def chase(io,frame,report):
    first=detect(frame())
    if not first:return False
    second=detect(frame())
    for x,y,w,h,_ in first:
        if not any(abs(x-u)+abs(y-v)<36 for u,v,*_ in second):continue
        dx=x-320
        dy=y+h*.46-364
        keys=[]
        if abs(dx)>44:keys.append("A" if dx<0 else "D")
        if abs(dy)>40:keys.append("W" if dy<0 else "S")
        if not keys:continue
        duration=min(.27,max(.09,np.hypot(dx,dy)/650))
        report(f"Токен-кандидат • {'+'.join(keys)} {duration:.2f} с")
        io.hold(" ".join(keys),duration,click=True)
        io.hold("",.09)
        io.hold(" ".join(keys).translate(str.maketrans("WASD","SDWA")),duration,click=True)
        return True
    return False
