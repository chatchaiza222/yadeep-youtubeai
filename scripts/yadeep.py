"""เครื่องมือเลือกสไตล์และเริ่มงานภาษาไทย"""
import argparse, json, os, shutil, sys, importlib.util, tempfile
from datetime import datetime
from pathlib import Path
import typography
from aspect import aspect
from draft import story_source, approved_story, story_id, review, duration_args, duration_seconds, story_scenes, duration_message
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
def read(path):
    return Path(path).read_text(encoding="utf-8-sig")
def load(path):
    return json.loads(read(path))
def save(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def catalog():
    return load(ROOT/"references/styles.json")
def fonts():
    return load(ASSETS/"fonts/manifest.json")["families"]
def get_style(name):
    styles=catalog()
    exact=[s for s in styles if s["id"].lower()==name.lower()]
    if not exact: raise ValueError("ไม่พบรหัสสไตล์ ใช้คำสั่ง styles เพื่อดูชื่อและรหัสที่ใช้ได้")
    return exact[0]
def animation_reference(style_id):
    style=get_style(style_id)
    folder=ASSETS/"engine/styles"/style["id"]
    paths=[folder/"STYLE.md",folder/"demo/index.html"]
    for item in paths:
        if not item.is_file():
            raise ValueError("ไม่พบต้นแบบแอนิเมชัน "+str(item))
    return dict(repository="https://github.com/doorlessai/explainer-video",
                revision="87e202fa6ffae90bac864def87792cfb425f0c62",
                style=style["id"],guide=paths[0].relative_to(ROOT).as_posix(),
                demo=paths[1].relative_to(ROOT).as_posix(),palette=style["palette"])

def show_animation(style_id):
    ref=animation_reference(style_id)
    print("ต้นแบบการเคลื่อนไหว",ref["repository"],ref["style"])
    print("อ่านและตรวจฉากอ้างอิงก่อนเขียน scene.js", ROOT/ref["guide"],ROOT/ref["demo"],sep="\n")
    print("ยึดการเคลื่อนกล้อง การขยับวัตถุ จังหวะข้อความ และรอยต่อจากต้นแบบ ปรับให้ตรงบทจริง")

def verify_plan(proj):
    data=load(proj/"plan.json")
    if data.get("ltxStory") or any("ltxTake" in r or r.get("kind")=="ltx" for r in data.get("scenes",[])):
        raise ValueError("บท LTX ใช้ Cinema 10.1 ของ Full ผ่าน scripts/ltx.py voice และตรวจปากทีละวลี ดู references/ltx-cinema.md")
    get_style(data["style"])
    data["aspect"]=aspect(data["aspect"])
    if not data["scenes"] or any(not isinstance(s.get("say"),str) or not s["say"].strip() for s in data["scenes"]):
        raise ValueError("เติมบทพากย์ say ให้ทุกฉากใน plan.json ก่อน")
    if data.get("approvedStory") and story_id(data["scenes"])!=data["approvedStory"]:
        raise ValueError("เนื้อเรื่องเปลี่ยน ให้ส่งบทใหม่และยืนยันผ่าน review --story plan.json ก่อนทำต่อ")
    data["animationReference"]=animation_reference(data["style"])
    return typography.apply_plan(data)
def video_home():
    location = os.getenv("YADEEP_VIDEO_HOME")
    settings = ROOT / "settings.local.json"
    if not location and settings.is_file():
        location = load(settings).get("workspace")
    if not location:
        return Path.home() / "Videos" / "Yadeep-YouTubeAI"
    path = Path(location).expanduser()
    if not path.is_absolute():
        raise ValueError("ระบุพาธเต็มของโฟลเดอร์งานใน YADEEP_VIDEO_HOME หรือ settings.local.json")
    return path.resolve()

def set_project_temp(project):
    """Keep the renderer and its subprocesses on the same drive as the project."""
    home = video_home()
    folder = home / "temp" if project.parent == home / "projects" else project / ".temp"
    folder.mkdir(parents=True, exist_ok=True)
    for key in ("TMP", "TEMP", "TMPDIR"):
        os.environ[key] = str(folder)
    tempfile.tempdir = str(folder)

def start(args):
    story=approved_story(args.story,args.user_story)
    args.seconds=duration_seconds(args,story)
    style=get_style(args.style)
    if story:
        if args.scenes is not None and args.scenes!=len(story) and not (story[-1].get("kind")=="outro" and args.scenes==len(story)-1):
            raise ValueError("จำนวนฉากไม่ตรงกับบทที่ส่งให้ --story")
        args.scenes=len(story)
    elif args.scenes is None:
        args.scenes=max(1,round(args.seconds/5)) if args.seconds else 1
    if args.project is None:
        name = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-" + style["id"]
        dst = video_home() / "projects" / name
    else:
        dst = args.project.resolve()
    pair=typography.resolve(style["id"], args.font_preset, args.font, args.font_weight,
                            args.subtitle_font, args.subtitle_weight)
    if args.scenes<1:raise ValueError("ตรวจจำนวนฉาก")
    dst.mkdir(parents=True,exist_ok=args.project is not None)
    if (dst/"plan.json").exists(): raise ValueError("มี plan.json อยู่แล้ว เลือกโฟลเดอร์ใหม่หรือแก้แผนเดิม")
    scenes=story or [dict(say="",caption="",visual="") for i in range(args.scenes)]
    save(dst/"plan.json",dict(topic=args.topic,style=style["id"],aspect=args.aspect,
                             storySource='user' if args.user_story else 'reviewed' if args.story else 'legacy',approvedStory=story_id(story) if story else None,seconds=args.seconds,animationReference=animation_reference(style["id"]),palette=style["palette"],voiceProfile="auto",voiceTone="auto",scenes=scenes,**pair))
    print(dst/"plan.json")
    if args.seconds:print(duration_message(args.seconds))
    print(typography.pair_label(pair))
    show_animation(style["id"])
    print("เติมบท ซับและภาพ เขียน scene.js แล้วใช้ render.py --draft ส่งคลิปเสียงเดโมให้ตรวจก่อนพากย์พรีเมียม")
def doctor():
    from voice import local_voices
    print("โฟลเดอร์งานใหม่",video_home() / "projects")
    print("สไตล์",len(catalog()),"ฟอนต์",len(fonts()),"ตระกูล")
    for tool in ("ffmpeg","ffprobe"):print(tool,shutil.which(tool) or "ยังไม่พบ")
    from sound_library import LOCAL, catalog as sound_list, library_path
    print("มิกซ์เพลงและเอฟเฟกต์","พร้อม" if importlib.util.find_spec("numpy") else "ติดตั้ง python -m pip install numpy")
    print("เสียงในเครื่อง",len(LOCAL),"ดัชนีคลัง",len(sound_list()),"รายการ")
    lib=library_path()
    print("ต้นทางคลังเสริม","พบ" if lib.is_file() or (lib/"assets/catalog.json").is_file() else "ระบุ --library เมื่อดึงเสียงครั้งแรก")
    print(ASSETS/"sound/index.html")
    print("Playwright","พร้อม" if importlib.util.find_spec("playwright") else "ยังไม่พบ")
    print("เสียงไทยในเครื่อง",", ".join(local_voices()) or "ยังไม่พบ")
    from voice import edge_client, EDGE_VOICE
    import vibi_key
    from voice_catalog import catalog as all_voices
    print("พรีเมียม Vibi (แนะนำ ต้องมี API Key และใช้เครดิต)",vibi_key.status())
    print("ElevenLabs · Eleven v4 Turbo ค่าเริ่มต้น เลือกเสียงและอารมณ์อัตโนมัติ · เลี่ยงเสียงซ้ำ 5 โปรเจกต์ล่าสุด")
    print("เดโมฟรี · tts-api.netlify.app · ไทย 1.3 เท่า · ต้องใช้อินเทอร์เน็ต ไม่ใช้คีย์")
    try:
        edge_client()
        print("งานเดิม Microsoft Edge TTS",EDGE_VOICE,"พร้อมเชื่อมต่อ")
    except ValueError as err:print(err)
    if (ASSETS/"voices/voices.js").is_file():
        voices=all_voices()
        print("คลังเสียง",len(voices),"รายการ",sum(1 for row in voices if row.get("file") and (ASSETS/"voices"/row["file"]).is_file()),"ตัวอย่าง")
        print(ASSETS/"voices/index.html")
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    cmd=parser.add_subparsers(dest="action")
    cmd.add_parser("doctor")
    show=cmd.add_parser("review",help="แสดงบทและภาพปิดก่อนขอผู้ใช้ยืนยัน")
    duration_args(show)
    source=show.add_mutually_exclusive_group()
    source.add_argument("--approve",action="store_true",help="บันทึกเมื่อผู้ใช้ยืนยันบทที่แสดงแล้วเท่านั้น")
    story_source(source)
    estimate=cmd.add_parser("estimate",help="คำนวณเวลาโดยไม่แสดงบทหรือสร้างเสียง")
    duration_args(estimate)
    f=cmd.add_parser("fonts",help="ดูหมวดฟอนต์และคำแนะนำ")
    f.add_argument("query",nargs="?",default="")
    f.add_argument("--style",help="รหัสสไตล์จากเว็บ")
    s=cmd.add_parser("styles")
    s.add_argument("query",nargs="?",default="")
    s=cmd.add_parser("start")
    s.add_argument("project",type=Path,nargs="?",help="ระบุโฟลเดอร์เอง หรือเว้นไว้เพื่อแยกโฟลเดอร์ใหม่ให้อัตโนมัติ")
    s.add_argument("--style",required=True)
    s.add_argument("--topic",required=True)
    s.add_argument("--aspect",type=aspect,default="16:9",help="16:9, 9:16 หรือกำหนดเอง เช่น 4:5")
    duration_args(s)
    story_source(s)
    s.add_argument("--scenes",type=int,help="จำนวนฉาก ถ้าเว้นไว้จะประมาณจากความยาวที่เลือก")
    s.add_argument("--font-preset",choices=list(typography.PRESETS))
    s.add_argument("--font",help="ฟอนต์หัวข้อ")
    s.add_argument("--font-weight",type=int)
    s.add_argument("--subtitle-font",help="ฟอนต์ซับไทย")
    s.add_argument("--subtitle-weight",type=int)
    args=parser.parse_args()
    if args.action=="review":
        if args.user_story:
            if not args.story or Path(args.story).name!="plan.json":
                raise ValueError("ใช้ review --user-story เฉพาะกับ plan.json ที่ผู้ใช้ส่งบทแก้ครบแล้ว")
            approved_story(args.story,True)
        else:
            review(args)
        if (args.approve or args.user_story) and Path(args.story).name=="plan.json":
            data=load(args.story)
            if isinstance(data,dict) and "style" in data:
                data["storySource"]="user" if args.user_story else "reviewed"
                data["approvedStory"]=story_id(data["scenes"])
                save(args.story,data)
    elif args.action=="estimate":
        scenes=story_scenes(args.story)
        if not scenes:raise ValueError("ใช้ --story กับไฟล์บทที่มีฉากครบเรื่อง")
        print(duration_message(duration_seconds(args,scenes)))
    elif args.action=="doctor": doctor()
    elif args.action=="fonts":
        typography.show(args.query,get_style(args.style)["id"] if args.style else None)
    elif args.action=="styles":
        for row in catalog():
            line=" | ".join(row[k] for k in ("id","title","category","channel","en"))
            if args.query.casefold() in line.casefold():print(line)
    elif args.action=="start":start(args)
    else: print("มีเรื่องหรือรายละเอียดที่อยากให้ทำไหมครับ? บอกแค่ชื่อเรื่องก็ได้ เดี๋ยวผมค้นข้อมูลและเรียบเรียงให้ครบตั้งแต่ต้นจนจบครับ")
if __name__=="__main__":
    try:main()
    except (KeyError,ValueError,OSError) as e:sys.exit(str(e))
