"""Shared frame geometry for concept briefs, interactive review and final video."""
from fractions import Fraction
import re

def aspect(value):
    text=str(value).strip().lower().translate(str.maketrans("๐๑๒๓๔๕๖๗๘๙","0123456789"))
    parts=re.fullmatch(r"(\d{1,5}(?:\.\d{1,4})?)\s*(?::|x|×|ต่อ|/)\s*(\d{1,5}(?:\.\d{1,4})?)",text)
    if not parts or not all(float(k)>0 for k in parts.groups()):
        raise ValueError("ใส่สัดส่วนกว้างต่อสูง เช่น 16:9, 9:16 หรือ 4:5")
    w,h=map(Fraction,parts.groups())
    # Pixel dimensions, e.g. 1080x1350 or 3840x2160.
    if min(w,h)>=240 and all(k.denominator==1 for k in (w,h)):
        if max(w,h)>8192 or w%2 or h%2:
            raise ValueError("ระบุขนาดเป็นจำนวนพิกเซลคู่ ไม่เกิน 8192 ต่อด้าน")
        return f"{w}:{h}"
    r=(w/h).limit_denominator(1000)
    if not r or min(r.numerator,r.denominator)>=240 or max(r.numerator,r.denominator)>4096:
        raise ValueError("โปรดระบุสัดส่วนเป็นจำนวนเต็ม เช่น 4:5")
    return f"{r.numerator}:{r.denominator}"

def frame_size(value):
    w,h=map(int,aspect(value).split(":"))
    if min(w,h)>=240:return w,h
    unit=2*max(1,round(min(1080/min(w,h),3840/max(w,h))/2))
    width,height=w*unit,h*unit
    if max(width,height)>8192 or min(width,height)<80:
        raise ValueError("สัดส่วนนี้เกินขนาดเฟรมที่รองรับ")
    return width,height

def geometry(value):
    w,h=frame_size(value)
    portrait=h>w
    return dict(width=w,height=h,safeX=round(.06*w),safeTop=round(.075*h),
                safeBottom=round((.115 if portrait else .085)*h),isPortrait=portrait)
