"""Estimate effective walking speed relative to the calibrated spawn route."""
from statistics import median
import cv2

STEP = .42
REFERENCE_SPEED = 28
SECONDS_PER_HIVE = 1.46


def plates(frame):
    mask = cv2.inRange(frame[376:427], (210,)*3, (255,)*3)
    boxes = [cv2.boundingRect(c) for c in cv2.findContours(
        mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]]
    return sorted(x+w/2 for x,y,w,h in boxes if 80 <= w <= 165 and 15 <= h <= 42)


def shift(start, end):
    # Rightward walk moves the row left. Reject outliers and ambiguous jumps.
    offsets = [x-y for x in start for y in end if 29 < x-y < 142]
    if len(offsets)<3:
        return None
    d = median(offsets)
    if max(abs(x-d) for x in offsets)>10:
        return None
    return d


def estimate(start, middle, end):
    spacing = [b-a for a,b in zip(start,start[1:]) if 215 < b-a < 255]
    if len(spacing)<2:
        return None
    first, second = shift(start,middle), shift(end,middle)
    if first is None or second is None or abs(first-second)>10:
        return None
    speed = (first+second)/2 / median(spacing) * SECONDS_PER_HIVE * REFERENCE_SPEED / STEP
    return round(speed,1) if 14 <= speed <= 60 else None


def calibrate(io, shot):
    start=plates(shot())
    if len(start)<3:
        return None
    io.hold("D",STEP)
    io.hold("",.95)
    middle=plates(shot())
    io.hold("A",STEP)
    io.hold("",.95)
    return estimate(start,middle,plates(shot()))
