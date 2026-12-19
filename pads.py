import cv2
import numpy as np


def row(frame):
    # White discs with a yellow rim. Ignore the player, sky and toolbar.
    crop=frame[230:880,40:1240]
    hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
    white=cv2.inRange(hsv,(0,0,208),(179,50,255))
    gold=cv2.inRange(hsv,(17,82,160),(37,255,255))
    gold |= cv2.inRange(hsv,(105,130,135),(130,255,255))
    hits=[]
    for contour in cv2.findContours(white,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv2.boundingRect(contour)
        if w<86 or h<24 or cv2.contourArea(contour)<2400:continue
        region=gold[max(0,y-48):y+h+55,max(0,x-45):x+w+45]
        if region.mean()>28:
            hits.append(y+230+h*.55)
    return float(np.median(hits)) if hits else None


def distant_row(frame):
    """Two thin, aligned hive pads beyond the large leaderboard disc."""
    hsv=cv2.cvtColor(frame[180:500],cv2.COLOR_BGR2HSV)
    white=cv2.inRange(hsv,(0,0,208),(179,50,255))
    rim=cv2.inRange(hsv,(16,82,125),(37,255,255))
    rim |= cv2.inRange(hsv,(105,130,100),(130,255,255))
    hits=[]
    for contour in cv2.findContours(white,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv2.boundingRect(contour)
        if not (90<=w<=400 and 6<=h<=46 and w>=5*h and y+h<300):
            continue
        if rim[y+h:y+h+18,x:x+w].mean()<75:
            continue
        if any(abs(y-yy)<28 and abs(x-xx)>180 for xx,yy in hits):
            return True
        hits.append((x,y))
    return False
