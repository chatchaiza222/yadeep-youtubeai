"""มิกซ์เสียงประกอบตามฉากด้วย NumPy และ FFmpeg โดยเก็บเสียงพูดต้นฉบับไว้"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import wave
import zipfile

from sound_library import EXT, LOCAL, digest, resolve_all, search

RATE = 48000
ROLES = {"music":"music","ambience":"ambience","foley":"effects","sfx":"effects","transition":"effects"}
MODES = {"both":set(ROLES),"effects":set(ROLES)-{"music"},"music":{"music"},"off":set()}

def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"))

def write(file,data):
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def check_num(value,low,high):
    value=float(value)
    if not low<=value<=high:
        raise ValueError(f"ค่า {value} อยู่นอกช่วง {low} ถึง {high}")
    return value

def local(root,name):
    p=(root/name).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise ValueError("กรุณาใช้ไฟล์ในโฟลเดอร์งาน "+name)
    return p

def make_plan(root,mode,mood):
    path=root/"sound.json"
    if path.exists():
        raise ValueError("มี sound.json อยู่แล้ว ให้แก้ไฟล์เดิมเพื่อรักษาคิวเสียงที่วางไว้")
    scenes=read(root/"audio/timing.json")["scenes"]
    cues=[]
    if mode in ("both","music"):
        cues.append(dict(scene=1,role="music",id=mood,event="เพลงประกอบตลอดเรื่อง",db=-14,loop=True,fadeIn=.25,fadeOut=.75))
    if mode in ("both","effects"):
        cues.append(dict(scene=1,role="sfx",id="pop",event="ชื่อเรื่องปรากฏ",fraction=.10,db=-9))
        if len(scenes)>1:
            cues.append(dict(scene=len(scenes),role="sfx",id="spark",event="เปิดประเด็นสรุป",fraction=.12,db=-12))
    write(path,dict(mode=mode,duckVoiceDb=5,duckEffectsDb=3,cues=cues))
    print(path)

def decode(path,seconds,skip=0,speed=1,music=False):
    filters=["aresample=48000"]
    if speed!=1:
        filters.extend(["asetrate="+str(round(RATE*speed)),"aresample=48000"])
    if music:
        filters.append("equalizer=f=2300:width_type=o:width=1.7:g=-3")
    cmd=["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe","-ss",str(skip),
         "-i",str(path),"-vn","-af",",".join(filters),"-ar",str(RATE),"-ac","2","-t",str(seconds),"-f","f32le","-"]
    y=np.frombuffer(subprocess.check_output(cmd),dtype="<f").reshape(-1,2)
    if not len(y) or not np.isfinite(y).all():
        raise ValueError("อ่านช่วงเสียงไม่ได้ "+path.name)
    return y

def rms(y):
    return float(np.sqrt(np.mean(np.square(y),dtype=np.float64))) if y.size else 0.

def db(v):
    return 20*math.log10(max(v,1e-7))

def gain(d):
    return 10**(d/20)

def levels(y):
    step=RATE//100
    data=np.pad(y,((0,-len(y)%step),(0,0)))
    return np.sqrt(np.mean(data.reshape(-1,step*2)**2,axis=1))

def envelope(y,threshold,attack,release):
    a=np.clip((20*np.log10(np.maximum(levels(y),1e-8))-threshold+8)/8,0,1)
    value=0.
    for i in range(len(a)):
        value=max(a[i],value*release)
        a[i]=value
    for i in range(len(a)-2,-1,-1):
        a[i]=max(a[i],a[i+1]*attack)
    return a

def loop_fill(y,count,seam):
    if len(y)>=count:return y[:count].copy()
    if len(y)<RATE//20:raise ValueError("คลิปวนสั้นเกินไป")
    overlap=min(round(seam*RATE),len(y)//4)
    if not overlap:
        return np.tile(y,(math.ceil(count/len(y)),1))[:count]
    out=np.empty((count,2),dtype="f")
    out[:len(y)]=y
    ramp=np.linspace(0,1,overlap)[:,None]
    pos=len(y)
    while pos<count:
        out[pos-overlap:pos]*=1-ramp
        out[pos-overlap:pos]+=y[:overlap]*ramp
        n=min(len(y)-overlap,count-pos)
        out[pos:pos+n]=y[overlap:overlap+n]
        pos+=n
    return out

def place(cue,scenes,src,n,ref,buses):
    scene=cue.get("scene",1)
    if type(scene)!=int or not 1<=scene<=len(scenes):
        raise ValueError("ไม่พบฉาก "+str(scene))
    s=scenes[scene-1]
    role=cue["role"]
    at=s["start"]+(s["end"]-s["start"])*check_num(cue.get("fraction",0),0,1)+float(cue.get("offset",0))
    start=round(at*RATE)
    if not 0<=start<n:
        raise ValueError("คิวอยู่นอกเวลาคลิป "+str(cue))
    count=n-start
    if "duration" in cue:
        count=min(count,round(check_num(cue["duration"],.005,86400)*RATE))
    skip=check_num(cue.get("trim",0),0,86400)
    speed=check_num(cue.get("speed",1),.5,2)
    path,meta=src
    bed=role in ("music","ambience")
    y=decode(path,count/RATE,skip,speed,role=="music")
    if cue.get("loop",False):
        y=loop_fill(y,count,check_num(cue.get("seam",0 if meta.get("id") in LOCAL and role=="music" else .06),0,2))
    else:
        y=y[:count].copy()
    pan=check_num(cue.get("pan",0),-1,1)
    y*=np.sqrt([1-pan,1+pan])
    level=check_num(cue.get("db",-14 if role=="music" else -24 if bed else -10),-70,6)
    # Long beds use average power. For a one-shot use its strongest 30 ms, not silence in its tail.
    measure=rms(y) if bed else math.sqrt(float(max(np.convolve(levels(y)**2,[1/3]*3))))
    if measure<1.e-7:raise ValueError("ไม่ได้ยินเสียงในช่วงที่เลือก "+path.name)
    y*=min(ref*gain(level)/measure, .6/np.abs(y).max())
    for name,default,part in [("fadeIn",.12 if bed else .001,y),("fadeOut",.4 if bed else .012,y[::-1])]:
        m=min(len(y)//2,round(check_num(cue.get(name,default),0,3600)*RATE))
        if m:part[:m]*=np.linspace(0,1,m,dtype="f")[:,None]
    end=start+len(y)
    buses[ROLES[role]][start:end]+=y
    return dict(cue,start=round(start/RATE,5),end=round(end/RATE,5),db=level,pan=pan,
                source=meta,peakDb=round(db(np.max(abs(y))),2),sha256=digest(path))

def wav(file,y):
    with wave.open(str(file),"wb") as f:
        f.setparams((2,2,RATE,0,"NONE","not compressed"))
        f.writeframes(np.rint(np.clip(y,-1,1)*32767).astype("<i2").tobytes())

def meter(path):
    p=subprocess.run(["ffmpeg","-nostdin","-nostats","-hide_banner","-i",str(path),"-vn",
                      "-af","ebur128=peak=true:framelog=verbose","-f","null","-"],
                     check=True,stderr=subprocess.PIPE)
    info=p.stderr.decode("utf8",errors="replace")
    loud=re.findall(r"\bI:\s*([-\d.]+) LUFS",info)
    peak=re.findall(r"\bPeak:\s*([-\d.]+) dBFS",info)
    if not loud or not peak:
        raise ValueError("วัดระดับเสียงไม่ได้ ตรวจเสียงพูดและ FFmpeg")
    return dict(lufs=float(loud[-1]),truePeakDb=float(peak[-1]))

def silent_timing(root,name):
    video=local(root,name)
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","file,pipe",
        "-show_entries","stream=codec_type,duration","-of","json",str(video)]))
    streams=probe["streams"]
    if any(x["codec_type"]=="audio" for x in streams):
        raise ValueError("--silent-video ใช้ได้เฉพาะวิดีโอที่ไม่มีแทร็กเสียง เพื่อรักษาเสียงเดิม")
    video_streams=[x for x in streams if x["codec_type"]=="video"]
    if not video_streams:raise ValueError("ไม่พบภาพวิดีโอ")
    duration=check_num(video_streams[0]["duration"],.1,86400)
    if video.stem.startswith("draft-") and (video.parent/"timing.json").is_file():
        timing=read(video.parent/"timing.json")
        if not timing.get("draft") or abs(timing["seconds"]-duration)>.055:
            raise ValueError("เวลาต้นฉบับไม่ตรงกับฉบับเงียบ")
        return timing
    return dict(seconds=duration,scenes=[dict(start=0,end=duration)])

def mix(root,library=None,fetch=True,silent_video=None):
    global np
    try:
        import numpy as np
    except ImportError:
        raise ValueError("ติดตั้ง NumPy ด้วย python -m pip install numpy") from None
    spec=read(root/"sound.json")
    timing=silent_timing(root,silent_video) if silent_video else read(root/"audio/timing.json")
    if not silent_video:
        from demo_tts import announce
        announce(timing)
    scenes=timing["scenes"]
    if not scenes or spec["mode"] not in MODES:
        raise ValueError("ตรวจฉากหรือ mode")
    if (root/"plan.json").is_file() and timing.get("signature"):
        import hashlib
        body=[[s.get(k) for k in ("say","caption","pause")] for s in read(root/"plan.json")["scenes"]]
        if hashlib.sha256(json.dumps(body).encode()).hexdigest()!=timing["signature"]:
            raise ValueError("บทไม่ตรงกับเสียง โปรดตรวจ plan.json และ timing.json")
    active=[]
    for cue in spec["cues"]:
        if cue["role"] not in ROLES or sum(k in cue for k in ("id","file","web"))!=1:
            raise ValueError("ระบุ role และเลือก id, file หรือ web เพียงอย่างเดียวต่อคิว")
        if cue["role"] in MODES[spec["mode"]]:
            active.append(cue)
    if silent_video:
        n=round(RATE*timing["seconds"])
        voicefile=None
        voice=np.zeros((n,2),dtype="f")
        ref=gain(-20)
    else:
        voicefile=local(root,"audio/voice.wav")
        voice=decode(voicefile,timing["seconds"]+.25)
        n=len(voice)
        if abs(n/RATE-timing["seconds"])>.003 or rms(voice)<1.e-6:
            raise ValueError("เสียงพากย์ว่างหรือความยาวไม่ตรงกับ timing.json")
        ref=rms(voice)
    from web_sound import resolve_web
    sources=resolve_all(root,[c["id"] for c in active if "id" in c],library,fetch)
    buses={role:np.zeros_like(voice) for role in ("music","ambience","effects")}
    cues=[]
    for cue in active:
        if "file" in cue:
            path=local(root,cue["file"])
            if path.suffix.lower() not in EXT:
                raise ValueError("รองรับเฉพาะไฟล์เสียง")
            src=path,dict(file=path.relative_to(root).as_posix(),license="Project source")
        elif "web" in cue:
            src=resolve_web(root,cue["web"],fetch,cue.get("webId"))
        else:
            src=sources[cue["id"]]
        cues.append(place(cue,scenes,src,n,ref,buses))
    duck=check_num(spec.get("duckVoiceDb",5),0,24)
    accent=check_num(spec.get("duckEffectsDb",3),0,18)
    speaking=envelope(voice,db(ref)-13,.77,.965)
    focus=envelope(buses["effects"],db(ref)-11,.68,.88)
    atten=speaking*duck+focus*accent
    for name,mult in [("music",1),("ambience",.45)]:
        curve=np.interp(np.arange(n)/480,np.arange(len(atten)),atten).astype("f")
        buses[name]*=(10**(-mult*curve/20))[:,None]
    combined=voice+sum(buses.values())
    target=(root/"audio/sound").resolve()
    if not target.is_relative_to(root):raise ValueError("ตรวจโฟลเดอร์เสียง")
    target.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        tmp=Path(tmp)
        scaled=max(1,float(np.abs(combined).max())/.96)
        wav(tmp/"mix.wav",combined/scaled)
        stat=meter(tmp/"mix.wav")
        master=scaled*gain(min(-15.5-stat["lufs"],-2.-stat["truePeakDb"]))
        for name,y in buses.items():
            wav(tmp/(name+".wav"),y*master)
        wav(tmp/"mix.wav",combined*master)
        report=dict(mode=spec["mode"],seconds=n/RATE,sampleRate=RATE,channels=2,
                    masterDb=round(db(master),2),meter=meter(tmp/"mix.wav"),
                    duckVoiceDb=duck,duckEffectsDb=accent,voice=timing.get("voice"),voiceSHA=digest(voicefile) if voicefile else None,
                    scenes=[],cues=cues)
        for i,s in enumerate(scenes,1):
            a,b=round(s["start"]*RATE),round(s["end"]*RATE)
            base=rms(voice[a:b])
            rel={name:round(db(rms(y[a:b]))-db(base),1) if base and rms(y[a:b])>1e-7 else None for name,y in buses.items()}
            report["scenes"].append(dict(scene=i,start=s["start"],end=s["end"],caption=s.get("caption",""),
                                         relativeDb=rel,cueNumbers=[j for j,c in enumerate(cues,1) if c["start"]<s["end"] and c["end"]>s["start"]]))
        write(tmp/"report.json",report)
        for f in tmp.iterdir():
            f.replace(target/f.name)
    print("มิกซ์",len(cues),"คิว",report["meter"],target/"mix.wav")
    return target/"mix.wav"

def mux(root,video,out,mixed):
    source=local(root,video)
    dest=(root/(out or source.with_name(source.stem+"-sound.mp4"))).resolve()
    if source==dest or not dest.is_relative_to(root) or dest.suffix.lower()!=".mp4" or dest.exists():
        raise ValueError("ตั้งชื่อ MP4 ใหม่ในโฟลเดอร์งาน ห้ามทับไฟล์เดิม")
    probe=subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
                                   "stream=duration","-of","csv=p=0",str(source)])
    with wave.open(str(mixed),"rb") as f:
        if abs(float(probe)-f.getnframes()/RATE)>.055:
            raise ValueError("ความยาวภาพไม่ตรงกับเสียง ตรวจเวอร์ชันที่เลือก")
    with tempfile.TemporaryDirectory(dir=root) as d:
        output=Path(d)/"new.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(source),"-i",str(mixed),
                        "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","224k",
                        "-movflags","+faststart",str(output)],check=True)
        check=meter(output)
        if check["truePeakDb"]>-.5:
            raise ValueError("เสียงหลังเข้ารหัสดังเกินไป ให้ลดระดับมาสเตอร์")
        output.replace(dest)
        print(dest,check)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    cmds=p.add_subparsers(dest="cmd",required=True)
    s=cmds.add_parser("search")
    s.add_argument("query",nargs="?",default="")
    s.add_argument("--kind",choices=["all","local","music","sfx"],default="all")
    s.add_argument("--limit",type=int,default=20)
    web=cmds.add_parser("web",help="ค้นเสียง CC0 เมื่อในคลังไม่มีเสียงที่ตรงฉาก")
    web.add_argument("query")
    for name in ["plan","fetch","mix"]:
        a=cmds.add_parser(name)
        a.add_argument("project",type=Path)
        if name=="plan":
            a.add_argument("--mood",choices=[i for i,m in LOCAL.items() if m["role"]=="music"],default="bounce")
            a.add_argument("--mode",choices=MODES,default="both")
        else:
            a.add_argument("--library",type=Path)
            if name=="fetch":a.add_argument("ids",nargs="+")
            else:
                a.add_argument("--video")
                a.add_argument("--out")
                a.add_argument("--silent-video",action="store_true",help="เพิ่มเสียงในวิดีโอที่ไม่มีแทร็กเสียง ใช้คู่กับ --video")
                network=a.add_mutually_exclusive_group()
                network.add_argument("--fetch",action="store_true",help="ดึงเสียงที่ขาดอัตโนมัติ (ค่าเริ่มต้น)")
                network.add_argument("--offline",dest="fetch",action="store_false",help="ใช้เฉพาะไฟล์ในงานและชุดที่ติดสกิล")
                a.set_defaults(fetch=True)
    args=p.parse_args()
    if args.cmd=="search":
        return search(args.query,args.kind,args.limit)
    if args.cmd=="web":
        from web_sound import candidates
        for item in candidates(args.query):
            print(item["id"],item["name"],item["source"],item["license"])
        return
    root=args.project.resolve()
    if not root.is_dir():raise ValueError("ไม่พบโฟลเดอร์งาน")
    if args.cmd=="plan":
        return make_plan(root,args.mode,args.mood)
    if args.cmd=="fetch":
        for key,(path,meta) in resolve_all(root,args.ids,args.library,True).items():
            print(key,path,meta.get("license",""))
        return
    if args.out and not args.video:raise ValueError("ระบุ --video ด้วย")
    if args.silent_video and not args.video:raise ValueError("ใช้ --silent-video คู่กับ --video")
    mixed=mix(root,args.library,args.fetch,args.video if args.silent_video else None)
    if args.video:
        mux(root,args.video,args.out,mixed)

if __name__=="__main__":
    try:main()
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.CalledProcessError,zipfile.BadZipFile) as err:
        sys.exit(str(err))
