"""Choose a single Vibi Turbo model using the full plan, even for a one-scene preview."""
from dataclasses import dataclass
from vibi import MODEL_NAMES, MODELS, VOICE_ID
import voice_history as history
from voice_catalog import catalog


@dataclass(frozen=True)
class Selection:
    provider: str
    speakers: tuple
    voices: dict
    names: dict
    reason: str

    @property
    def model(self):
        return MODELS[self.provider][0]

    def describe(self):
        print(f"Vibi · {MODEL_NAMES[self.provider]} · {self.reason}")
        for speaker, voice in self.voices.items():
            print(f"{speaker} · {self.names.get(voice, voice)} · {voice}")


# Names describe delivery, not the subject of the clip.
TONES = {
    "educational": ("อธิบายชัดเจน", ("informative_educational", "e-learning", "educational", "knowledgeable", "explainer")),
    "documentary": ("สารคดี", ("documentary", "narrative_story", "narration", "broadcaster", "deep")),
    "story": ("เล่าเรื่อง", ("narrative_story", "storyteller", "audiobook", "narrator")),
    "dramatic": ("ลึกลับหรือตื่นเต้น", ("deep", "dramatic", "entertainment_tv", "narrative_story", "trailers")),
    "lively": ("สดใส กระฉับกระเฉง", ("cheerful", "energetic", "vibrant", "entertainment_tv", "social_media", "social")),
    "friendly": ("ชวนคุย", ("conversational", "friendly", "casual", "podcast", "natural")),
    "warm": ("อบอุ่น", ("warm", "gentle", "soft", "calm", "serene", "tender")),
    "commercial": ("โฆษณา", ("advertisement", "commercials", "reviewer", "energetic", "confident")),
}
HINTS = [
    ("dramatic", ("ปริศนา", "ลึกลับ", "สืบสวน", "อาชญากรรม", "crime", "mystery", "thriller")),
    ("commercial", ("โฆษณา", "โปรโมต", "รีวิวสินค้า", "product", "commercial")),
    ("warm", ("ก่อนนอน", "อบอุ่น", "ผ่อนคลาย", "meditation")),
    ("friendly", ("พูดคุย", "สัมภาษณ์", "พอดแคสต์", "podcast")),
    ("story", ("นิทาน", "เรื่องเล่า", "ตำนาน", "fable", "story")),
    ("lively", ("การ์ตูน", "ตลก", "สนุก", "cartoon", "comedy")),
    ("documentary", ("สารคดี", "ประวัติศาสตร์", "สงคราม", "history", "documentary", "mapboard")),
]


def infer_tone(plan):
    value = plan.get("voiceTone", "auto")
    if value != "auto":
        return value
    topic = str(plan.get("topic", "")).lower()
    style = str(plan.get("style", "")).lower()
    for text in (topic, style):
        for tone, hints in HINTS:
            if any(word in text for word in hints):
                return tone
    return "educational"


def suitability(row, tone):
    description = (row["name"] + " " + row["style"]).lower()
    return sum(tag in description for tag in TONES[tone][1])


def rank(row, tone, recent, seed, speaker):
    vid = row["id"]
    distances = [i for i,(p,ids) in enumerate(recent) if row["provider"] == p and vid in ids]
    gap = distances[0] if distances else history.LIMIT
    fit = suitability(row, tone)
    # Prefer a suitable fresh voice. Among comparable matches, rotate before reusing.
    return (gap >= history.WINDOW, min(gap, history.WINDOW), fit > 0, -len(distances),
            fit, gap, history.digest([seed, speaker, vid]))


def choose(plan, provider="auto", voice=None, project=None, *, pin=False):
    rows = [r for r in catalog() if r["provider"] in MODELS]
    labels = tuple(scene.get("speaker", "ผู้บรรยาย") for scene in plan["scenes"])
    if any(not isinstance(s, str) or not s.strip() for s in labels):
        raise ValueError("ใส่ชื่อ speaker ให้ครบ หรือลบช่องนี้เมื่อเป็นผู้บรรยายหลัก")
    labels = tuple(s.strip() for s in labels)
    roles = list(dict.fromkeys(labels))
    profile = plan.get("voiceProfile", "auto")
    if profile not in ("auto", "fast", "variety"):
        raise ValueError("voiceProfile ใช้ auto, fast หรือ variety")
    assigned = plan.get("speakerVoices", {}) if voice is None else {s: voice for s in roles}
    if not isinstance(assigned, dict) or any(s not in roles for s in assigned):
        raise ValueError("ตรวจชื่อผู้พูดใน speakerVoices ให้ตรงกับ speaker ของฉาก")
    tone = infer_tone(plan)
    overrides = plan.get("speakerTones", {})
    if not isinstance(overrides, dict) or any(role not in roles for role in overrides):
        raise ValueError("ตรวจชื่อผู้พูดใน speakerTones")
    tones = {s:overrides.get(s, tone) for s in roles}
    if any(not isinstance(t, str) or t not in TONES for t in tones.values()):
        raise ValueError("เลือกโทนจาก " + ", ".join(TONES))
    signature = history.digest([provider, profile, assigned, tones, plan.get("voiceTake", 1)])
    seed = history.project_id(project) if project else history.digest(plan.get("topic", ""))
    recent = history.recent(project) if project else []
    pinned = history.read_cast(project, signature) if project else None
    migrated = False
    if (project and pinned is None and provider == profile == "auto" and not assigned and not overrides
            and plan.get("voiceTone", "auto") == "auto" and plan.get("voiceTake", 1) == 1):
        pinned = history.previous_cast(project, roles, MODELS)
        migrated = pinned is not None
    known = set()
    for vid in assigned.values():
        if not isinstance(vid, str) or not VOICE_ID.fullmatch(vid):
            raise ValueError("ตรวจรหัสเสียงพรีเมียม")
        matches = {r["provider"] for r in rows if r["id"] == vid}
        if provider == "auto" and len(matches) != 1:
            raise ValueError("หากรหัสเสียงอยู่นอกคลังหรือซ้ำกัน ให้ระบุ --provider ให้ตรงกับรหัส")
        if matches and provider != "auto" and provider not in matches:
            raise ValueError("รหัสเสียงไม่ตรงกับบริการที่เลือก กรุณาตรวจคลังเสียง")
        known.update(matches)
    if pinned is not None:
        saved = pinned.get("provider")
        voices = pinned["voices"]
        if (saved not in MODELS or provider not in ("auto", saved) or set(roles) != set(voices)
            or any(not isinstance(v, str) or not VOICE_ID.fullmatch(v) for v in voices.values())
            or any(voices[s] != v for s,v in assigned.items())
            or any(any(r["id"] == v for r in rows) and not any(r["id"] == v and r["provider"] == saved for r in rows)
                   for v in voices.values())):
            raise ValueError("รายชื่อเสียงเดิมไม่ตรงกับโปรเจกต์ ตรวจไฟล์ cast ก่อนใช้เครดิต")
        names = {r["id"]: r["name"] for r in rows if r["provider"] == saved}
        if pin and migrated:
            history.pin(project, signature, saved, voices)
        return Selection(saved, labels, voices, names, "ใช้เสียงประจำโปรเจกต์เดิม")
    if provider != "auto":
        reason = "เลือกตามบริการที่ระบุ"
    elif len(known) > 1:
        raise ValueError("เลือกเสียงทุกบทบาทจากบริการเดียวกันก่อนใช้เครดิต")
    elif known:
        provider = known.pop()
        reason = "เลือกตามรหัสเสียงในคลัง"
    elif profile == "variety" or (profile == "auto" and len(roles) > 1):
        provider = "elevenlabs"
        reason = "มีหลายบทบาท" if len(roles) > 1 else "ต้องการโทนเสียงที่หลากหลาย"
    elif profile == "fast":
        provider, reason = "minimax", "เน้นความเร็วตามที่ระบุ"
    elif tones[roles[0]] == "dramatic":
        provider, reason = "elevenlabs", "เลือกเสียงเฉพาะทางสำหรับบทลึกลับหรือตื่นเต้น"
    elif len(recent) >= 2 and all(p == "minimax" for p, _ in recent[:2]):
        provider, reason = "elevenlabs", "เพิ่มความหลากหลายหลังใช้ Speech 2.8 Turbo สองโปรเจกต์"
    else:
        used = {v for p, ids in recent[:history.WINDOW] if p == "minimax" for v in ids}
        fresh = [r for r in rows if r["provider"] == "minimax" and r["group"] == "ไทย"
                 and r["id"] not in used and suitability(r, tones[roles[0]])]
        if fresh:
            provider, reason = "minimax", "มีเสียงที่เข้ากับบทและเน้นความเร็ว"
        else:
            provider, reason = "elevenlabs", "ขยายตัวเลือกเพื่อหาเสียงที่เหมาะและไม่ซ้ำ"
    names = {r["id"]:r["name"] for r in rows if r["provider"] == provider}
    if provider == "capcut" and len(assigned) != len(roles):
        raise ValueError("ระบุรหัสเสียง CapCut ให้ครบทุกบทบาท")
    pool = [r for r in rows if r["provider"] == provider and r["group"] == "ไทย"
            and r["id"] not in assigned.values()]
    voices = {}
    for speaker in roles:
        if speaker in assigned:
            voices[speaker] = assigned[speaker]
        elif pool:
            pick = max(pool, key=lambda r:rank(r, tones[speaker], recent, (seed, signature), speaker))
            voices[speaker] = pick["id"]
            pool.remove(pick)
        else:
            raise ValueError("จำนวนเสียงไทยในคลังไม่พอกับบทบาทที่กำหนด ตรวจคลังเสียงก่อนพากย์")
    if project and pin:
        history.pin(project, signature, provider, voices)
    if len(roles) == 1 and not assigned:
        reason += " · โทน" + TONES[tones[roles[0]]][0]
    return Selection(provider, labels, voices, names, reason)
