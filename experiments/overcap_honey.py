"""Independent, positive-only OCR for saved pollen over the displayed capacity."""
import re

import cv2

import quests


_DIGITS=r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
_FRACTION=rf"({_DIGITS})\s*/\s*({_DIGITS})"


def bounded_overcap_pair(text):
    m=re.fullmatch(_FRACTION,text.strip())
    if not m:
        return None
    count,cap=(int(word.replace(",","")) for word in m.groups())
    # The observed saved bag is 105.9% of capacity. Stop above 110% rather
    # than generalizing to arbitrary OCR overflows or altered capacity.
    return (count,cap) if 0<cap<count and 10*count<=11*cap else None


def read_overcap(frame):
    crop=frame[31:50,700:910]
    large=cv2.resize(crop,None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC)
    rgb_masks=[cv2.inRange(large,(t,)*3,(255,)*3) for t in (125,165)]
    green=cv2.resize(crop[:,:,1],None,fx=4,fy=4,interpolation=cv2.INTER_LINEAR)
    _,native_green=cv2.threshold(green,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
    masks=[*rgb_masks,native_green]
    pairs=[]
    for mask in masks:
        pad=cv2.copyMakeBorder(255-mask,16,16,16,16,cv2.BORDER_CONSTANT,value=255)
        pairs.append(bounded_overcap_pair(quests.ocr(pad,7)))
    return pairs[0] if pairs[0] is not None and pairs[0]==pairs[1]==pairs[2] else None
