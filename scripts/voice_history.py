"""Local history for completed Vibi projects. No script, audio, names, paths or keys in history."""
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from yadeep import video_home

WINDOW = 5
LIMIT = 30


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def project_id(project):
    return digest(os.path.normcase(str(Path(project).resolve())))


def database():
    return video_home() / ".voice-history.sqlite3"


def recent(project):
    path = database()
    if not path.exists():
        return []
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT provider, voices FROM casts WHERE project<>? ORDER BY rowid DESC LIMIT ?",
                              (project_id(project), LIMIT))
            return [(p, json.loads(ids)) for p, ids in rows]
    except (sqlite3.Error, ValueError):
        print("อ่านประวัติเสียงในเครื่องไม่ได้ จะเลือกตามบทและข้อมูลในโปรเจกต์")
        return []


def remember(project, selection):
    path = database()
    voices = json.dumps(sorted(set(selection.voices.values())))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS casts (project TEXT UNIQUE, provider TEXT, voices TEXT)")
            db.execute("INSERT OR REPLACE INTO casts VALUES (?,?,?)",
                       (project_id(project), selection.provider, voices))
            db.execute("DELETE FROM casts WHERE rowid NOT IN (SELECT rowid FROM casts ORDER BY rowid DESC LIMIT ?)",
                       (LIMIT,))
    except (OSError, sqlite3.Error):
        print("พากย์เสร็จแล้ว แต่บันทึกประวัติเสียงไม่ได้ ไม่ต้องพากย์ซ้ำ")


def read_cast(project, signature):
    path = project / ".voice-cache" / ("cast-" + signature + ".json")
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("voices"), dict):
            raise ValueError
        return data
    except (ValueError, OSError):
        raise ValueError("อ่านรายชื่อเสียงเดิมไม่ได้ ตรวจไฟล์ cast ใน .voice-cache ก่อนใช้เครดิต") from None


def previous_cast(project, roles, models):
    """Keep an older Turbo project's own cast when upgrading a project in place."""
    if any((project / ".voice-cache").glob("cast-*.json")):
        return None
    for sub in ("audio", "preview"):
        path = project / sub / "timing.json"
        if not path.is_file():
            continue
        try:
            old = json.loads(path.read_text(encoding="utf-8-sig"))
            provider = old.get("provider")
            if (old.get("mode") == "premium" and provider in ("minimax", "elevenlabs")
                    and old.get("model") == models[provider][0]
                    and isinstance(old.get("speakerVoices"), dict) and set(old["speakerVoices"]) == set(roles)):
                return {"provider": provider, "voices": old["speakerVoices"]}
        except (ValueError, OSError, AttributeError):
            continue
    return None


def pin(project, signature, provider, voices):
    cache = project / ".voice-cache"
    cache.mkdir(exist_ok=True)
    path = cache / ("cast-" + signature + ".json")
    with tempfile.NamedTemporaryFile("w", dir=cache, delete=False, encoding="utf-8") as out:
        json.dump({"provider": provider, "voices": voices}, out, ensure_ascii=False)
    Path(out.name).replace(path)
