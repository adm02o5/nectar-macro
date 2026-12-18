import numpy as np,cv2,tokens
from pathlib import Path
base=Path(__file__).resolve().parent/'training'
pos={'dc':[2,10,12,30,33,66,75,76,80,98,110,159,166,171,172], 'da':[42,63,64,112,133,144,145,195,224,248,273,278,279,280,300,302],
     'db':[9,42,49,58,59,62,88,90,93,113,114,128,131,138,142,144,147,153,157,164,188,221,225,245,251,260,265,279,283,284,285,286,288,296,305,306,311,312,316,317],
     'a':[13,82,94,116,132]}
X=[];Y=[]
rng=np.random.default_rng(42)
for k,ids in pos.items():
 a=np.load(base/(k+'.npz'))
 for i,(img,(_,_,w,h)) in enumerate(zip(a['images'],a['data'])):
  if k=='a' and i not in ids: continue
  for j in range(24 if i in ids else 2):
   t=img
   if j:
    t=cv2.warpAffine(img,cv2.getRotationMatrix2D((24,24),rng.uniform(-14,14),rng.uniform(.89,1.08)),(48,48),borderMode=cv2.BORDER_REPLICATE)
    if j%2:t=t[:,::-1]
    t=cv2.convertScaleAbs(t,alpha=rng.uniform(.55,1.5))
   X.append(tokens.features(t,w,h))
   Y.append(1 if i in ids else -1)
x=np.array(X)
y=np.array(Y,np.float32).reshape(-1,1)
x=x.astype('float32')
y=(y+1)*.5
avg=x.mean(0)
scale=x.std(0).clip(.09)
x=((x-avg)/scale).clip(-4,4)
W=rng.normal(size=(102,48)).astype('float32')*.1
b=np.zeros(48,np.float32)
V=rng.normal(size=(48,1)).astype('float32')*.12
c=np.zeros(1,np.float32)
params=[W,b,V,c]
m=[0]*4
v=[0]*4
for i in range(1,901):
 idx=rng.integers(len(x),size=128)
 z=x[idx]
 h=np.tanh(z@W+b)
 d=(1/(1+np.exp(-(h@V+c)))-y[idx])/len(z)
 dh=d@V.T*(1-h*h)
 for k,g in enumerate([z.T@dh+.0007*W,dh.sum(0),h.T@d+.0007*V,d.sum(0)]):
  m[k]=.9*m[k]+.1*g
  v[k]=.99*v[k]+.01*g*g
  params[k]-=.004*m[k]/(np.sqrt(v[k])+1e-7)
np.savez(base.parent/'token_net.npz',avg=avg,scale=scale,W=W,b=b,V=V,c=c)
