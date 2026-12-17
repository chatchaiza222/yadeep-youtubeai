"""Per-scene Thai delivery. Keep performance cues separate from the approved script."""
import hashlib
import json
import math
import subprocess

# Thai label, tempo, pitch (semitones), volume, stability, end pause.
PRESETS = {
    "curious":   ("สงสัย",    1.02,  1, 1.00, .5, .34),
    "excited":   ("ตื่นเต้น",   1.10,  2, 1.07,  0, .19),
    "happy":     ("ดีใจ",     1.06,  1, 1.04, .5, .22),
    "surprised": ("แปลกใจ",   1.04,  2, 1.06,  0, .38),
    "tense":     ("ลุ้น",       .94, -1,  .97, .5, .42),
    "serious":   ("จริงจัง",    .95, -1, 1.01,  1, .31),
    "sad":       ("เศร้า",     .88, -2,  .91, .5, .48),
    "angry":     ("โกรธ",    1.05, -1, 1.08,  0, .23),
    "warm":      ("อบอุ่น",    .96,  0,  .97, .5, .36),
    "calm":      ("สงบ",      .92,  0,  .95,  1, .40),
    "confident": ("มั่นใจ",    .98,  0, 1.03,  1, .43),
    "explain":   ("อธิบาย",   1.00,  0, 1.00, .5, .26),
}
ALIASES = {v[0]:k for k,v in PRESETS.items()}
ALIASES.update({"joy":"happy","surprise":"surprised","fear":"tense","afraid":"tense",
                "fearful":"tense","neutral":"explain","สดใส":"happy","กลัว":"tense","ลึกลับ":"tense"})
TONES = {"dramatic":"tense","educational":"explain","documentary":"serious","story":"warm",
         "friendly":"happy","lively":"excited","warm":"warm","commercial":"confident"}

def infer(plan, scene, index):
    text = scene["say"].strip()
    if any(w in text for w in ("ความสูญเสีย","เสียใจ","เศร้า","โศก","เสียชีวิต")):return "sad"
    if any(w in text for w in ("อันตราย","คำเตือน","ระวัง","ห้าม")):return "serious"
    if any(w in text for w in ("น่ากลัว","ปริศนา","หวาดกลัว","ลึกลับ")):return "tense"
    if text.startswith(("โอ้โห","ว้าว","ไม่น่าเชื่อ","นึกไม่ถึง")):return "surprised"
    if text.endswith(("?","？","ไหม","หรือเปล่า","หรือไม่","ได้อย่างไร")) or text.startswith(("สงสัย","ทำไม","เคยสงสัย")):return "curious"
    if any(w in text for w in ("ยินดี","ดีใจ","ดีมาก","สำเร็จแล้ว")):return "happy"
    if text.endswith("!"):return "excited"
    if text.startswith(("สรุป","ดังนั้น","นี่จึง","นี่คือ")):return "confident"
    role=scene.get("speaker","ผู้บรรยาย")
    tone=plan.get("speakerTones",{}).get(role,plan.get("voiceTone"))
    if index==len(plan["scenes"])-1 and len(plan["scenes"])>1:
        return "warm" if tone in ("story","warm","friendly") else "confident"
    return TONES.get(tone,"curious" if index==0 else "explain")

def score(plan):
    result=[]
    for i,scene in enumerate(plan["scenes"]):
        raw=scene.get("emotion") or plan.get("emotion") or "auto"
        label=str(raw).strip().lower()
        emotion=infer(plan,scene,i) if label=="auto" else ALIASES.get(label,label)
        if emotion not in PRESETS:
            raise ValueError(f"ตรวจ emotion ฉาก {i+1} เลือก auto หรือ "+", ".join(PRESETS))
        title,speed,pitch,vol,stability,gap=PRESETS[emotion]
        gap=float(scene.get("pause",gap))
        if not math.isfinite(gap) or not 0<=gap<=30:raise ValueError("ตรวจ pause ของฉาก "+str(i+1))
        result.append(dict(emotion=emotion,label=title,speed=speed,pitch=pitch,vol=vol,stability=stability,pause=gap))
    return result

def settings(provider,cue):
    if provider=="minimax":return {k:cue[k] for k in ("speed","pitch","vol")}
    if provider=="capcut":return {k:cue[k] for k in ("speed","pitch")}
    if provider=="elevenlabs":return {k:cue[k] for k in ("speed","stability")}
    raise ValueError("ไม่รู้จักผู้ให้บริการเสียง")

def signature(plan):
    content=[[s.get(k) for k in ("say","caption","speaker")] for s in plan["scenes"]]
    return hashlib.sha256(json.dumps([content,score(plan)],sort_keys=True).encode()).hexdigest()

def shape(pcm,cue,rate):
    # The demo and legacy engines do not expose the same prosody API.
    # Keep the source PCM untouched and change tempo with pitch preserved.
    if cue["speed"]==1 and cue["vol"]==1:return pcm
    fmt=["-f","s16le","-ar",str(rate),"-ac","1"]
    out=subprocess.run(["ffmpeg","-v","error",*fmt,"-i","pipe:0","-af",
        f"atempo={cue['speed']},volume={cue['vol']},alimiter=limit=0.97:level=false",
        *fmt,"pipe:1"],input=pcm,stdout=subprocess.PIPE,timeout=120,check=True)
    if not out.stdout:raise ValueError("ปรับจังหวะเสียงไม่สำเร็จ")
    return out.stdout

# Apply voice-direction tags ONLY to the synthesis copy sent to ElevenLabs.
TAGS = {
    "curious":"curious", "excited":"excited", "happy":"cheerful",
    "surprised":"surprised", "tense":"tense voice", "serious":"serious",
    "sad":"sad", "angry":"angry", "warm":"warmly", "calm":"calmly",
    "confident":"confidently", "explain":"clear, conversational voice",
}

def spoken(provider,text,cue):
    if provider!="elevenlabs":return text
    return "["+TAGS[cue["emotion"]]+"] "+text
