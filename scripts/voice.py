"""พากย์ทีละฉาก วัดความยาวจริงและสร้างเสียงพร้อมซับ SRT"""
import asyncio, time, argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile, urllib.error, urllib.request, wave
from pathlib import Path
from yadeep import save,verify_plan,set_project_temp
import demo_tts
import delivery
RATE=48000
WIN=["powershell.exe","-NoProfile","-NonInteractive","-File",str(Path(__file__).with_name("thai-voice.ps1"))]
MODEL="eleven_v3"
EDGE_VOICE="th-TH-PremwadeeNeural"

def edge_client():
    wheel=Path(__file__).resolve().parents[1]/"assets"/"wheels"/"edge_tts-7.4.2-py3-none-any.whl"
    if wheel.is_file() and str(wheel) not in sys.path:sys.path.insert(0,str(wheel))
    try:
        import edge_tts
        return edge_tts
    except ImportError:
        raise ValueError("ติดตั้งไลบรารีด้วย python -m pip install edge-tts==7.4.2 ก่อนใช้เสียงเปรมวดี") from None

class EdgeTemporarilyUnavailable(ValueError): pass

def edge(text,voice,d):
    edge_tts=edge_client()
    path=d/"premwadee.mp3"
    try:
        asyncio.run(asyncio.wait_for(edge_tts.Communicate(text,voice,max_retries=0).save(str(path)),timeout=110))
        if path.stat().st_size<128:raise ValueError
    except Exception as err:
        if type(err).__name__ in {"ConnectionClosedBeforeAudio","NoAudioReceived","IncompleteAudio","TimeoutError","ServerDisconnectedError"}:
            raise EdgeTemporarilyUnavailable("บริการเปรมวดีขัดข้องชั่วคราว") from None
        raise ValueError("สร้างเสียงเปรมวดีไม่สำเร็จ ("+type(err).__name__+") ลองคำสั่งเดิมภายหลัง จะข้ามฉากที่สำเร็จแล้ว ไม่ใช้เครดิต Vibi") from None
    return path

def local_voices():
    try:
        if sys.platform=="win32":
            return subprocess.check_output(WIN+["-List"],encoding="utf-8-sig",timeout=25).strip().splitlines()
        if sys.platform=="darwin":
            result=subprocess.check_output(["say","-v","?"],encoding="utf-8")
            return [line.split("th_TH")[0].strip() for line in result.splitlines() if "th_TH" in line]
        if shutil.which("espeak-ng"):
            result=subprocess.check_output(["espeak-ng","--voices=th"],encoding="utf-8")
            if re.search(r"\s+th\s",result):return ["th"]
    except (OSError,subprocess.SubprocessError):pass
    return []
def local(text,voice,d):
    txt=d/"speak.txt"
    txt.write_text(text,encoding="utf-8")
    raw=d/"audio.wav"
    if sys.platform=="win32":
        cmd=WIN+["-InputText",str(txt),"-OutputWav",str(raw),"-Voice",voice]
    elif sys.platform=="darwin":
        raw=d/"audio.aiff"
        cmd=["say","-v",voice,"-f",str(txt),"-o",str(raw)]
    else:
        cmd=["espeak-ng","-v","th","-f",str(txt),"-w",str(raw)]
    subprocess.run(cmd,check=True,timeout=120)
    return raw

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def eleven(text,voice,d,settings):
    key=os.environ.get("ELEVENLABS_API_KEY","").strip()
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{5,100}",voice):
        raise ValueError("ยังไม่มี ELEVENLABS_API_KEY หรือ ELEVENLABS_VOICE_ID ที่ถูกต้อง ใช้ --mode free ได้")
    if len(text)>5000:raise ValueError("แบ่งบทให้สั้นลงก่อนส่ง ElevenLabs")
    url="https://api.elevenlabs.io/v1/text-to-speech/"+voice+"?output_format=mp3_44100_128"
    payload=json.dumps(dict(text=text,model_id=MODEL,language_code="th",voice_settings=settings),ensure_ascii=False).encode()
    req=urllib.request.Request(url,data=payload,headers={"xi-api-key":key,"Content-Type":"application/json","Accept":"audio/mpeg"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=90) as res:
            audio=res.read()
            if not audio or not res.headers.get_content_type().startswith("audio/"):raise ValueError("ไม่ได้รับไฟล์เสียงจาก ElevenLabs")
    except urllib.error.HTTPError as e:
        raise ValueError(f"ElevenLabs ตอบ HTTP {e.code} ตรวจสิทธิ์ คีย์ รหัสเสียง และเครดิต ไม่มีการส่งซ้ำอัตโนมัติ") from None
    except (OSError,urllib.error.URLError):
        raise ValueError("เชื่อมต่อ ElevenLabs ไม่สำเร็จ ตรวจประวัติการใช้เครดิตก่อนลองใหม่") from None
    raw=d/"audio.mp3"
    raw.write_bytes(audio)
    return raw

def stamp(sec):
    m,ms=divmod(round(sec*1000),1000)
    m,s=divmod(m,60)
    h,m=divmod(m,60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def normalize(raw):
    return subprocess.check_output(["ffmpeg","-v","error","-i",str(raw),"-vn","-ac","1","-ar",str(RATE),
        "-af","highpass=f=65,loudnorm=I=-16:TP=-1.5:LRA=9","-f","s16le","-"],timeout=180)

def pcm_path(cache,mode,engine,name,text):
    token=json.dumps([mode,engine,name,text,RATE])
    return cache/(hashlib.sha256(token.encode()).hexdigest()+".pcm")

def cache_audio(raw,path,temp):
    pcm=normalize(raw)
    if len(pcm)<RATE//10 or not any(pcm):raise ValueError("ไม่ได้เสียงที่ใช้งานได้")
    (temp/"part").write_bytes(pcm)
    (temp/"part").replace(path)

def prepare_edge(scenes,cache,temp,rounds,workers=3):
    """Schedule distinct missing utterances with bounded concurrency. WAV assembly stays in script order."""
    from concurrent.futures import ThreadPoolExecutor
    unique={}
    for i,scene in enumerate(scenes,1):
        text=scene["say"].strip()
        path=pcm_path(cache,"free","edge-tts",EDGE_VOICE,text)
        if not path.is_file():unique.setdefault(path,(i,text))
    if not unique:return
    edge_client()  # load the packaged module once, before any workers start
    def synthesize(item):
        path,(i,text)=item
        if path.is_file():return None
        try:
            with tempfile.TemporaryDirectory(dir=temp) as folder:
                work=Path(folder)
                # Alternate terminal punctuation on a failed Thai utterance only.
                # Keep the user's actual script, captions and cache identity unchanged.
                spoken=text
                if turn%2 and re.search(r"[ก-๙]$",text):
                    spoken+="."
                cache_audio(edge(spoken,EDGE_VOICE,work),path,work)
            print("เปรมวดีพร้อมใช้ช่วง",i,flush=True)
            return None
        except EdgeTemporarilyUnavailable:
            return item
    pending=list(unique.items())
    for turn in range(rounds):
        start=time.monotonic()
        count=min(workers,len(pending))
        with ThreadPoolExecutor(max_workers=count) as pool:
            pending=[item for item in pool.map(synthesize,pending) if item is not None]
        print(f"รอบ {turn+1} · ทำพร้อมกันสูงสุด {count} ช่วง · {time.monotonic()-start:.1f} วินาที",flush=True)
        if not pending:return
        numbers=", ".join(str(info[0]) for _,info in pending)
        if turn+1==rounds:
            raise ValueError("รอเปรมวดีช่วง "+numbers+" · เก็บช่วงที่สำเร็จแล้ว ใช้คำสั่งเดิมพร้อม --wait-free เพื่อลองต่อ")
        wait=(3,7,15,30,45)[min(turn,4)]
        print("รอเสียงเปรมวดี",wait,"วินาที เฉพาะช่วง",numbers,flush=True)
        time.sleep(wait)

def produce(args,draft_output=None):
    d=args.project.resolve()
    data=verify_plan(d)
    import vibi_key
    # Look up this OS user's credentials afresh. Never persist keys in projects.
    key=vibi_key.get()
    cues=delivery.score(data)
    for i,cue in enumerate(cues,1):
        print(f"ช่วง {i} · {cue['label']} · จังหวะ {cue['speed']:.2f}× · พัก {cue['pause']:.2f} วินาที")
    clone_mode=args.mode=="clone" or args.clone_id is not None
    if clone_mode:
        if args.voice or args.provider not in ("auto","minimax") or args.mode not in ("clone","premium","vibi",None):
            raise ValueError("โหมดโคลนใช้ MiniMax เท่านั้น ระบุ --clone-id แทน --voice")
        from clone import selected
        args.provider="minimax"
        args.mode="premium"
        args.voice=selected(d,args.clone_id,check=False)
    if args.show_plan:
        from premium_plan import choose
        if args.mode not in (None,"vibi","premium"):raise ValueError("--show-plan ใช้กับแผนพรีเมียม Vibi")
        choose(data,args.provider,args.voice,d).describe()
        print("วางแผน",1 if args.preview else len(data["scenes"]),"ช่วง · ยังไม่ส่งบท ไม่ใช้เครดิต")
        return
    set_project_temp(d)
    if not shutil.which("ffmpeg"):raise ValueError("ต้องมี FFmpeg เพื่อประกอบเสียง")
    if args.final and (args.preview or args.mode=="demo"):
        raise ValueError("แยกการลองฟังฉากแรกออกจากการพากย์ฉบับจริง")
    if not args.mode:
        if not args.final:
            raise ValueError("คลิปตัวอย่างใช้ render.py --draft เมื่อยืนยันคลิปแล้วใช้ voice.py PROJECT --final")
        args.mode="premium"
    if args.mode=="vibi":args.mode="premium"
    if args.premium_only and args.mode!="premium":raise ValueError("--premium-only ใช้กับ --mode premium เท่านั้น")
    if args.mode=="demo":
        args.mode="free"
        args.preview=True
    if args.mode=="premium":
        if not key:
            raise ValueError("ยังไม่มี API Key ของ Vibi เก็บเดโมไว้ ตั้งค่าครั้งแรกด้วย scripts/vibi_key.py set --gui หรือเลือก --mode free")
        import vibi
        if clone_mode:
            selected(d,args.voice,check=True)
        if vibi.balance(key)<=0:
            raise ValueError("เครดิต Vibi หมดแล้ว หยุดพากย์ เก็บเดโมและงานที่ทำไว้ เติมเครดิตแล้วใช้คำสั่งเดิมได้เลย")
    scenes=data["scenes"][:1] if args.preview else data["scenes"]
    if args.mode=="premium":
        import vibi
        from premium_plan import choose
        selection=choose(data,args.provider,args.voice,d,pin=True)
        selection.describe()
        name=selection.voices[selection.speakers[0]]
        engine="vibi/"+selection.provider+"/"+selection.model
    elif args.mode=="elevenlabs":
        name=args.voice or os.getenv("ELEVENLABS_VOICE_ID","").strip()
        if not name or not os.getenv("ELEVENLABS_API_KEY","").strip():
            raise ValueError("ยังไม่ได้ตั้งค่า API ตรงของ ElevenLabs ถ้าใช้ Vibi ให้เลือก --mode premium")
        engine=MODEL
    elif args.mode=="free":
        if args.voice and args.voice!=demo_tts.VOICE:
            raise ValueError("เสียงเดโมไทยใช้ --mode free โดยไม่ระบุ --voice หากต้องการเปรมวดี ให้ใช้ --mode edge")
        if args.wait_free:raise ValueError("--wait-free ใช้กับ --mode edge เท่านั้น")
        engine=demo_tts.ENGINE
        name=demo_tts.VOICE
        print(demo_tts.NOTICE,flush=True)
        print("เดโมไทย 1.3 เท่า · ส่งเฉพาะบทที่ยังไม่มีในแคชไปยัง",demo_tts.URL,flush=True)
    elif args.mode=="edge":
        engine="edge-tts"
        name=EDGE_VOICE
        if args.voice and args.voice!=EDGE_VOICE:raise ValueError("โหมด Edge ใช้ "+EDGE_VOICE)
    else:
        engine="local"
        voices=local_voices()
        if not voices:raise ValueError("ไม่พบเสียงไทยในเครื่อง")
        name=args.voice or voices[0]
        if name not in voices:raise ValueError("เลือกชื่อเสียงจาก "+", ".join(voices))
    print("เสียง",engine,name,"·",len(scenes),"ช่วง",flush=True)
    for pos,s in enumerate(scenes):
        if not 0<=float(s.get("pause",.25))<=30:raise ValueError("pause ต้องอยู่ระหว่าง 0 ถึง 30 วินาที")
        service=selection.provider if args.mode=="premium" else args.mode
        if args.mode in ("premium","elevenlabs") and len(delivery.spoken(service,s["say"].strip(),cues[pos]))>5000:
            raise ValueError("แต่ละฉากต้องไม่เกิน 5,000 ตัวอักษร")
    out=draft_output if draft_output is not None else d/("preview" if args.preview else "audio")
    cache=d/".voice-cache"
    out.mkdir(exist_ok=True)
    cache.mkdir(exist_ok=True)
    timeline=[];srt=[];total=0
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        temp=Path(tmp)
        if args.mode=="edge":
            prepare_edge(scenes,cache,temp,15 if args.wait_free else 3,args.edge_workers)
        with wave.open(str(temp/"voice.wav"),"wb") as wav:
            wav.setparams((1,2,RATE,0,"NONE","not compressed"))
            for idx,s in enumerate(scenes):
                text=s["say"].strip()
                caption=(s.get("caption") or text).strip()
                if args.mode=="premium":
                    speaker=selection.speakers[idx]
                    name=selection.voices[speaker]
                cue=cues[idx]
                provider=selection.provider if args.mode=="premium" else args.mode
                settings=delivery.settings(provider,cue) if args.mode in ("premium","elevenlabs") else {}
                spoken=delivery.spoken(provider,text,cue)
                # Cache by the actual audio request. Pauses and local tempo only affect assembly.
                cache_engine=engine+"|"+json.dumps(settings,sort_keys=True) if settings else engine
                path=pcm_path(cache,"free" if args.mode=="edge" else args.mode,cache_engine,name,spoken)
                if settings and not path.exists():
                    old=pcm_path(cache,args.mode,engine,name,text)
                    if old.with_suffix(".job").exists() and not old.exists():
                        raise ValueError("มีงานเสียงรุ่นก่อนค้างอยู่ ตรวจสถานะก่อนพากย์ใหม่เพื่อเลี่ยงค่าใช้จ่ายซ้ำ")
                if not path.is_file():
                    if args.mode=="premium":
                        raw=vibi.synthesize(spoken,name,selection.provider,temp,path.with_suffix(".job"),voice_settings=settings)
                    elif args.mode=="elevenlabs":
                        raw=eleven(spoken,name,temp,settings)
                    else:
                        raw={"free":demo_tts.synthesize,"edge":edge,"local":local}[args.mode](text,name,temp)
                    cache_audio(raw,path,temp)
                pcm=path.read_bytes()
                if not settings:pcm=delivery.shape(pcm,cue,RATE)
                start=total/RATE
                pause=cue["pause"]
                if not 0<=pause<=30:raise ValueError("pause ต้องอยู่ระหว่าง 0 ถึง 30 วินาที")
                wav.writeframes(pcm)
                total+=len(pcm)//2
                speech_end=total/RATE
                silence=round(RATE*pause)
                wav.writeframes(bytes(silence*2))
                total+=silence
                timeline.append(dict(start=start,end=total/RATE,speechEnd=speech_end,caption=caption,emotion=cue["emotion"],pause=pause,
                                     voiceSettings=settings,tempoFactor=cue["speed"]))
                if args.mode=="premium":timeline[-1].update(speaker=speaker,voice=name)
                srt.append(f"{idx+1}\n{stamp(start)} --> {stamp(total/RATE)}\n{caption}\n\n")
                print(f"ฉาก {idx+1} · {total/RATE-start:.2f} วินาที",flush=True)
        (temp/"voice.wav").replace(out/"voice.wav")
    signature=hashlib.sha256(json.dumps([[s.get(k) for k in ("say","caption","pause")] for s in scenes]).encode()).hexdigest()
    timing=dict(mode=args.mode,engine=engine,voice=name,signature=signature,seconds=total/RATE,scenes=timeline)
    timing["deliverySignature"]=delivery.signature(data)
    if clone_mode:timing["cloned"]=True
    if args.mode=="premium":
        timing.update(provider=selection.provider,model=selection.model,speakerVoices=selection.voices,
                      voice=timeline[0]["voice"] if len(set(selection.voices.values()))==1 else "multiple")
    if args.mode=="free":
        timing.update(isDemo=True,notice=demo_tts.NOTICE,speed=demo_tts.SPEED,lang=demo_tts.LANG)
    save(out/"timing.json",timing)
    (out/"captions.srt").write_text("".join(srt),encoding="utf-8-sig")
    if args.mode=="premium" and not args.preview and not clone_mode:
        from voice_history import remember
        remember(d,selection)
    print(f"{out/'voice.wav'} · {total/RATE:.2f} วินาที")
def narrate_draft(project,output):
    """Generate all demo beats separately from existing final audio."""
    produce(make_parser().parse_args([str(project),"--mode","free"]),draft_output=output)

def make_parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    p.add_argument("--mode",choices=["premium","vibi","clone","demo","free","edge","local","elevenlabs"],
        help="premium ใช้คีย์ Vibi ที่บันทึกไว้ · demo เฉพาะฉากแรก · free เดโมทั้งบท · edge เปรมวดีสำหรับงานเดิม")
    p.add_argument("--premium-only",action="store_true",help="หยุดถ้าไม่มีคีย์ Vibi ห้ามส่งบทไปทำเดโม")
    p.add_argument("--edge-workers",type=int,choices=(1,2,3,4),default=3,help="จำนวนช่วงเสียงเปรมวดีที่พากย์พร้อมกัน ปกติ 3")
    p.add_argument("--wait-free",action="store_true",help="รอเสียงเปรมวดีโดยลองเฉพาะช่วงที่ยังขาด สูงสุด 15 รอบ")
    p.add_argument("--preview",action="store_true",help="พากย์เฉพาะฉากแรก")
    p.add_argument("--clone-id",help="UUID เสียง MiniMax ที่ได้รับอนุญาต โหมด clone ใช้เสียงที่สร้างในโปรเจกต์ได้โดยไม่ต้องระบุ")
    p.add_argument("--voice",help="รหัสเสียงพรีเมียม หรือชื่อเสียงในเครื่องเมื่อใช้ local")
    p.add_argument("--provider",choices=["auto","minimax","elevenlabs","capcut"],default="auto",
        help="เริ่มด้วย ElevenLabs เลือกเสียงให้เข้ากับบท ใช้ MiniMax สำหรับเสียงโคลน")
    p.add_argument("--show-plan",action="store_true",help="แสดงรุ่นและเสียงที่ระบบเลือกในเครื่อง ไม่ใช้คีย์หรือเครดิต")
    p.add_argument("--confirm-credits",action="store_true",help=argparse.SUPPRESS)  # legacy, ignored
    p.add_argument("--final",action="store_true",help="พากย์ฉบับจริงหลังยืนยันเดโม ใช้ Vibi อัตโนมัติเมื่อมีคีย์และเครดิต")
    return p

if __name__=="__main__":
    try:produce(make_parser().parse_args())
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:sys.exit(str(e))
