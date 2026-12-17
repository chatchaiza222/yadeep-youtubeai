"""Story review, approval and timing for Thai videos."""
import math
import re
import unicodedata

def duration_args(parser):
    g=parser.add_mutually_exclusive_group()
    g.add_argument("--seconds",type=int,help="เฉพาะเมื่อกำหนดความยาวเอง เช่น 90")
    g.add_argument("--minutes",type=float,help="เฉพาะเมื่อกำหนดความยาวเอง เช่น 1.5")
    parser.add_argument("--story",help="ไฟล์ JSON ที่มี scenes ครบเรื่อง ตั้งแต่เปิดเรื่องถึงบทสรุป")


# Apply only to a new video story. Existing plans keep their original scene indexes.
CTA_WORDS = re.compile(
    r"(?:กด|ฝาก|ช่วย|อย่าลืม|อย่าลืมกด|กดปุ่ม)(?:ไล[กคท]์?|ถูกใจ|(?:รูป)?หัวใจ|ใจให้|ติดตาม|ซับสไคร|ฟอลโล|แชร์|คอมเมนต์|like|subscribe|heart|[❤♥💕💖])"
    r"|(?:แตะ|ส่ง|แปะ)(?:รูป)?(?:หัวใจ|[❤♥💕💖])|ติดตาม(?:ช่อง|พวกเรา|เราได้)|กดกระดิ่ง|ไล[กคท]์?เป็นกำลังใจ|subscribe|likeandfollow",re.I)

def with_outro(scenes,story):
    opts=story if isinstance(story,dict) else {}
    outro=opts.get("outro",True)
    if outro is False:return scenes
    if any(s.get("kind")=="outro" for s in scenes):
        if scenes[-1].get("kind")!="outro" or not scenes[-1].get("visual"):
            raise ValueError("ออกแบบภาพต่อจากฉากสรุปใน visual ของช่วงปิดท้าย")
        return scenes
    ending="".join(re.sub(r"\s+","",s["say"]) for s in scenes[-2:])
    if CTA_WORDS.search(ending):
        return scenes
    if not isinstance(outro,dict) or not all(isinstance(outro.get(k),str) and outro[k].strip() for k in ("say","visual")):
        raise ValueError("ออกแบบ outro เองตามเรื่อง ใส่ say ชวนผู้ชมมีส่วนร่วมให้เข้ากับเรื่อง พร้อม visual ที่บอกว่าภาพเคลื่อนต่อจากฉากสรุปอย่างไร ถ้าไม่ใช้ให้ตั้ง outro เป็น false")
    narrator=next((s for s in scenes if s.get("speaker","ผู้บรรยาย")=="ผู้บรรยาย"),scenes[0])
    cta=dict(outro,kind="outro")
    cta.setdefault("emotion","warm")
    cta.setdefault("pause",.55)
    if "speaker" in narrator:cta.setdefault("speaker",narrator["speaker"])
    return [*scenes,cta]

def story_scenes(path):
    if not path:return None
    import json
    from pathlib import Path
    story=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    scenes=story.get("scenes") if isinstance(story,dict) else story
    if (not isinstance(scenes,list) or not scenes or
        any(not isinstance(s,dict) or not isinstance(s.get("say"),str) or not s["say"].strip() for s in scenes)):
        raise ValueError("เขียนบทให้ครบทุกช่วงใน scenes พร้อมคำพูด say และตอนจบก่อนประเมินเวลา")
    return scenes if Path(path).name=="plan.json" else with_outro(scenes,story)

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

def story_id(scenes):
    import hashlib,json
    fields=[[(s.get(k) or "") for k in ("say","speaker")] for s in scenes]
    return hashlib.sha256(json.dumps(fields,ensure_ascii=False).encode("utf8")).hexdigest()

def review(args):
    from pathlib import Path
    import json
    scenes=story_scenes(args.story)
    content=[s for s in (scenes or []) if s.get("kind")!="outro"]
    if len(content)<2 or not str(content[-1].get("visual") or "").strip():
        raise ValueError("ใส่บทเปิด เนื้อหา คำสรุป และภาพปิดใน visual ฉากสุดท้าย")
    path=Path(args.story)
    mark=path.with_name(path.name+".review.json")
    digest=story_id(scenes)
    if args.approve:
        if not mark.is_file() or json.loads(mark.read_text(encoding="utf8")).get("story")!=digest:
            raise ValueError("ยังไม่ได้แสดงบทนี้หรือมีการแก้ไข ให้ส่งบทใหม่ก่อนยืนยัน")
        print("บันทึกการยืนยันบทแล้ว")
    else:
        for n,s in enumerate(scenes,1):
            label="คำชวนท้ายคลิป" if s.get("kind")=="outro" else "เปิดเรื่อง" if n==1 else "สรุปเนื้อหา" if n==len(content) else f"ช่วงที่ {n}"
            print(label+" — "+s["say"].strip())
            if str(s.get("visual") or "").strip():
                print(("ภาพปิด" if n==len(scenes) else "ภาพ")+" — "+s["visual"].strip())
        print(duration_message(duration_seconds(args,scenes)))
        print("เนื้อเรื่องนี้โอเคไหมครับ? ถ้าผ่าน ผมจะทำภาพคอนเซปต์ 3 แบบในภาพเดียวให้เลือกครับ")
    mark.write_text(json.dumps(dict(story=digest,approved=args.approve)),encoding="utf8")

def story_source(parser):
    parser.add_argument("--user-story",action="store_true",
        help="เฉพาะเมื่อผู้ใช้ส่งเนื้อเรื่องครบเองและคงสาระเดิม ห้ามใช้กับเรื่องที่ AI แต่งหรือเติมช่วงสำคัญ")

def approved_story(path,user_story=False):
    if not path:
        if user_story:raise ValueError("--user-story ต้องระบุ --story")
        return None
    import json
    from pathlib import Path
    scenes=story_scenes(path)
    if user_story:return scenes
    mark=Path(str(path)+".review.json")
    state=json.loads(mark.read_text(encoding="utf8")) if mark.is_file() else {}
    if not state.get("approved") or state.get("story")!=story_id(scenes):
        raise ValueError("ส่งบทผ่าน yadeep.py review --story ให้ผู้ใช้ดูก่อน แล้วใช้ --approve เมื่อผู้ใช้ยืนยันบทนี้แล้ว")
    return scenes
