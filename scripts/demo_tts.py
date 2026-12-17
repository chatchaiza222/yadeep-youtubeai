"""Thai demo speech. This client never needs credentials or the Vibi client."""
import http.client
import json
import time
import urllib.error
import urllib.request

URL = "https://tts-api.netlify.app/"
LANG = "th"
SPEED = 1.3
ENGINE = "tts-api.netlify.app"
VOICE = f"{LANG}-{SPEED}"
NOTICE = "เสียงพากย์นี้เป็นเสียงเดโมสำหรับตรวจเนื้อหาและจังหวะครับ หลังยืนยันคลิปแล้ว ขั้นต่อไปจะใช้เสียงพรีเมียม Vibi หากมีคีย์และเครดิตเพียงพอ"
MAX_BYTES = 16 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def announce(timing):
    if timing.get("isDemo") or timing.get("engine") == ENGINE:
        print(NOTICE, flush=True)


def synthesize(text, voice, directory):
    if voice != VOICE or not text.strip():
        raise ValueError("ตรวจบทและเสียงเดโมภาษาไทย")
    payload = json.dumps({"text": text, "speed": SPEED, "lang": LANG}, ensure_ascii=False).encode()
    request = urllib.request.Request(URL, data=payload, headers={
        "User-Agent": "Yadeep-YouTubeAI/1.0", "Accept": "audio/mpeg, audio/*",
        "Content-Type": "application/json"
    })
    client = urllib.request.build_opener(NoRedirect)
    for attempt in range(2):
        try:
            with client.open(request, timeout=30) as response:
                if not response.headers.get_content_type().startswith("audio/"):
                    raise ValueError("บริการเดโมไม่ได้ส่งไฟล์เสียง ลองแบ่งบทให้สั้นลง")
                data = response.read(MAX_BYTES + 1)
            break
        except urllib.error.HTTPError as exc:
            exc.close()
            if attempt or exc.code not in (502, 503, 504):
                raise ValueError(f"เสียงเดโมตอบ HTTP {exc.code} โปรดลองภายหลัง เก็บช่วงที่ทำสำเร็จแล้ว") from None
        except (OSError, http.client.HTTPException):
            if attempt:
                raise ValueError("เชื่อมต่อบริการเดโมไม่ได้ ตรวจอินเทอร์เน็ตแล้วลองใหม่ เก็บช่วงที่ทำสำเร็จแล้ว") from None
        time.sleep(1)
    if not 128 <= len(data) <= MAX_BYTES or not (
            data.startswith(b"ID3") or (data[0] == 0xff and data[1] & 0xe0 == 0xe0)):
        raise ValueError("ไฟล์เดโมไม่ใช่ MP3 ที่ใช้งานได้ ลองแบ่งบทให้สั้นลง")
    output = directory / "demo.mp3"
    output.write_bytes(data)
    return output
