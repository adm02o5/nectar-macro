"""Frozen read-only Nectar AI: extracted inference descriptors, no capture, training, game, or local data manifests."""
from pathlib import Path
import hashlib
import cv2,numpy as np
CLASSES=("multi_visible","single_feature_only","none_visible")


def spatial_encode(frame):
    if frame.shape==(1040,1280,3):world=frame[155:920,:]
    elif frame.shape==(383,640,3):world=frame
    else:raise ValueError('unsupported viewport; no fabricated full frame')
    h,w=world.shape[:2];height=round(192*h/w)
    small=cv2.resize(world,(192,height),interpolation=cv2.INTER_AREA)
    if height!=115:raise ValueError('unexpected aspect ratio')
    # Preserve world aspect. Remove static side and top/bottom HUD; 100 by 160 natural pixels.
    roi=small[8:108,16:176]
    f=cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY).astype(np.float32)/255
    gx=cv2.Sobel(f,cv2.CV_32F,1,0,ksize=3,scale=.25)
    gy=cv2.Sobel(f,cv2.CV_32F,0,1,ksize=3,scale=.25)
    amp,angle=cv2.cartToPolar(gx,gy,angleInDegrees=True)
    orientation=(angle*(9./180)).astype('i')%9
    hue,sat,val=cv2.split(cv2.cvtColor(roi,cv2.COLOR_BGR2HSV))
    output=[]
    for iy in range(4):
        for ix in range(5):
            s=np.s_[iy*25:(iy+1)*25,ix*32:(ix+1)*32]
            h0,ss,vv=hue[s],sat[s],val[s];aa=amp[s];oo=orientation[s]
            # Hellinger-normalised HOG and hue distributions, with edge density to discriminate flat occluders.
            hog=np.bincount(oo.reshape(-1),weights=np.minimum(aa,.4).reshape(-1),minlength=9)
            output.extend(np.sqrt(hog/(hog.sum()+.5)))
            colorful=(ss>=65)&(vv>=48)
            palette=np.bincount((h0[colorful]//15).reshape(-1),minlength=12)/aa.size
            output.extend(np.sqrt(palette))
            output.extend([float(np.mean((ss<50)&(vv>202))),float(np.mean((h0>=16)&(h0<=39)&(ss>90)&(vv>120))),float(np.mean(vv<58)),float(np.std(vv)/255),float(np.mean(aa>.10))])
    return np.asarray(output,dtype='f')

def source_world(frame):
 if frame is None or frame.dtype!=np.uint8:raise ValueError('invalid native image')
 if frame.shape==(383,640,3):return frame
 if frame.shape==(1040,1280,3):return cv2.resize(frame[155:920,:],(640,383),interpolation=cv2.INTER_AREA)
 raise ValueError('not full 1280x1040 or genuine 640x383 world crop')

def runs(v):
 # v is a 1D column-support profile. Count separated runs, without considering left/right identity.
 m=(v>.18).astype('uint8')[None,:];m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((1,3),'uint8'))[0]
 borders=np.diff(np.r_[0,m,0].astype('i'));starts=np.flatnonzero(borders==1);ends=np.flatnonzero(borders==-1)
 grp=[(int(l),int(h)) for l,h in zip(starts,ends) if h-l>=3]
 n=len(v);byw=sorted(grp,key=lambda x:(-(x[1]-x[0]),x[0]));large=[(h-l)/n for l,h in byw[:2]]
 sep=abs(sum(byw[0])/2-sum(byw[1])/2)/n if len(byw)>1 else 0.
 return [min(5,len(grp))/5,sum(h-l for l,h in grp)/n,large[0] if large else 0.,large[1] if len(large)>1 else 0.,sep,float(np.mean(v))]

def encode(frame,spatial_encoder,pair_fn):
 w=source_world(frame);old=spatial_encoder(w);sm=cv2.resize(w,(192,115),interpolation=cv2.INTER_AREA)[:,6:-6]
 h,s,v=cv2.split(cv2.cvtColor(sm,cv2.COLOR_BGR2HSV));gold=(h>=12)&(h<=40)&(s>70)&(v>80);white=(s<60)&(v>190)
 shapes=[]
 for a,b in ((9,50),(38,80),(65,107)):
  for mask in (gold,white):
   shapes.extend(runs(mask[a:b].mean(0)))
 face,far=pair_fn(w);return np.r_[old,np.asarray(shapes+[float(face),float(far)],dtype='f')].astype('f')

def predict(net,x):
 m,s,w,b=net;z=np.clip((x-m)/s,-4,4)@w+b;pr=np.exp(z-z.max());return pr/pr.sum()

def crop_row(im):
 if im.shape !=(383,640,3):raise ValueError('only exact recorded world crop')
 sx=640/1280;sy=383/765
 def yy(y):return int(round((y-155)*sy))
 hsv=cv2.cvtColor(im[yy(280):yy(860)],cv2.COLOR_BGR2HSV);h,s,v=cv2.split(hsv)
 mask=((s<50)&(v>202)).astype(np.uint8);mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((max(1,round(4*sy)),max(1,round(17*sx))),np.uint8))
 discs=[]
 for c in cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
  x,y,w,t=cv2.boundingRect(c)
  if w<78*sx or t<18*sy or t>160*sy or w/sx<1.4*t/sy or cv2.contourArea(c)<.32*w*t:continue
  rim=hsv[y+t:y+t+round(50*sy),x:x+w]
  if len(rim)<15*sy or (rim[:,:,1]>90).mean()<.32:continue
  discs.append((x+w/2,y+t/2))
 facing=any(abs(x-u)>365*sx and abs(y-z)<44*sy for x,y in discs for u,z in discs)
 # Stock distant pair criteria, in the same known crop coordinate system.
 hsv=cv2.cvtColor(im[yy(180):yy(500)],cv2.COLOR_BGR2HSV)
 white=cv2.inRange(hsv,(0,0,208),(179,50,255));rim=cv2.inRange(hsv,(16,82,125),(37,255,255));rim|=cv2.inRange(hsv,(105,130,100),(130,255,255))
 pts=[]
 for c in cv2.findContours(white,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
  x,y,w,h=cv2.boundingRect(c)
  if not (90*sx<=w<=400*sx and 6*sy<=h<=46*sy and w/sx>=5*h/sy and y+h<300*sy):continue
  patch=rim[y+h:y+h+round(18*sy),x:x+w]
  if not patch.size or patch.mean()<75:continue
  pts.append((x,y))
 distant=any(abs(y-v)<28*sy and abs(x-u)>180*sx for i,(x,y) in enumerate(pts) for u,v in pts[i+1:])
 return bool(facing),bool(distant)

def local_feature(img,x,y):
 features=[]
 for w,h in [(88,80),(160,120)]:
  x0=max(0,int(x-w//2));x1=min(640,int(x+w//2));y0=max(0,int(y-h//2));y1=min(383,int(y+h//2))
  p=cv2.resize(img[y0:y1,x0:x1],(24,20),interpolation=cv2.INTER_AREA);hsv=cv2.cvtColor(p,cv2.COLOR_BGR2HSV);gray=cv2.cvtColor(p,cv2.COLOR_BGR2GRAY).astype('f')/255
  gx=cv2.Sobel(gray,cv2.CV_32F,1,0,ksize=3,scale=.25);gy=cv2.Sobel(gray,cv2.CV_32F,0,1,ksize=3,scale=.25);amp,ang=cv2.cartToPolar(gx,gy,angleInDegrees=True); bins=(ang*(6./180)).astype('i')%6
  for a,b in [(0,10),(10,20)]:
   for l,r in [(0,12),(12,24)]:
    hu,sa,va=cv2.split(hsv[a:b,l:r]); mask=(sa>65)&(va>56); hist=np.bincount((hu[mask]//15),minlength=12)/hu.size
    hist2=np.bincount(bins[a:b,l:r].ravel(),weights=amp[a:b,l:r].ravel(),minlength=6); hist2/=hist2.sum()+.01
    features.extend(np.r_[np.sqrt(hist),hist2, np.mean((hu>=12)&(hu<=40)&(sa>70)&(va>90)),np.mean((sa<60)&(va>190)),np.mean(va<65),np.mean(amp[a:b,l:r]>.12)])
 return np.asarray(features,dtype='f')

def heat(model,f):
 mean,scale,theta=model;a=np.c_[np.clip((f-mean)/scale,-4,4),np.ones(len(f),'f')];return 1/(1+np.exp(-np.clip(a@theta,-30,30)))

def aggregate(v):
 m=v.reshape(len(ys),len(xs));col=m.max(0); cols=np.argsort(-col);j=cols[0];j2=next(k for k in cols if abs(k-j)>=3);j3=next((k for k in cols if abs(k-j)>=2 and abs(k-j2)>=2),j2)
 return np.r_[col,m.max(1),float(col[j]),float(col[j2]),float(col[j3]),abs(j-j2)/len(xs),np.mean(col>.5),np.mean(col>.75),np.mean(col>.85),np.std(col)].astype('f')

def tilefeat(tile):
 p=cv2.resize(tile,(48,48),interpolation=cv2.INTER_AREA)
 h,s,v=cv2.split(cv2.cvtColor(p,cv2.COLOR_BGR2HSV))
 gold=(h>=12)&(h<=40)&(s>70)&(v>80)
 gray=cv2.cvtColor(p,cv2.COLOR_BGR2GRAY).astype(np.float32)/255
 gx=cv2.Sobel(gray,cv2.CV_32F,1,0,ksize=3,scale=.25);gy=cv2.Sobel(gray,cv2.CV_32F,0,1,ksize=3,scale=.25)
 m,ang=cv2.cartToPolar(gx,gy,angleInDegrees=True); bins=np.minimum(8,(ang%180/20).astype(int))
 # Angular gradients and local periodicity distinguished from pure color.
 hist=np.bincount(bins.ravel(),weights=(m*(.2+.8*gold)).ravel(),minlength=9); hist=np.sqrt(hist/(hist.sum()+1e-6))
 q=np.clip(m,0,.4)
 cor=[]
 for axis in (0,1):
  a=q if axis==0 else q.T
  for lag in (2,4,8):
   b=a[:-lag,:].ravel();c=a[lag:,:].ravel(); b=b-b.mean();c=c-c.mean()
   cor.append(float((b@c)/(np.linalg.norm(b)*np.linalg.norm(c)+1e-7)))
 d=np.r_[hist,np.maximum(0,cor)*.5].astype(np.float32);d/=np.linalg.norm(d)+1e-6
 return float(gold.mean()),float(np.mean((m>.12)&gold)),d

def repeated_descriptor(im):
 im=source_world(im); hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV); h,s,v=cv2.split(hsv); gold=(h>=12)&(h<=40)&(s>70)&(v>80)
 values=[]
 for y0,y1 in ((0,144),(32,208),(80,288)):
  for width in (72,112,160):
   centers=list(range(width//2,640-width//2+1,width//2))
   tiles=[tilefeat(im[y0:y1,c-width//2:c+width//2]) for c in centers]
   pairs=[]
   for i,x in enumerate(centers):
    for j in range(i+1,len(centers)):
     z=centers[j]
     if z-x<width+width//4:continue
     a,b,t=tiles[i];c,d,u=tiles[j]
     gap=gold[y0:y1,x+width//2:z-width//2];g=float(gap.mean()) if gap.size else 1.
     support=min(a,c);energy=min(b,d)
     sim=float(t@u);contrast=max(0,support-g)
     score=sim*support*energy
     pairs.append((score,score*contrast,sim,support,energy,contrast,(z-x)/640))
   arr=np.asarray(pairs,dtype=np.float32)
   if not len(arr):values +=[0.]*15;continue
   order=np.argsort(-arr[:,0]);q=arr[order[0]];p=arr[np.argmax(arr[:,1])];top=arr[order[:min(3,len(order))],:]
   values.extend([*q,*p,float(top[:,0].mean())])
 return np.asarray(values,np.float32)

xs=np.arange(24,640,48); ys=np.arange(20,181,40); coords=np.array([(x,y) for y in ys for x in xs],dtype="f")

LABELS=('multi_visible','single_feature_only','none_visible','abstain')
WEIGHTS = {
 'nested.npz':'df0df9c0451e9de6222ed05ae2643bc49d7612d2b6cf7130f81acec2c6c6d87e',
 'ensemble.npz':'e8279c03b89eabeab2e06762dedc5f320526400b966e42cdda67d72b7ee5ca72',
 'pilot.npz':'ba3631cef0841141a67c4a2ed5dcaf6a6eb5a7b50cafaca1e60848fa54c7a212',
 'spatial.npz':'8bcdf4bc8435e31f6c7ac8654c6b1ce049b142fc015744c938c1c083eb972a2a',
 'repeated.npz':'97fc8ea9849b52cde62fd9df80e8cd7178a849ebdc150f536ae2e4b89f32e973'
}
def read_head(name,landmark=False,root=None):
 p=(Path(root) if root is not None else Path(__file__).resolve().parent/'shadow_weights')/name
 if hashlib.sha256(p.read_bytes()).hexdigest()!=WEIGHTS[name]:raise ValueError('Frozen weights mismatch: '+name)
 with np.load(p,allow_pickle=False) as z:
  net=tuple(z[k].copy() for k in ('mean','scale','w','b'))
  pm=tuple(z[k].copy() for k in ('patch_mean','patch_scale','patch_theta')) if landmark else None
  if set(z.files)-{'mean','scale','w','b','patch_mean','patch_scale','patch_theta','classes','threshold'}:raise ValueError('Unexpected parameter keys')
 if not all(np.isfinite(v).all() for v in net+(pm or ())) or np.any(net[1]<=0) or (pm is not None and np.any(pm[1]<=0)):raise ValueError('Invalid data')
 if net[0].ndim!=1 or net[0].shape!=net[1].shape or net[2].shape!=(len(net[0]),3) or net[3].shape!=(3,):raise ValueError('Invalid shape')
 if pm is not None and (pm[0].shape!=pm[1].shape or pm[2].shape!=(len(pm[0])+1,)):raise ValueError('Invalid landmark shape')
 return pm,net
def decision(p):
 if p.shape!=(3,) or not np.isfinite(p).all() or abs(p.sum()-1)>1e-5:raise ValueError('Invalid scores')
 return CLASSES[int(p.argmax())] if p.max()>.85 else 'abstain'
def combine(old,auxiliary):
 if old not in LABELS or auxiliary not in LABELS:raise ValueError('Invalid label')
 return auxiliary if old=='abstain' and auxiliary in CLASSES[1:] else old
class Observer:
 """Frozen research observer, advisory only. No desktop capture, movement or ownership."""
 def __init__(self,root=None):
  self.nested=read_head('nested.npz',True,root);self.ensemble=read_head('ensemble.npz',True,root);self.pilot=read_head('pilot.npz',True,root);self.spatial=read_head('spatial.npz',False,root)[1];self.repeat=read_head('repeated.npz',False,root)[1]
 def score(self,frame):
  w=source_world(frame);base=encode(w,spatial_encode,crop_row);grid=np.stack([local_feature(w,x,y) for x,y in coords])
  def local(head):
   pm,net=head;return predict(net,np.r_[base,aggregate(heat(pm,grid))])
  p=local(self.nested);label=decision(p);base_score=p
  if label=='abstain':
   q=local(self.ensemble);head=decision(q);new=combine(label,head)
   if new!=label:base_score=q
   label=new
  if label=='abstain':
   q=local(self.pilot);head=decision(q);new=combine(label,head)
   if new!=label:base_score=q
   label=new
  if label=='abstain':
   q=predict(self.spatial,spatial_encode(w));head=decision(q);new=combine(label,head)
   if new!=label:base_score=q
   label=new
  baseline=label;aux='abstain';prob=None
  if baseline=='abstain':
   x=np.r_[base,repeated_descriptor(w)]
   if len(x)!=len(self.repeat[0]):raise ValueError('Wrong descriptor dimension')
   prob=predict(self.repeat,x);aux=decision(prob)
  result=combine(baseline,aux)
  assert (result=='multi_visible')==(baseline=='multi_visible')
  return dict(observer=result,baseline_observer=baseline,auxiliary_observer=aux,auxiliary_scores=None if prob is None else dict(zip(CLASSES,map(float,prob))),baseline_scores=dict(zip(CLASSES,map(float,base_score))),row_confirmation=baseline=='multi_visible',own_hive='not_evaluated',movement='not_evaluated',advisory_only=True)
