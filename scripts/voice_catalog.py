"""Download public voice catalogue samples only. No TTS jobs, cloned voices or user history."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time, urllib.parse, argparse, subprocess, json, shutil, re, sys
from vibi import api,fetch_audio,VOICE_ID,GALLERY_EXAMPLES,MODEL_NAMES
import vibi_key

ROOT=Path(__file__).resolve().parents[1]/"assets"/"voices"
SOURCES=[
    ("elevenlabs","ไทย","/shared-voices",{"required_languages":"th","sort":"trending"},0),
    ("elevenlabs","มาตรฐาน","/default-voices",{},0),
    ("minimax","ไทย","/minimax/system-voices",{"language":"Thai"},1),
    ("capcut","ไทย","/capcut/system-voices",{"language":"th"},1)
]
def voices(key):
    seen=set()
    for provider,group,path,filters,first in SOURCES:
        added=0
        for page in range(first,first+100):
            params={**filters,"page_size":100}
            if path!="/default-voices":params["page"]=page
            res=api(path+"?"+urllib.parse.urlencode(params),key)
            rows=res.get("voices",res.get("voice_list",[]))
            count=0
            for row in rows:
                vid=str(row["voice_id"])
                if not VOICE_ID.fullmatch(vid):raise ValueError("รูปแบบรหัสเสียงไม่ตรงเอกสาร")
                if (provider,vid) in seen:continue
                seen.add((provider,vid));count+=1;added+=1
                tags=row.get("tag_list") or row.get("tags") or []
                gender=(row.get("gender") or next((x for x in tags if x.lower() in ("male","female")),"")).lower()
                name=str(row.get('name') or row.get('voice_name') or vid)
                style=row.get('use_case') or (', '.join(tags[3:]) if provider=="minimax" else ', '.join(tags[:3]))
                sample=row.get('preview_url') or row.get('sample_audio')
                verified=next((item.get('preview_url') for item in row.get("verified_languages") or []
                               if item.get('language_id')=='th' and item.get('preview_url')),None)
                entry=dict(provider=provider,id=vid,group=group,gender=gender,name=name,style=style,
                           file=f"audio/{provider}-{vid}.mp3",recommended=vid==GALLERY_EXAMPLES.get(provider))
                yield entry,verified or sample
            if not res.get("has_more"):break
            if not count or path=="/default-voices":raise ValueError("พบหน้าซ้ำ ตรวจรายการเสียงกับผู้ให้บริการ")
        if not added:raise ValueError("ไม่ได้รับเสียงจาก "+provider)
        print(provider,group,added,flush=True)

def valid(path):
    if not path.is_file():return False
    p=subprocess.run(["ffprobe","-v","error","-protocol_whitelist","file,pipe","-select_streams","a:0",
                      "-show_entries","stream=codec_name","-of","csv=p=0",str(path)],capture_output=True)
    return p.returncode==0 and bool(p.stdout.strip())

def with_samples(records,target):
    import demo_tts
    edge="audio/premwadee.mp3"
    demo="audio/demo-th-1-3.mp3"
    samples=[row for row in records if row["provider"] not in ("edge","demo")]
    for row in samples:
        row["recommended"]=GALLERY_EXAMPLES.get(row["provider"])==row["id"]
        row["model"]=MODEL_NAMES.get(row["provider"],"")
    samples.sort(key=lambda row:(not row['recommended'],row['provider']!='minimax' if row['recommended'] else False,
                                 row["group"]!="ไทย",row["provider"],row["name"].lower()))
    samples.insert(2,dict(provider="demo",name="เดโมภาษาไทย 1.3 เท่า",id=demo_tts.VOICE,
        gender="",style="เดโมฟรี · ฟังจังหวะก่อนพากย์จริง",group="ไทย",file=demo if valid(target/demo) else None,
        recommended=False,notice=demo_tts.NOTICE))
    samples.append(dict(provider="edge",name="เปรมวดี · Premwadee Neural",id="th-TH-PremwadeeNeural",
        gender="female",style="สำหรับงานเดิม",group="ไทย",file=edge if valid(target/edge) else None,recommended=False))
    return samples

def sync(target):
    key=vibi_key.get()
    if not key:raise ValueError("ตั้งค่า Vibi ก่อนอัปเดตคลัง")
    if not shutil.which("ffprobe"):raise ValueError("ต้องมี ffprobe เพื่อตรวจเสียง")
    (target/"audio").mkdir(parents=True,exist_ok=True)
    items=list(voices(key))
    def download(pair):
        row,url=pair
        path=target/row["file"]
        if valid(path):return row
        if url:
            tmp=path.with_suffix(".part")
            for n in range(2):
                try:
                    fetch_audio(url,tmp,key)
                    if not valid(tmp):raise ValueError("ffprobe เปิดไฟล์ไม่ได้")
                    tmp.replace(path)
                    return row
                except ValueError as err:
                    if n:print("ตัวอย่างไม่พร้อม",row["id"],str(err),flush=True)
                    else:time.sleep(1)
                finally:tmp.unlink(missing_ok=True)
        row["file"]=None
        return row
    with ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(download,items))
    records=with_samples(records,target)
    data=json.dumps(records,ensure_ascii=False,indent=2)
    if key in data or re.search(r"sk_[A-Za-z0-9]{20,}",data):raise ValueError("ข้อมูลไม่เหมาะสำหรับบันทึก")
    # JS data file works in the offline guide over file://, no local web server.
    tmp=target/"voices.tmp"
    tmp.write_text("window.voiceCatalog = "+data+";\n",encoding="utf-8")
    tmp.replace(target/"voices.js")
    print("เสียง",len(records),"มีตัวอย่าง",sum(bool(r["file"]) for r in records),flush=True)
def catalog():
    text=(ROOT/"voices.js").read_text(encoding="utf-8-sig")
    return json.loads(text.split("=",1)[1].strip().rstrip(";"))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sync",action="store_true",help="อัปเดตเสียงไทยและเสียงมาตรฐานจาก Vibi")
    p.add_argument("--find",default="")
    a=p.parse_args()
    if a.sync:return sync(ROOT)
    for row in catalog():
        if a.find.casefold() in " ".join(str(x) for x in row.values()).casefold():
            print(" · ".join([row.get("model") or row["provider"]]+[str(row[k]) for k in ("name","gender","style","id")]))
            if row.get("notice"):print(row["notice"])
    print(ROOT/"index.html")
if __name__=="__main__":
    try:main()
    except (OSError,ValueError,KeyError) as e:sys.exit(str(e))
