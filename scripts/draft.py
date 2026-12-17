"""Target duration and local timing for a soundless, full-story preview."""
import math
import unicodedata

def duration_args(parser):
    g=parser.add_mutually_exclusive_group()
    g.add_argument("--seconds",type=int,help="เฉพาะเมื่อกำหนดความยาวเอง เช่น 90")
    g.add_argument("--minutes",type=float,help="เฉพาะเมื่อกำหนดความยาวเอง เช่น 1.5")
    parser.add_argument("--story",help="ไฟล์ JSON ที่มี scenes ครบเรื่อง ตั้งแต่เปิดเรื่องถึงบทสรุป")

def story_scenes(path):
    if not path:return None
    import json
    from pathlib import Path
    story=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    scenes=story.get("scenes") if isinstance(story,dict) else story
    if (not isinstance(scenes,list) or not scenes or
        any(not isinstance(s,dict) or not isinstance(s.get("say"),str) or not s["say"].strip() for s in scenes)):
        raise ValueError("เขียนบทให้ครบทุกช่วงใน scenes พร้อมคำพูด say และตอนจบก่อนประเมินเวลา")
    return scenes

def estimate_seconds(scenes):
    """Rough Thai narration timing, using base characters, pauses and explicit visual holds."""
    exact=0.0
    estimated=0.0
    for scene in scenes:
        if "seconds" in scene:
            hold=float(scene["seconds"])
            if not math.isfinite(hold) or hold<=0:raise ValueError("ตรวจเวลารายฉาก")
            exact+=hold
            continue
        words=scene["say"].strip()
        if not words:raise ValueError("เติมบทให้ครบก่อนประเมินเวลา")
        letters=sum(unicodedata.category(c)[0] in "LN" for c in words)
        pause=float(scene.get("pause",.25))
        if not math.isfinite(pause) or pause<0:raise ValueError("ตรวจช่วงพักท้ายฉาก")
        estimated+=max(1.25,letters/8.4)+pause
    if not estimated:
        if not exact:raise ValueError("ยังไม่มีบทสำหรับประเมินเวลา")
        return round(exact,6)
    return max(1,round(exact+estimated))

def duration_seconds(args,scenes=None):
    if args.minutes is None and args.seconds is None:
        return estimate_seconds(scenes) if scenes else None
    seconds=args.seconds if args.minutes is None else args.minutes*60
    if not math.isfinite(seconds) or seconds<=0 or not math.isclose(seconds,round(seconds),abs_tol=1e-7):
        raise ValueError("ระบุเวลาเป็นจำนวนวินาทีเต็มที่มากกว่าศูนย์")
    return round(seconds)

def duration_message(seconds):
    minutes,rest=divmod(max(1,round(seconds)),60)
    label=" ".join(v for v in [f"{minutes} นาที" if minutes else "", f"{rest} วินาที" if rest else ""] if v)
    return f"จากเนื้อหา คลิปนี้น่าจะยาวประมาณ {label}ครับ ถ้าอยากให้ยาวกว่านี้ก็บอกได้เลย"

def preview_timing(plan,fps):
    """Allocate whole frames. Explicit scene durations reserve time before weighted allocation."""
    seconds=plan.get("seconds")
    total=float(estimate_seconds(plan["scenes"]) if seconds is None else seconds)
    if not math.isfinite(total) or total<=0:
        raise ValueError("ตรวจค่า seconds ในแผน หรือเอาค่านี้ออกเพื่อประเมินจากบทเต็ม")
    frames=round(total*fps)
    if plan.get("seconds") is None and all("seconds" in s for s in plan["scenes"]):
        frames=sum(round(float(s["seconds"])*fps) for s in plan["scenes"])
    scenes=plan["scenes"]
    lengths=[0]*len(scenes)
    weights={}
    for i,s in enumerate(scenes):
        if "seconds" in s:
            length=float(s["seconds"])
            if not math.isfinite(length) or length<1/fps:
                raise ValueError(f"ตรวจ seconds ของฉาก {i+1} ต้องยาวอย่างน้อยหนึ่งเฟรม")
            lengths[i]=round(length*fps)
        else:
            letters=sum(1 for c in s["say"] if unicodedata.category(c)[0] in "LN")
            weights[i]=max(8,letters)+12*max(0,float(s.get("pause",.25)))
    available=frames-sum(lengths)
    if available<len(weights) or (not weights and available!=0):
        raise ValueError("ปรับเวลารายฉากให้รวมเท่ากับเวลาคลิป หรือลบ seconds รายฉากเพื่อให้ระบบแบ่งเวลา")
    if weights:
        # Reserve a short hold even for brief labels, spread the balance by speaking length.
        hold=min(fps,available//len(weights))
        extra=available-hold*len(weights)
        norm=sum(weights.values())
        shares={i:extra*w/norm for i,w in weights.items()}
        for i,x in shares.items():
            lengths[i]=hold+math.floor(x)
        for i in sorted(weights,key=lambda j:shares[j]%1,reverse=True)[:frames-sum(lengths)]:
            lengths[i]+=1
    beats=[]
    cursor=0
    for s,count in zip(scenes,lengths):
        start=cursor/fps
        cursor+=count
        end=cursor/fps
        pause=min(max(0,float(s.get("pause",.25))),(end-start)/2)
        beats.append(dict(start=start,end=end,speechEnd=end-pause,caption=s.get("caption") or s["say"]))
    return dict(draft=True,seconds=frames/fps,frameCount=frames,fps=fps,scenes=beats)
