"""Small scene classifier for the Pine return. No CUDA runtime required."""
from pathlib import Path
import cv2
import numpy as np

def features(image):
    small=cv2.resize(image,(96,78),interpolation=cv2.INTER_AREA)[13:66,5:91]
    # Drop HUD, inventory, and text above the field.
    return cv2.resize(small,(10,6),interpolation=cv2.INTER_AREA).astype(np.float32).reshape(-1)/255

def load():
    try:
        with np.load(Path(__file__).with_name("pine_net.npz")) as data:
            return tuple(data[k] for k in ("mean","scale","w","b","v","c"))
    except (OSError,ValueError,KeyError):
        return None

MODEL=load()

def predict(image):
    if MODEL is None:return "unknown",0.
    mean,scale,w,b,v,c=MODEL
    x=(features(image)-mean)/scale
    scores=np.tanh(x@w+b)@v+c
    probs=np.exp(scores-scores.max())
    i=int(probs.argmax())
    return ("pine","road","hive","tree")[i],float(probs[i]/probs.sum())
