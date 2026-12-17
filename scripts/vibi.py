"""Vibi REST client. Auth stays on the documented HTTPS API origin."""
import json, os, re, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
import vibi_key

ORIGIN="https://api.vibi.pro"
UA="Yadeep-YouTubeAI/1.0"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def api(path,key=None,data=None,*,multipart=None):
    key=key or vibi_key.get()
    if not key:raise ValueError("ต้องตั้งคีย์ Vibi ก่อน ใช้ scripts/vibi_key.py set --gui")
    if not re.fullmatch(r"[A-Za-z0-9._-]{12,512}",key):raise ValueError("รูปแบบคีย์ไม่ถูกต้อง")
    if not path.startswith("/") or path.startswith("//"):raise ValueError("พาธ API ไม่ถูกต้อง")
    headers={"xi-api-key":key,"User-Agent":UA,"Accept":"application/json"}
    body=None
    if multipart:
        if path!="/minimax/voices/clone" or not isinstance(data,bytes) or not re.fullmatch(r"multipart/form-data; boundary=[A-Za-z0-9-]+",multipart):
            raise ValueError("รูปแบบข้อมูลเสียงไม่ถูกต้อง")
        body=data
        headers["Content-Type"]=multipart
    elif data is not None:
        body=json.dumps(data,ensure_ascii=False).encode()
        headers["Content-Type"]="application/json"
    req=urllib.request.Request(ORIGIN+"/v1"+path,headers=headers,data=body)
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=150 if multipart else 40) as response:
            return json.loads(response.read(16000000))
    except urllib.error.HTTPError as e:
        reason={401:"คีย์ใช้ไม่ได้ กรุณาตั้งใหม่",402:"เครดิตไม่พอ หยุดพากย์และเก็บงานเดิมไว้ เติมเครดิตแล้วทำต่อได้",403:"ตรวจสิทธิ์",429:"ถึงขีดจำกัด กรุณารอก่อน"}.get(e.code,"ตรวจสถานะที่ Vibi")
        raise ValueError(f"Vibi HTTP {e.code} · {reason}") from None
    except (ValueError,OSError):
        raise ValueError("ติดต่อ Vibi ไม่สำเร็จหรือไม่ได้รับ JSON") from None

def balance(key=None):
    from decimal import Decimal,InvalidOperation
    profile=api("/auth/me",key)
    try:
        value=Decimal(str(profile.get("credit_balance")))
        if not value.is_finite():raise InvalidOperation
        return value
    except (AttributeError,InvalidOperation):
        raise ValueError("ตรวจยอดเครดิต Vibi ไม่ได้ ยังไม่ส่งบทพากย์") from None

VOICE_ID = re.compile(r"[A-Za-z0-9_-]{5,120}")
MODELS = {"minimax":("speech-2.8-turbo","Thai"),"elevenlabs":("eleven_v4_turbo","th"),"capcut":("capcut","th")}
MODEL_NAMES = {"minimax":"Speech 2.8 Turbo","elevenlabs":"Eleven v4 Turbo","capcut":"CapCut"}
# Example cards shown in the offline gallery, independent of speech selection.
GALLERY_EXAMPLES = {"minimax":"259752647004356","elevenlabs":"xhsefKjqHWkDAyYpmYXF"}
PROVIDERS = {"storage.googleapis.com","api.us.elevenlabs.io","api.elevenlabs.io","filecdn.minimax.chat",
             "cdn.hailuoai.video","api.vibi.pro","vibi.pro","cdn.vibi.pro"}

def fetch_audio(url, destination, key=None):
    # Only the fixed Vibi origin may receive authentication. Follow redirects manually.
    for _ in range(4):
        u=urllib.parse.urlsplit(url)
        host=u.hostname or ""
        if (u.scheme!="https" or u.port not in (None,443) or u.username is not None or
           (host not in PROVIDERS and not host.endswith((".vibi.pro",".r2.dev",".googleapis.com",".elevenlabs.io")))):
            raise ValueError("โดเมนไฟล์เสียงไม่อยู่ในรายชื่อที่อนุญาต")
        headers={"User-Agent":UA,"Accept":"audio/*, application/octet-stream"}
        if key and host=="api.vibi.pro" and u.path.startswith(("/v1/capcut/voices/","/audio/","/v1/audio/")):
            headers["xi-api-key"]=key
        try:
            req=urllib.request.Request(url,headers=headers)
            with urllib.request.build_opener(NoRedirect).open(req,timeout=45) as response:
                if response.headers.get_content_type().startswith(('text/html','application/json')):
                    raise ValueError("บริการไม่ได้ส่งไฟล์เสียง")
                content=response.read(33554433)
                if not 128<len(content)<=33554432:
                    raise ValueError("ขนาดไฟล์เสียงไม่ถูกต้อง")
                if not (content[:3]==b'ID3' or content[:4] in (b'RIFF',b'OggS',b'fLaC') or
                        content[4:8]==b'ftyp' or (content[0]==255 and content[1]&224==224)):
                    raise ValueError("ชนิดไฟล์เสียงไม่รองรับ")
                Path(destination).write_bytes(content)
                return
        except urllib.error.HTTPError as exc:
            if exc.code in (301,302,303,307,308) and exc.headers.get("Location"):
                url=urllib.parse.urljoin(url,exc.headers["Location"])
                continue
            raise ValueError("ดาวน์โหลดเสียงไม่สำเร็จ HTTP "+str(exc.code)) from None
        except OSError:
            raise ValueError("ติดต่อคลังไฟล์เสียงไม่ได้") from None
    raise ValueError("เปลี่ยนที่อยู่ไฟล์เสียงหลายครั้งเกินไป")

def synthesize(text,voice,provider,temp,receipt,*,voice_settings):
    if not VOICE_ID.fullmatch(voice) or provider not in MODELS:
        raise ValueError("รหัสเสียงหรือบริการไม่ถูกต้อง")
    if not 1<=len(text)<=5000:raise ValueError("แบ่งบทให้สั้นลงก่อนส่ง Vibi")
    model,language=MODELS[provider]
    key=vibi_key.get()
    if not key:raise ValueError("ยังไม่มีคีย์ Vibi ใช้ scripts/vibi_key.py set --gui")
    if not receipt.exists():
        # An ambiguous response must not cause a second charged request.
        with receipt.open("x",encoding="utf-8") as f:f.write("submitting")
        payload=dict(text=text,model_id=model,provider=provider,language_code=language,export_transcript=False)
        payload["voice_settings"]=voice_settings
        try:
            response=api("/text-to-speech/"+voice,key,payload)
        except ValueError as exc:
            if str(exc).startswith(("Vibi HTTP 400 ","Vibi HTTP 401 ","Vibi HTTP 402 ","Vibi HTTP 403 ","Vibi HTTP 422 ","Vibi HTTP 429 ")):
                receipt.unlink(missing_ok=True)  # rejected before a job was queued
            raise
        job=str(response.get("id",""))
        if not VOICE_ID.fullmatch(job):
            raise ValueError("Vibi ไม่ส่งรหัสงาน ตรวจประวัติก่อนส่งใหม่")
        pending=receipt.with_suffix(".pending")
        pending.write_text(job,encoding="utf-8")
        pending.replace(receipt)
    job=receipt.read_text(encoding="utf-8").strip()
    if job=="submitting" or not VOICE_ID.fullmatch(job):
        raise ValueError("ตรวจสถานะคำขอก่อนหน้าใน Vibi ก่อน เพื่อไม่ให้เสียเครดิตซ้ำ")
    timeout=time.monotonic()+180
    while time.monotonic()<timeout:
        reply=api("/history/"+job,key)
        state=reply.get("status")
        if state=="completed":
            link=(reply.get("result") or {}).get("audio_url") or reply.get("audio_url")
            if not link:raise ValueError("Vibi ยังไม่คืนที่อยู่ไฟล์เสียง เรียกคำสั่งเดิมเพื่อเช็กงาน")
            raw=temp/"vibi.mp3"
            fetch_audio(link,raw,key)
            return raw
        if state=="failed":raise ValueError("งาน Vibi ล้มเหลว ตรวจใน Vibi ก่อนส่งงานใหม่")
        if state not in ("pending","processing","queued","running"):
            raise ValueError("สถานะ Vibi ไม่ตรงเอกสาร ตรวจงานเดิมก่อนส่งใหม่")
        time.sleep(2.5)
    raise ValueError("Vibi ยังทำงานอยู่ ใช้คำสั่งเดิมเพื่อตรวจต่อโดยไม่ส่งงานซ้ำ")
