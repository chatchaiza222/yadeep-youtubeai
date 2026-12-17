"""Render a reviewed Thai scene.js through a local ExplainerStage, with no network server."""
import argparse,base64,hashlib,json,mimetypes,subprocess,sys,math,zipfile
from pathlib import Path
from datetime import datetime
from draft import preview_timing
from aspect import aspect as parse_aspect, frame_size, geometry
from yadeep import save
from contextlib import contextmanager
from urllib.parse import urlsplit,unquote
from yadeep import ASSETS,verify_plan,load,set_project_temp
from playwright.sync_api import sync_playwright,Error as BrowserError
ENGINE=ASSETS/"engine"
def resolve(url,work):
    u=urlsplit(url)
    if u.scheme!="https" or u.netloc!="studio.invalid":return None
    path=unquote(u.path)
    if path=="/":return ASSETS/"studio.html"
    if path=="/scene.js":return work/"scene.js"
    for prefix,base in [("/core/runtime/",ENGINE/"core/runtime"),("/node_modules/three/",ENGINE/"vendor/three"),
                        ("/fonts/",ASSETS/"fonts"),("/media/",work/"media")]:
        if path.startswith(prefix):
            f=(base/path[len(prefix):]).resolve()
            if f.is_relative_to(base.resolve()) and f.is_file():return f
    return None

def browser(p):
    for name in ("chrome","msedge",None):
        try:return p.chromium.launch(channel=name)
        except BrowserError:pass
    raise ValueError("ไม่พบเบราว์เซอร์ ใช้ python -m playwright install chromium")
@contextmanager
def studio(b,work,plan,timing,aspect):
    """Use exactly the same local fonts, assets and stage for previews and video."""
    width,height=frame_size(aspect)
    def serve(route):
        file=resolve(route.request.url,work)
        if file:
            mime={".js":"text/javascript",".ttf":"font/ttf",".css":"text/css",".html":"text/html"}.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            route.fulfill(body=file.read_bytes(),content_type=mime)
        else:route.abort()
    page=b.new_page(viewport=dict(width=width,height=height),service_workers="block")
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.route("**/*",serve)
    page.add_init_script("window.job="+json.dumps(dict(plan=plan,timing=timing,aspect=aspect,geometry=geometry(aspect)))+";")
    page.goto("https://studio.invalid/?capture=1&aspect="+aspect)
    if errors:raise ValueError(errors[0])
    try:page.wait_for_function("typeof window.drawFrame==='function'",timeout=14000)
    except BrowserError as ex:raise ValueError(errors[0] if errors else str(ex))
    def frame(sec):
        if errors:raise ValueError(errors[0])
        return base64.b64decode(page.evaluate("t=>window.drawFrame(t)",sec))
    try:
        yield frame
    finally:
        page.close()

def render(args):
    work=args.project.resolve()
    plan=verify_plan(work)
    if not (work/"scene.js").is_file():raise ValueError("ต้องสร้าง scene.js ของเรื่องนี้ก่อน ดูคู่มือและเดโมจาก animationReference ใน plan.json")
    # A selected direction is a reference, never a ready-made video layer.
    reference=plan.get("concept",{})
    if reference.get("referenceOnly") and reference.get("sha256"):
        for media in (work/"media").rglob("*"):
            if media.is_file() and media.suffix.lower() in (".png",".jpg",".jpeg",".webp"):
                if hashlib.sha256(media.read_bytes()).hexdigest()==reference["sha256"]:
                    raise ValueError("พบภาพคอนเซปต์ใน media ให้ใช้เฉพาะชิ้นส่วนแยกและสร้างการเคลื่อนไหวตามเดโม")
    voice=work/"audio/voice.wav"
    clock=work/"audio/timing.json"
    draft=args.silent_draft or args.draft or (not args.voice_only and not voice.exists() and not clock.exists())
    fps=args.fps or (12 if draft else 30)
    if draft:
        output=work/"drafts"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        output.mkdir(parents=True,exist_ok=False)
        if args.silent_draft or args.check:
            timing=preview_timing(plan,fps)
        else:
            if args.offline:
                raise ValueError("เดโมใช้บริการออนไลน์ ใช้ --silent-draft หากต้องการฉบับเงียบแบบออฟไลน์")
            from voice import narrate_draft
            narrate_draft(work,output)
            timing=load(output/"timing.json")
            if not timing.get("isDemo") or len(timing["scenes"])!=len(plan["scenes"]):
                raise ValueError("เสียงเดโมไม่ครบทุกฉาก")
            timing.update(draft=True,frameCount=math.ceil(timing["seconds"]*fps),fps=fps)
        save(output/"timing.json",timing)
    else:
        output=work
        if not voice.is_file() or not clock.is_file():
            raise ValueError("ไฟล์พากย์และเวลาไม่ครบ ใช้ --draft เพื่อสร้างคลิปเดโม")
        timing=load(clock)
        from demo_tts import announce
        announce(timing)
        import delivery
        if timing.get("deliverySignature") and timing["deliverySignature"]!=delivery.signature(plan):
            raise ValueError("อารมณ์ ผู้พูด หรือบทเปลี่ยนไป กรุณาจัดเสียงให้ตรงแผนก่อนเรนเดอร์")
        body=[[s.get(k) for k in ("say","caption","pause")] for s in plan["scenes"]]
        if hashlib.sha256(json.dumps(body).encode()).hexdigest()!=timing["signature"]:
            raise ValueError("บทหรือซับเปลี่ยนไป ใช้ --draft ตรวจภาพก่อนจัดเวลาเสียงใหม่")
    aspects=["16:9","9:16"] if args.aspect=="both" else [args.aspect or plan["aspect"]]
    set_project_temp(work)
    track=output/"voice.wav" if draft else voice
    if not draft and not args.check and not args.voice_only and (work/"sound.json").is_file():
        from sound import mix
        if load(work/"sound.json")["mode"]!="off":
            track=mix(work,library=args.library,fetch=not args.offline)
    with sync_playwright() as p:
        b=browser(p)
        for aspect in aspects:
            label=aspect.replace(":","x")
            with studio(b,work,plan,timing,aspect) as frame:
                checks=output/"checks"/label
                checks.mkdir(exist_ok=True,parents=True)
                for i,s in enumerate(timing["scenes"]):
                    span=s["end"]-s["start"]
                    first=frame(s["start"]+span*.12)
                    mid=frame(s["start"]+span*.57)
                    last=frame(s["start"]+span*.89)
                    if first==mid==last:print("ตรวจภาพนิ่งในฉาก",i+1)
                    (checks/f"scene-{i+1:02}.jpg").write_bytes(mid)
                print("ภาพตรวจ",checks,flush=True)
                if not args.check:
                    video=output/f"{'draft' if draft else 'clip'}-{label}.mp4"
                    tmp=video.with_suffix(".partial.mp4")
                    command=["ffmpeg","-nostdin","-v","error","-y","-f","image2pipe","-framerate",str(fps),
                             "-vcodec","mjpeg","-i","pipe:0"]
                    if draft:
                        if args.silent_draft:
                            command+=["-an"]
                        else:
                            command+=["-i",str(track),"-c:a","aac","-b:a","160k"]
                        command+=["-c:v","libx264","-crf","21","-preset","veryfast","-pix_fmt","yuv420p"]
                    else:
                        command+=["-i",str(track),"-c:v","libx264","-crf","18","-preset","veryfast",
                                  "-pix_fmt","yuv420p","-c:a","aac","-b:a","224k","-shortest"]
                    command+=["-movflags","+faststart",str(tmp)]
                    proc=subprocess.Popen(command,stdin=subprocess.PIPE)
                    try:
                        count=timing["frameCount"] if draft else math.ceil(timing["seconds"]*fps)
                        for index in range(count):
                            proc.stdin.write(frame(index/fps))
                        proc.stdin.close()
                        if proc.wait():raise ValueError("FFmpeg ไม่สำเร็จ")
                        tmp.replace(video)
                    finally:
                        if proc.poll() is None:proc.kill();proc.wait()
                        if tmp.exists():tmp.unlink()
                    print("ฉบับเงียบ" if args.silent_draft else "คลิปเสียงเดโม" if draft else "วิดีโอ",video,flush=True)
        if draft and not args.check:
            from demo_tts import announce
            announce(timing)
            print("ส่ง MP4 ให้ผู้ใช้ตรวจ รอผ่านก่อนทำเสียงจริง เพลง และเอฟเฟกต์")
        b.close()
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    p.add_argument("--aspect",type=lambda v:v if v=="both" else parse_aspect(v))
    p.add_argument("--fps",type=int,choices=[12,15,24,25,30,60],help="ฉบับตัวอย่างใช้ 12 เฟรมต่อวินาที ไฟล์จริงใช้ 30")
    p.add_argument("--check",action="store_true")
    p.add_argument("--library",type=Path,help="ตำแหน่งคลัง Lemo หรือ ZIP ของเจ้าของคลัง")
    p.add_argument("--offline",action="store_true",help="มิกซ์เฉพาะไฟล์เสียงในโปรเจกต์และเสียงที่ติดสกิล")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--draft",action="store_true",help="ทำ MP4 พร้อมเสียงเดโมไทยเต็มเรื่อง ข้ามเพลงและเอฟเฟกต์")
    mode.add_argument("--silent-draft",action="store_true",help="ทำฉบับเงียบเฉพาะเมื่อผู้ใช้ขอ")
    mode.add_argument("--voice-only",action="store_true",help="ใช้เสียงพากย์ต้นฉบับโดยข้าม sound.json")
    try:render(p.parse_args())
    except (KeyError,ValueError,OSError,RuntimeError,zipfile.BadZipFile,BrowserError,subprocess.CalledProcessError) as e:sys.exit(str(e))
