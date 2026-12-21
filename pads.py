import cv2
import numpy as np


def _near_hits(frame):
    # White discs with a yellow rim. Ignore the player, sky and toolbar.
    crop=frame[230:880,40:1240]
    hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
    white=cv2.inRange(hsv,(0,0,208),(179,50,255))
    gold=cv2.inRange(hsv,(17,82,160),(37,255,255))
    gold |= cv2.inRange(hsv,(105,130,135),(130,255,255))
    for contour in cv2.findContours(white,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv2.boundingRect(contour)
        if w<86 or h<24 or cv2.contourArea(contour)<2400:continue
        region=gold[max(0,y-48):y+h+55,max(0,x-45):x+w+45]
        if region.mean()>28:
            yield x+40,y+230,w,h


def row(frame):
    hits=[y+h*.55 for x,y,w,h in _near_hits(frame)]
    return float(np.median(hits)) if hits else None


def near_pose(frame, y):
    """Contour geometry underlying the already accepted near-row median."""
    return [hit for hit in _near_hits(frame) if abs(hit[1]+hit[3]*.55-y)<=12]


def _distant_hits(frame):
    """Stock contours and rims: same filters for row and local corroboration."""
    hsv=cv2.cvtColor(frame[180:500],cv2.COLOR_BGR2HSV)
    white=cv2.inRange(hsv,(0,0,208),(179,50,255))
    rim=cv2.inRange(hsv,(16,82,125),(37,255,255))
    rim |= cv2.inRange(hsv,(105,130,100),(130,255,255))
    for contour in cv2.findContours(white,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv2.boundingRect(contour)
        if not (90<=w<=400 and 6<=h<=46 and w>=5*h and y+h<300):
            continue
        strength=rim[y+h:y+h+18,x:x+w].mean()
        if strength<75:
            continue
        yield x,y+180,w,h,float(strength)


def distant_row(frame):
    """Two thin, aligned hive pads beyond the large leaderboard disc."""
    hits=[]
    for x,y,w,h,rim in _distant_hits(frame):
        if any(abs(y-yy)<28 and abs(x-xx)>180 for xx,yy in hits):
            return True
        hits.append((x,y))
    return False


def matching_pose(a,b):
    return all(abs(x-y)<=limit for x,y,limit in zip(a[:4],b[:4],(12,9,15,6)))


def same_distant_pair(before,after):
    def pairs(frame):
        ordered=sorted(_distant_hits(frame))
        return [(a,b) for i,a in enumerate(ordered) for b in ordered[i+1:]
                if abs(a[1]-b[1])<28 and b[0]-a[0]>180]
    return sum(abs((a[1][0]-a[0][0])-(b[1][0]-b[0][0]))<=14 and
               all(matching_pose(x,y) for x,y in zip(a,b))
               for a in pairs(before) for b in pairs(after))==1


def facing_row(frame):
    """Several white tops with coloured rims at one depth in front of the hives."""
    hsv=cv2.cvtColor(frame[280:860],cv2.COLOR_BGR2HSV)
    h,s,v=cv2.split(hsv)
    mask=((s<50)&(v>202)).astype(np.uint8)
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((4,17),np.uint8))
    discs=[]
    for c in cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,t=cv2.boundingRect(c)
        if w<78 or t<18 or t>160 or w<1.4*t or cv2.contourArea(c)<.32*w*t:
            continue
        region=hsv[y+t:y+t+50,x:x+w]
        if len(region)<15 or (region[:,:,1]>90).mean()<.32:
            continue
        discs.append((x+w/2,y+t/2))
    return any(abs(x-u)>365 and abs(y-v)<44 for x,y in discs for u,v in discs)


def slab_edge(frame):
    """Yellow diagonal against a wood strip, observed before the blocked right step."""
    view=cv2.resize(frame[355:872,460:1216],(378,258),interpolation=cv2.INTER_AREA)
    h,s,v=cv2.split(cv2.cvtColor(view,cv2.COLOR_BGR2HSV))
    gold=(h>=26)&(h<=34)&(s>205)&(v>75)
    wood=(h>=9)&(h<=20)&(s>72)&(s<190)&(v>65)
    if gold.mean()<.45 or wood.mean()<.07:
        return False
    # Count only rows where a broad gold area meets wood with a consistent slope.
    ys=np.arange(20,230,3)
    xs=np.argmax(~gold[ys,60:],axis=1)+60
    valid=(xs>120)&(xs<355)&wood[ys,np.minimum(377,xs+10)]
    if valid.sum()<35:
        return False
    a,b=np.polyfit(ys[valid],xs[valid],1)
    return bool(.55<a<1.10 and 95<b<200 and np.median(abs(xs[valid]-a*ys[valid]-b))<6)


def lane_height(frame):
    """Height of a real pad beside the avatar, excluding overhead tools and bees."""
    hits=[]
    for x,y,w,h in _near_hits(frame):
        if y<320 or w<150 or max(0, min(x+w,440)-x, x+w-max(x,840))<78:
            continue
        if w<1.5*h and x>42 and x+w<1238:
            continue
        hits.append(y+.55*h)
    return float(np.median(hits)) if hits else None


def pad_ahead(frame):
    """A hive disc just ahead of the feet. Exclude the central backpack."""
    top=cv2.cvtColor(frame[155:420,260:1020],cv2.COLOR_BGR2HSV)
    gold=cv2.inRange(top,(14,105,115),(37,255,255))
    if gold.mean()<60:return False
    # The player can cover the middle of the disc. Look for an exposed
    # white flank, then a gold rim immediately below that same flank.
    for x in (336,785):
        strip=cv2.cvtColor(frame[420:825,x:x+160],cv2.COLOR_BGR2HSV)
        white=cv2.inRange(strip,(0,0,190),(179,50,255))
        rim=cv2.inRange(strip,(14,105,115),(37,255,255))
        valid=((white[42:192].mean(axis=0)>130)&(rim[252:355].mean(axis=0)>125))
        if valid.sum()>=48 and white[245:360].mean()<65:
            return True
    return False


def club_pad(frame):
    """Green lettering on white beside the red and blue panels at the left end."""
    for side in (slice(0,550),slice(730,1280)):
        h,s,v=cv2.split(cv2.cvtColor(frame[210:890,side],cv2.COLOR_BGR2HSV))
        panel=(s[:300]>75)&(v[:300]>48)
        blue=((h[:300]>96)&(h[:300]<125)&panel)
        red=(((h[:300]<9)|(h[:300]>174))&panel)
        if blue.sum()<1600 or red.sum()<1600:
            continue
        white=(s[235:]<46)&(v[235:]>182)
        green=(h[235:]>53)&(h[235:]<83)&(s[235:]>64)&(v[235:]>143)
        # Green letters are bounded by white on both sides, unlike grass.
        enclosed=green[:,32:-32]&white[:,:-64]&white[:,64:]
        if white.mean()>.23 and enclosed.sum()>900:
            return True
    return False
