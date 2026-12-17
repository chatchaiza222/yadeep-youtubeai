"""เก็บภาพจาก Codex ImageGen หนึ่งไฟล์สามแบบให้เลือก แล้วส่งแบบที่เลือกไปทำวิดีโอ"""
import argparse
import hashlib
import shutil
import sys
from datetime import datetime
from pathlib import Path
from html import escape
from yadeep import ASSETS, get_style, save, load, video_home, verify_plan, animation_reference, show_animation
from typography import resolve
from aspect import aspect
from draft import story_source, duration_args, duration_seconds, approved_story, story_id, duration_message

NUMBERS = (1, 2, 3)

def concept_brief(args,style,number):
    """Describe a complete title frame for Codex ImageGen. This script never draws text."""
    index=number-1
    headline=(args.headline or args.topic).strip()
    if not headline:
        raise ValueError("ใส่คำเปิดที่ต้องเห็นจริงในภาพ")
    default_moods=("สะดุดตา มีพลัง คอนทราสต์สูง","น่าค้นหา แสงมีมิติ ละเมียด","เป็นกันเอง สนุก มีชีวิตชีวา")
    default_type=("ตัวหนากระชับ เน้นคำสำคัญด้วยสีตัด","ตัวหนาเรียบคม เล่นแสงบนตัวอักษร","ตัวกลมหนา ดูอบอุ่น มีจังหวะสนุก")
    default_layout=("วัตถุหลักระยะใกล้ทางขวา หัวเรื่องใหญ่ทางซ้าย",
                    "ภาพเปิดแบบภาพยนตร์ มีระยะลึก จัดหัวเรื่องด้านบน",
                    "มุมมองแปลกใหม่ ตัวแบบมีท่าทางชัดเจน หัวเรื่องมีจังหวะเข้ากับภาพ")
    mood=(args.moods or default_moods)[index].strip()
    lettering=(args.lettering or default_type)[index].strip()
    composition=(args.layouts or default_layout)[index].strip()
    return dict(name="",motion="",generator="Codex imagegen",headline=headline,
                mood=mood,lettering=lettering,layout=composition,visualFacts=args.visual_facts,
                artDirection=style["en"],panel=number)

def sheet_brief(args,briefs):
    """One native ImageGen asset. Each numbered panel is a direction, never a video background."""
    w,h=map(int,args.aspect.split(":"))
    rows=w>=h
    order="three equal rows from top to bottom" if rows else "three equal columns from left to right"
    shape=f"{w}:{h*3}" if rows else f"{w*3}:{h}"
    parts=[
        f"Create ONE contact sheet (overall ratio near {shape}) in {order}. Exactly 3 panels, "
        f"each a complete Thai video opening composition framed for {args.aspect}. "
        "Separate with hairline dividers. No shared header, footer, logo, watermark or interface.",
        f"Topic: {args.topic.strip()}. Verified constraints: {args.visual_facts or 'Only physically plausible real events.'} "
        "Respect anatomy, materials, scale and causality. No fantasy or invented evidence.",
        f"Draw this exact Thai headline ONCE INSIDE EACH panel: «{briefs[0]['headline']}». "
        "No quotation marks. Preserve Thai spelling, vowels and tone marks. Keep the title clear of the subject. "
        "Add only a small number badge 1, 2, 3 in reading order. No other text.",
        "Make the three frames visually distinct. Design clear, separable subjects, foreground and background "
        "for real object animation, not static posters. Use original art.",
    ]
    for b in briefs:
        parts.append(f"Panel {b['panel']}: {b['artDirection']}. {b['mood']}. {b['layout']}. Type: {b['lettering']}.")
    return dict(layout="rows" if rows else "columns",aspect=args.aspect,
                prompt="\n".join(parts),panels=briefs)

def init(args):
    if not args.topic.strip():
        raise ValueError("ต้องมีเรื่องก่อนทำภาพคอนเซปต์")
    scenes = approved_story(args.story,args.user_story)
    seconds = duration_seconds(args, scenes)
    styles = [get_style(name) for name in args.styles]
    briefs = [concept_brief(args,style,i) for i,style in zip(NUMBERS,styles)]
    folder = video_home() / "projects" / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-concepts")
    folder.mkdir(parents=True, exist_ok=False)
    for i, style in zip(NUMBERS, styles):
        base = folder / f"{i:02}"
        (base / "media").mkdir(parents=True)
        save(base / "plan.json", dict(topic=args.topic,style=style["id"],aspect=args.aspect,
            storySource='user' if args.user_story else 'reviewed' if args.story else 'legacy',approvedStory=story_id(scenes) if scenes else None,seconds=seconds, palette=style["palette"],scenes=scenes or [],
            concept=briefs[i-1],**resolve(style["id"])))
    save(folder/"imagegen-sheet.json",sheet_brief(args,briefs))
    print(folder)
    if seconds:print(duration_message(seconds))
    print("ใช้ prompt จาก imagegen-sheet.json กับ Codex imagegen ครั้งเดียว ให้ครบสามแบบในภาพเดียว ตรวจแล้วใช้ preview --sheet")

def fingerprint(base):
    result = hashlib.sha256()
    for p in [base / "plan.json", base / "scene.js"] + sorted((base / "media").rglob("*")):
        if p.is_file():
            result.update(p.relative_to(base).as_posix().encode())
            result.update(hashlib.sha256(p.read_bytes()).digest())
    return result.hexdigest()

def gallery(folder, plan, manifest):
    cards = []
    for item in manifest:
        i = item["number"]
        name, motion = escape(item["name"]), escape(item["motion"])
        mood = escape(item.get("mood",""))
        path = item["file"]
        link=f'<a href="{path}" target="_blank" rel="noopener"><img src="{path}" alt="{name}"></a>'
        cards.append('<article>'+('' if item.get("sheet") else link)+
                     f'<h2><i>{i:02}</i>{name}</h2><p>{mood or motion}</p>'
                     f'<button data-number="{i}">คัดลอกคำตอบแบบ {i}</button></article>')
    html = (ASSETS / "concepts.html").read_text(encoding="utf-8-sig")
    html = html.replace("{{topic}}", escape(plan["topic"])).replace("{{aspect}}", plan["aspect"])
    if manifest[0].get("sheet"):
        path=manifest[0]["file"]
        html=html.replace("<section>",f'<a class="sheet" href="{path}" target="_blank" rel="noopener"><img src="{path}" alt="เปรียบเทียบแบบ 1 2 และ 3"></a><section>')
    (folder / "index.html").write_text(html.replace("{{cards}}", "".join(cards)), encoding="utf-8")
    print(folder / "index.html")

def image_data(path):
    if not path.is_file():
        raise ValueError(f"ไม่พบไฟล์ภาพ {path.name}")
    data=path.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n") and b"IEND" in data[-32:]:
        ext="png"
    elif data.startswith(b"\xff\xd8\xff") and data.rstrip().endswith(b"\xff\xd9"):
        ext="jpg"
    elif data[:4]==b"RIFF" and data[8:12]==b"WEBP" and len(data)>30:
        ext="webp"
    else:
        raise ValueError(f"{path.name} ต้องเป็นไฟล์ PNG, JPEG หรือ WebP ที่สร้างจาก Codex")
    return ext,hashlib.sha256(data).hexdigest(),data

def preview(args):
    """Store one unmodified sheet. Allow three originals from older projects."""
    folder=args.folder.resolve()
    if (folder/"production").exists() or (folder/"concepts.json").exists():
        raise ValueError("มีชุดภาพอยู่แล้ว ใช้ init เพื่อเก็บชุดใหม่แยกจากงานเดิม")
    sheet=bool(args.sheet)
    images=[image_data(args.sheet)]*3 if sheet else [image_data(path) for path in args.images]
    if not sheet and len({digest for ext,digest,data in images})!=3:
        raise ValueError("ต้องใช้ภาพจาก imagegen คนละไฟล์ทั้ง 3 แบบ ห้ามส่งภาพซ้ำ")
    plans=[load(folder/f"{i:02}"/"plan.json") for i in NUMBERS]
    if len({(p["topic"],p["aspect"],p.get("seconds")) for p in plans})!=1:
        raise ValueError("ทั้งสามภาพต้องใช้เรื่อง เวลาและสัดส่วนเดียวกัน")
    if any((folder/f"{i:02}"/"scene.js").exists() for i in NUMBERS):
        raise ValueError("ใช้ชุดใหม่สำหรับภาพจาก Codex โดยไม่สร้าง scene.js ก่อนเลือก")
    manifest=[]
    for i,plan,(ext,digest,data) in zip(NUMBERS,plans,images):
        base=folder/f"{i:02}"
        label=(args.names[i-1] if args.names else plan["concept"].get("name")) or f"แบบ {i}"
        motion=(args.motions[i-1] if args.motions else plan["concept"].get("motion")) or ""
        dest=folder/("sheet."+ext) if sheet else base/"media"/("concept."+ext)
        if not sheet or i==1:
            dest.write_bytes(data)
        plan["concept"].update(name=label,motion=motion,generator="Codex imagegen",
                               reference=("../" if sheet else "media/")+dest.name,sha256=digest,
                               panel=i,sheet=sheet,referenceOnly=True)
        save(base/"plan.json",plan)
        name=dest.relative_to(folder).as_posix()
        meta=plan["concept"]
        manifest.append(dict(number=i,sheet=sheet,name=label,motion=motion,style=plan["style"],
                             headline=meta.get("headline",plan["topic"]),mood=meta.get("mood",""),
                             lettering=meta.get("lettering",""),layout=meta.get("layout",""),
                             source=fingerprint(base),image=digest,file=name))
        print(i,label,dest)
    save(folder/"concepts.json",manifest)
    gallery(folder,plans[0],manifest)
    print("แสดงภาพรวม แล้วถามให้เลือกแบบ 1, 2 หรือ 3" if sheet else "แสดงชุดเดิมแล้วถามให้เลือกแบบ 1, 2 หรือ 3")

def select(args):
    folder=args.folder.resolve()
    src=folder/f"{args.number:02}"
    dst=folder/"production"
    item=load(folder/"concepts.json")[args.number-1]
    legacy="file" not in item
    rel=item.get("file",f"concept-{args.number:02}.jpg")
    file=(folder/rel).resolve()
    if (not file.is_relative_to(folder) or not file.is_file() or item["number"]!=args.number
            or fingerprint(src)!=item["source"] or hashlib.sha256(file.read_bytes()).hexdigest()!=item["image"]):
        raise ValueError("ต้นฉบับเปลี่ยนไปแล้ว ตรวจชุดภาพก่อนเลือก")
    if dst.exists():
        raise ValueError("มีโฟลเดอร์ production แล้ว ให้ทำงานต่อในโฟลเดอร์เดิม")
    plan=load(src/"plan.json")
    if legacy or plan.get("scenes"):
        plan=verify_plan(src)
    if not legacy and (src/plan["concept"]["reference"]).resolve()!=file:
        raise ValueError("ภาพที่เลือกไม่ตรงกับแผน")
    dst.mkdir()
    shutil.copytree(src/"media",dst/"media")
    if not legacy:
        ref=dst/"references"/file.name
        ref.parent.mkdir()
        if item.get("sheet"):
            shutil.copy2(file,ref)
        else:
            (dst/"media"/file.name).replace(ref)
        plan["concept"].update(reference="references/"+file.name,referenceOnly=True,panel=args.number)
    if legacy and (src/"scene.js").is_file():
        shutil.copy2(src/"scene.js",dst/"scene.js")
    plan["selectedConcept"]=args.number
    plan["animationReference"]=animation_reference(plan["style"])
    save(dst/"plan.json",plan)
    print(dst)
    show_animation(plan["style"])
    print("ใช้เฉพาะแนวที่เลือกเป็นภาพอ้างอิง สร้างวัตถุและการเคลื่อนไหวด้วยโค้ดตามเดโม ค้นภาพจริงหรือเจนชิ้นส่วนเสริมเท่าที่จำเป็น ห้ามแปะภาพเต็มฉาก ตรวจด้วย render.py --draft")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    cmd=parser.add_subparsers(dest="action",required=True)
    start=cmd.add_parser("init")
    start.add_argument("--topic",required=True)
    start.add_argument("--styles",nargs=3,required=True)
    start.add_argument("--aspect",type=aspect,default="16:9")
    start.add_argument("--visual-facts",help="ข้อเท็จจริงที่ตรวจแล้วสำหรับทั้งสามภาพ รวมสิ่งที่ห้ามวาดผิด")
    start.add_argument("--headline",help="หัวเรื่องที่ต้องปรากฏในทั้งสามภาพ ตรงตามตัวสะกด")
    start.add_argument("--moods",nargs=3,help="อารมณ์ สี และแสงของแต่ละภาพตามลำดับ")
    start.add_argument("--lettering",nargs=3,help="ลักษณะตัวอักษรสามแบบ")
    start.add_argument("--layouts",nargs=3,help="จุดเด่นและการจัดองค์ประกอบสามแบบ")
    duration_args(start)
    story_source(start)
    show=cmd.add_parser("preview",help="รับภาพต้นฉบับจาก imagegen เท่านั้น")
    show.add_argument("folder",type=Path)
    source=show.add_mutually_exclusive_group(required=True)
    source.add_argument("--sheet",type=Path,help="ไฟล์เดียวที่มีแบบ 1 ถึง 3")
    source.add_argument("--images",nargs=3,type=Path,help="นำเข้าภาพจากงานเก่า")
    show.add_argument("--names",nargs=3)
    show.add_argument("--motions",nargs=3)
    choice=cmd.add_parser("select")
    choice.add_argument("folder",type=Path)
    choice.add_argument("number",type=int,choices=NUMBERS)
    args=parser.parse_args()
    {"init":init,"preview":preview,"select":select}[args.action](args)

if __name__=="__main__":
    try:main()
    except (KeyError,IndexError,ValueError,OSError) as e:sys.exit(str(e))
