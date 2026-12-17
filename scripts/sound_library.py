"""Read-only audio finder. Never put signed links, accounts or external paths into projects."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
import zipfile

BANK = Path(__file__).resolve().parents[1] / "assets/sound"
LOCAL = {r["id"]: r for r in json.loads((BANK/"bank.json").read_text(encoding="utf-8"))}
EXT = {".mp3", ".wav", ".ogg", ".flac", ".aac", ".m4a", ".opus", ".aif", ".aiff"}
ALIASES = {
    "เปิดขวด": "open bottle", "เปิดฝา": "open bottle", "ขวด": "bottle", "ฟองน้ำ": "water bubbles",
    "ฟอง": "bubbles", "น้ำ": "water", "แก้ว": "glass", "กระดาษ": "paper", "ลม": "wind",
    "ฝน": "rain", "ทะเล": "ocean", "เท้า": "footstep", "เดิน": "walk", "ประตู": "door",
    "รถ": "car", "สวิตช์": "switch", "กดปุ่ม": "click", "ป่า": "forest", "สนุก": "playful",
    "นก": "bird", "ระเบิด": "explosion", "ไฟ": "fire", "อวกาศ": "space", "ต่อสู้": "battle",
    "ปาดภาพ": "whoosh", "ลึกลับ": "mystery", "เสียงพ่น": "spray", "ฟู่": "spray"
}

def catalog():
    with gzip.open(BANK/"library.json.gz", "rt", encoding="utf-8") as f:
        return {x["id"]: x for x in json.load(f)}

def search(query, kind, limit):
    q = query.lower().strip()
    terms = [q, ALIASES.get(q,q)]
    rows = []
    for item in [*LOCAL.values(), *catalog().values()]:
        local = "file" in item
        music = item.get("role",item.get("kind")) == "music"
        if kind == "local" and not local or kind == "music" and not music or kind == "sfx" and music:
            continue
        title = item["name"].lower()
        words = " ".join([title,item["id"],item.get("category",""),*item.get("tags",[])]).lower()
        if any(all(w in words for w in term.split()) for term in terms):
            rank = (0 if local else 1, 0 if any(t in title for t in terms) else 1)
            rows.append((rank,item))
    print(f"พบ {len(rows)} รายการ")
    for _, item in sorted(rows,key=lambda r:r[0])[:limit]:
        label = "ในเครื่อง" if "file" in item else f"{item['kind']} · {item['duration']:.2f} วินาที"
        print(item["id"],"·",item["name"],"·",label)

def library_path(path=None):
    if path:
        return Path(path).expanduser().resolve()
    env = os.environ.get("YADEEP_AUDIO_LIBRARY")
    return Path(env).expanduser().resolve() if env else BANK.parents[2]/"lemo-audio-library"

def read_originals(path):
    path = library_path(path)
    if path.is_file() and path.suffix.lower()==".zip":
        with zipfile.ZipFile(path) as z:
            entry = z.getinfo("skills/lemo-audio-library/assets/catalog.json")
            if entry.file_size > 80000000:
                raise ValueError("ขนาดดัชนีผิดปกติ")
            data = z.read(entry)
        roots = {}
    else:
        p = path/"assets/catalog.json"
        if not p.is_file():
            raise ValueError("ไม่พบคลังต้นทาง ระบุ --library เส้นทาง ZIP ของเจ้าของคลัง หรือใช้ชุด local")
        data = p.read_bytes()
        cfg = Path(os.environ.get("LEMO_AUDIO_LOCATIONS",path/"config.local.json"))
        roots = json.loads(cfg.read_text(encoding="utf-8-sig")).get("roots",{}) if cfg.is_file() else {}
    return {r["id"]:r for r in json.loads(data)["files"]},roots

class Direct(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):
        return None

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(256*1024),b""):
            h.update(b)
    return h.hexdigest()

def verify(path, item):
    if path.stat().st_size != item["bytes"] or digest(path)!=item["sha256"]:
        raise ValueError("ขนาดหรือ SHA256 ไม่ตรงกับต้นฉบับ "+item["id"])

def fetch_one(item, row, roots, out):
    if not row or item["sha256"]!=row["sha256"]:
        raise ValueError("ไม่พบต้นฉบับที่ตรงกับดัชนี "+item["id"])
    base = roots.get(item["collection"])
    source = None
    if base:
        root=Path(base).expanduser().resolve()
        local=(root/row["path"]).resolve()
        if local.is_relative_to(root) and local.is_file():
            source=local
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        part=Path(tmp)/"audio.part"
        if source:
            shutil.copyfile(source,part)
        else:
            url=row.get("url","")
            u=urlsplit(url)
            if (not row.get("remoteVerified") or u.scheme!="https"
                or hashlib.sha256(u.netloc.encode()).hexdigest()!=item["endpointHash"]):
                raise ValueError("ปลายทางไม่ตรงกับคลังที่ตรวจสอบแล้ว")
            try:
                with build_opener(Direct).open(url,timeout=60) as response, part.open("wb") as fp:
                    remain=item["bytes"]
                    while chunk:=response.read(min(262144,remain+1)):
                        remain-=len(chunk)
                        if remain<0:
                            raise ValueError()
                        fp.write(chunk)
            except Exception:
                raise ValueError("ดึงเสียงไม่ได้ กรุณาตรวจอินเทอร์เน็ตและสิทธิ์ต้นทาง "+item["id"]) from None
        verify(part,item)
        part.replace(out)

def resolve_all(root,ids,library=None,allow_download=False):
    result={}
    remote=catalog() if any(i not in LOCAL for i in ids) else {}
    originals=None
    for ident in dict.fromkeys(ids):
        if ident in LOCAL:
            item=LOCAL[ident]
            result[ident]=(BANK/item["file"],item)
            continue
        if ident not in remote:
            raise ValueError("ไม่มีรหัสเสียง "+ident)
        item=remote[ident]
        out=(root/"media/sounds"/(item["sha256"]+item["ext"])).resolve()
        if not out.is_relative_to(root.resolve()):
            raise ValueError("ตำแหน่งไฟล์ต้องอยู่ภายในงาน")
        if out.is_file():
            verify(out,item)
        else:
            if not allow_download:
                raise ValueError("ยังไม่มีไฟล์ "+ident+" ในแคช ให้เอา --offline ออกเมื่อต้องการดึงเสียง")
            if originals is None:
                originals,roots=read_originals(library)
            out.parent.mkdir(parents=True,exist_ok=True)
            fetch_one(item,originals.get(ident),roots,out)
            print("ดึงเสียงจากคลังแล้ว",ident,item["name"],flush=True)
        meta={k:item[k] for k in ("id","name","sha256","collection","license","bytes")}
        if originals and ident in originals:
            meta["author"]=originals[ident].get("author","")
        sidecar=out.with_suffix(out.suffix+".source.json")
        if not sidecar.exists():
            sidecar.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
        result[ident]=(out,meta)
    return result
