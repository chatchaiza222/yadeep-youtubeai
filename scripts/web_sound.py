"""Find a missing audio cue via Openverse and verify its Freesound source before caching."""
import hashlib
import json
import re
import subprocess
import tempfile
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,build_opener
from urllib.error import HTTPError
from sound_library import Direct,digest,verify

API="https://api.openverse.org/v1/audio/"
CC0="https://creativecommons.org/publicdomain/zero/1.0/"
MAX_FILE=32*1024*1024

def get(url,limit,types):
    req=Request(url,headers={"User-Agent":"Yadeep-YouTubeAI/1.0 (audio sourcing)"})
    try:
        with build_opener(Direct).open(req,timeout=20) as r:
            if r.status!=200 or r.headers.get_content_type() not in types:
                raise ValueError("แหล่งเสียงส่งข้อมูลผิดรูปแบบ")
            data=r.read(limit+1)
            if not data or len(data)>limit:
                raise ValueError("ไม่พบข้อมูลหรือไฟล์มีขนาดเกินกำหนด")
            return data
    except HTTPError as e:
        if e.code==429:
            raise RuntimeError("บริการค้นหาเสียงจำกัดจำนวนครั้ง กรุณาลองใหม่ภายหลัง") from None
        raise ValueError("แหล่งเสียงตอบกลับ HTTP "+str(e.code)) from None
    except OSError:
        raise ValueError("เชื่อมต่อแหล่งเสียงไม่ได้") from None

def keyword(term):
    if not isinstance(term,str) or not re.fullmatch(r"[\w\s\-]{1,90}",term) or not term.strip():
        raise ValueError("ใช้เฉพาะคำค้นเสียงสั้น ๆ ไม่ใส่ URL บทพูดหรือชื่อไฟล์")
    return " ".join(term.lower().split())

def candidates(query):
    params=dict(q=keyword(query),license="cc0",source="freesound",page_size=10,mature="false")
    records=json.loads(get(API+"?"+urlencode(params),1500000,{"application/json"}))
    for r in records.get("results",[]):
        if (r.get("source")!="freesound" or r.get("mature") or r.get("license")!="cc0"
                or (r.get("license_url") or "").rstrip("/")!=CC0.rstrip("/")):
            continue
        landing=(r.get("foreign_landing_url") or "").rstrip("/")+"/"
        m=re.fullmatch(r"https://freesound\.org/people/([\w.\-]+)/sounds/(\d+)/",landing)
        asset=r.get("url") or ""
        if not m or not re.fullmatch(r"https://cdn\.freesound\.org/previews/\d+/"+m[2]+r"_\d+-hq\.mp3",asset):
            continue
        yield dict(id="freesound-"+m[2],name=" ".join((r.get("title") or "").split())[:130],
                   author=m[1],source=landing,license="CC0-1.0",licenseUrl=CC0,
                   audioUrl=asset,format="Freesound HQ MP3",search="Openverse")

def checked_bytes(item):
    page=get(item["source"],2500000,{"text/html"}).decode("utf-8","replace")
    license_tag=r'<a\b(?=[^>]*\btitle="Go to the full license text")(?=[^>]*\bhref="https?://creativecommons\.org/publicdomain/zero/1\.0/?")[^>]*>'
    if not re.search(license_tag,page,re.I) or item["audioUrl"] not in page:
        raise ValueError("ยืนยันแหล่งไฟล์หรือ CC0 บนหน้าต้นทางไม่ได้")
    data=get(item["audioUrl"],MAX_FILE,{"audio/mpeg","audio/mp3","application/octet-stream"})
    if not (data.startswith(b"ID3") or (len(data)>2 and data[0]==255 and data[1]&224==224)):
        raise ValueError("รูปแบบ MP3 ไม่ถูกต้อง")
    return data

def resolve_web(root,term,online=True,pick=None):
    query=keyword(term)
    if pick is not None and not re.fullmatch(r"freesound-\d+",str(pick)):
        raise ValueError("รหัส webId ต้องมาจากผลค้น Freesound")
    key=hashlib.sha256(json.dumps([query,pick]).encode()).hexdigest()
    folder=(root/"media/sounds/web"/key).resolve()
    if not folder.is_relative_to(root.resolve()):
        raise ValueError("ตำแหน่งเสียงอยู่นอกโปรเจกต์")
    out=folder/"audio.mp3"
    record=folder/"audio.mp3.source.json"
    if folder.exists():
        if not out.is_file() or not record.is_file() or out.is_symlink() or record.is_symlink():
            raise ValueError("แคชเสียงเว็บไม่สมบูรณ์")
        meta=json.loads(record.read_text(encoding="utf8"))
        verify(out,meta)
        return out,meta
    if not online:
        raise ValueError("ยังไม่มีเสียงเว็บนี้ในแคชและกำลังใช้ --offline")
    folder.parent.mkdir(parents=True,exist_ok=True)
    tries=0
    for item in candidates(query):
        if pick and pick!=item["id"]:continue
        if tries>=3:break
        tries+=1
        try:
            data=checked_bytes(item)
            with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
                new=Path(tmp)/"checked"
                new.mkdir()
                raw=new/out.name
                raw.write_bytes(data)
                check=subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe",
                    "-f","mp3","-i",str(raw),"-map","0:a:0","-f","null","-"],capture_output=True,timeout=35)
                if check.returncode:continue
                meta=dict(item,sha256=digest(raw),bytes=len(data),verifiedAt=datetime.now(timezone.utc).isoformat())
                (new/record.name).write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf8")
                new.rename(folder)
            print("ดึงเสียงเว็บ",meta["id"],meta["name"],meta["source"],flush=True)
            return out,meta
        except (ValueError,subprocess.TimeoutExpired):
            continue
    raise ValueError("ยังไม่พบเสียงที่ดึงและตรวจ CC0 ได้ ลองคำค้นอื่นหรือตรวจแหล่งที่ผู้ใช้อนุญาต")
