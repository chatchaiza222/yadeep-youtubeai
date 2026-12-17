"""Opt-in MiniMax voice cloning via Vibi. Do not send audio during a draft."""
import argparse,json,subprocess,sys,tempfile,time,uuid
from pathlib import Path
import vibi
import vibi_key

def ident(value):
    try:return str(uuid.UUID(str(value)))
    except (TypeError,ValueError):raise ValueError("ต้องใช้ UUID ของเสียงโคลน MiniMax") from None

def listing():
    doc=vibi.api("/minimax/voices")
    rows=doc.get("voices") if isinstance(doc,dict) else None
    if not isinstance(rows,list):raise ValueError("รูปแบบรายการเสียงโคลนไม่ถูกต้อง")
    return rows

def find(voice_id):
    for row in listing():
        if str(row.get("id","")).lower()==voice_id:return row
    raise ValueError("ไม่พบเสียงโคลนนี้ในบัญชี Vibi ปัจจุบัน กรุณาตรวจ UUID")

def receipt(project):
    return project/".voice-cache"/"minimax-clone.json"

def selected(project,requested=None,check=True):
    if requested:
        vid=ident(requested)
    else:
        path=receipt(project)
        if not path.is_file():raise ValueError("ยังไม่มีเสียงโคลนในงานนี้ ใช้ --clone-id หรือสร้างด้วย clone.py ก่อน")
        data=json.loads(path.read_text(encoding="utf8"))
        if not data.get("id"):raise ValueError("คำขอเดิมยังไม่ทราบผล ใช้ clone.py list ตรวจสอบก่อน ห้ามส่งซ้ำ")
        vid=ident(data["id"])
    if check:
        state=find(vid).get("status")
        if state!="done":
            raise ValueError("เสียงโคลนยังไม่พร้อม ตรวจ clone.py status ก่อนพากย์ ไม่ใช้เสียงอื่นแทน")
    return vid

def source_audio(src,folder):
    if not src.is_file() or not 0<src.stat().st_size<=80_000_000:
        raise ValueError("ไฟล์เสียงหรือวิดีโอต้องไม่เกิน 80 MB")
    if src.suffix.lower() not in {".mp3",".m4a",".aac",".wav",".flac",".ogg",".opus",".mp4",".mkv",".webm",".mov"}:
        raise ValueError("เลือกไฟล์เสียงหรือวิดีโอในเครื่อง")
    opts=["-v","error","-protocol_whitelist","file,pipe","-format_whitelist",
          "wav,mp3,ogg,flac,aac,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2"]
    out=folder/"sample.wav"
    subprocess.run(["ffmpeg","-nostdin",*opts,"-i",str(src.resolve()),"-map","0:a:0","-vn",
        "-map_metadata","-1","-t","301","-ar","44100","-ac","1","-c:a","pcm_s16le",str(out)],
        check=True,timeout=120,stderr=subprocess.PIPE)
    import wave
    with wave.open(str(out),"rb") as w:duration=w.getnframes()/w.getframerate()
    if not 10<=duration<=300:raise ValueError("เสียงตัวอย่างต้องยาว 10 วินาทีถึง 5 นาที")
    return out.read_bytes(),duration

def multipart(audio,fields):
    boundary="----Yadeep"+uuid.uuid4().hex
    body=bytearray()
    for field,value in fields.items():
        if not value or any(ord(c)<32 for c in value):raise ValueError("ตรวจข้อมูล "+field)
        body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}\r\n'.encode())
    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="sample.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode())
    body.extend(audio)
    body.extend(f"\r\n--{boundary}--\r\n".encode())
    return bytes(body),"multipart/form-data; boundary="+boundary

def create(args):
    project=args.project.resolve()
    if not project.is_dir():raise ValueError("ระบุโฟลเดอร์โปรเจกต์ที่มีอยู่")
    with tempfile.TemporaryDirectory(dir=project) as temp:
        audio,duration=source_audio(args.file,Path(temp))
    print(f"ตรวจไฟล์เสียงผ่าน {duration:.2f} วินาที")
    if args.command=="check":return
    if not args.consent:
        raise ValueError("ใช้เฉพาะเสียงตนเองหรือที่เจ้าของอนุญาตให้อัปโหลดและโคลน")
    if not args.name.strip() or not 1<=len(args.preview_text.strip())<=200:
        raise ValueError("ใส่ชื่อเสียงและบททดสอบไม่เกิน 200 ตัวอักษร")
    fields={"voice_name":args.name.strip(),"language_tag":args.language.strip(),
            "need_noise_reduction":"false" if args.no_denoise else "true",
            "preview_text":args.preview_text.strip()}
    if args.gender:fields["gender"]=args.gender
    path=receipt(project)
    if path.exists():
        raise ValueError("มีคำขอโคลนในโปรเจกต์นี้แล้ว ใช้ status หรือเลือกเสียงเดิมด้วย --clone-id ไม่ส่งไฟล์ซ้ำ")
    key=vibi_key.get()
    if not key:raise ValueError("ตั้งค่า Vibi ในเครื่องก่อนโคลน")
    if vibi.balance(key)<=0:raise ValueError("เครดิต Vibi หมด ยังไม่อัปโหลดไฟล์")
    body,content_type=multipart(audio,fields)
    path.parent.mkdir(exist_ok=True)
    with path.open("x",encoding="utf8") as f:json.dump({"status":"submitting"},f)
    try:
        reply=vibi.api("/minimax/voices/clone",key,body,multipart=content_type)
    except ValueError as e:
        if str(e).startswith(tuple("Vibi HTTP "+str(n)+" " for n in [400,401,402,403,413,422,429])):
            path.unlink(missing_ok=True)
        raise
    vid=ident(reply.get("id"))
    tmp=path.with_suffix(".pending")
    tmp.write_text(json.dumps(dict(id=vid,status=reply.get("status","processing"))),encoding="utf8")
    tmp.replace(path)
    print("เก็บรหัสงานโคลนแล้ว",vid)
    return vid

def status(args,vid):
    end=time.monotonic()+args.wait
    while True:
        row=find(vid)
        state=row.get("status")
        if state=="done":break
        if state=="failed":raise ValueError("โคลนไม่สำเร็จ เก็บรหัสงานไว้แล้ว")
        if state!="processing":raise ValueError("สถานะงานโคลนไม่ตรงเอกสาร")
        if time.monotonic()>=end:
            print("กำลังประมวลผล ใช้ status เพื่อตรวจต่อโดยไม่อัปโหลดซ้ำ")
            return
        time.sleep(min(4,max(0,end-time.monotonic())))
    print("เสียงโคลนพร้อมแล้ว",vid)
    if args.sample:
        link=row.get("sample_audio_url")
        if not link:raise ValueError("ยังไม่มีไฟล์ตัวอย่างในรายการเสียงโคลน")
        project=args.project.resolve()
        dest=project/"preview"/("clone-"+vid+".mp3")
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists():
            with tempfile.TemporaryDirectory(dir=project) as tmp:
                src=Path(tmp)/"download"
                vibi.fetch_audio(link,src,vibi_key.get())
                subprocess.run(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe","-i",str(src),
                                "-vn","-map_metadata","-1",str(src.with_suffix(".mp3"))],check=True,timeout=60)
                src.with_suffix(".mp3").replace(dest)
        print(dest)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("list")
    for cmd in ("check","create","status"):
        item=sub.add_parser(cmd)
        item.add_argument("project",type=Path)
        if cmd!="status":item.add_argument("--file",type=Path,required=True)
        if cmd!="check":
            item.add_argument("--sample",action="store_true")
            item.add_argument("--wait",type=int,default=90 if cmd=="create" else 0,metavar="SECONDS")
        if cmd=="status":item.add_argument("--clone-id")
        if cmd=="create":
            item.add_argument("--name",required=True)
            item.add_argument("--language",default="Thai")
            item.add_argument("--gender",choices=["Male","Female"])
            item.add_argument("--preview-text",default="สวัสดี นี่คือตัวอย่างเสียงสำหรับตรวจจังหวะการเล่าเรื่อง")
            item.add_argument("--no-denoise",action="store_true")
            item.add_argument("--consent",action="store_true",help="ยืนยันสิทธิ์อัปโหลดและโคลนเสียง")
    a=p.parse_args()
    if a.command=="list":
        for r in listing():
            print(ident(r["id"]),r.get("status"),json.dumps(r.get("voice_name",""),ensure_ascii=False))
        return
    if not a.project.is_dir():raise ValueError("ไม่พบโฟลเดอร์โปรเจกต์")
    if a.command=="check":return create(a)
    if not 0<=a.wait<=900:raise ValueError("--wait ใช้ 0 ถึง 900 วินาที")
    vid=create(a) if a.command=="create" else selected(a.project,a.clone_id,False)
    if a.command=="status" or a.wait or a.sample:status(a,vid)

if __name__=="__main__":
    try:main()
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as e:sys.exit(str(e))
