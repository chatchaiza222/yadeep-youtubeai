"""Thai typography recommendations, local to the bundled font collection."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = json.loads((ROOT/"references/typography.json").read_text(encoding="utf-8-sig"))
PRESETS = {p["id"]:p for p in GUIDE["presets"]}
BY_STYLE = {s:p["id"] for p in PRESETS.values() for s in p["styles"]}
FAMILIES = {f["name"]:f for f in GUIDE["families"]}
FACES = {f["name"]:f["files"] for f in json.loads(
    (ROOT/"assets/fonts/manifest.json").read_text(encoding="utf-8-sig"))["families"]}

def family_name(value):
    if not isinstance(value,str):
        raise ValueError("กรุณาระบุชื่อฟอนต์")
    for name in FACES:
        if name.casefold() == value.strip().casefold():
            return name
    raise ValueError("ไม่พบฟอนต์ "+value+" ลองดูรายชื่อด้วยคำสั่ง fonts")

def valid_weight(name, value):
    if not isinstance(value,int) or isinstance(value,bool):
        raise ValueError("น้ำหนักฟอนต์ต้องเป็นจำนวนเต็ม")
    choices=[]
    for face in FACES[name]:
        if face["style"]!="normal":continue
        bounds=list(map(int,face["weight"].split()))
        if min(bounds)<=value<=max(bounds):return value
        choices.append("–".join(map(str,bounds)))
    raise ValueError(f"{name} ไม่มีน้ำหนัก {value} เลือกได้จาก {', '.join(choices)}")

def resolve(style, preset=None, font=None, font_weight=None, subtitle=None, subtitle_weight=None):
    key=preset or BY_STYLE.get(style)
    if key not in PRESETS:
        raise ValueError("เลือกชุดฟอนต์จาก "+", ".join(PRESETS))
    p=PRESETS[key]
    title=family_name(p["font"] if font is None else font)
    sub=family_name(p["subtitleFont"] if subtitle is None else subtitle)
    if font_weight is None:
        font_weight=p["fontWeight"] if title==p["font"] else FAMILIES[title]["weight"]
    if subtitle_weight is None:
        subtitle_weight=p["subtitleWeight"] if sub==p["subtitleFont"] else FAMILIES[sub]["weight"]
    return dict(fontPreset=key,font=title,fontWeight=valid_weight(title,font_weight),
                subtitleFont=sub,subtitleWeight=valid_weight(sub,subtitle_weight))

def apply_plan(data):
    # Existing single-font projects retain their original typeface for both roles.
    legacy="font" in data and not any(k in data for k in ("fontPreset","subtitleFont","subtitleWeight","fontWeight"))
    single=data.get("font") if legacy else None
    tw=sw=None
    if legacy:
        name=family_name(single)
        ranges=[list(map(int,f["weight"].split())) for f in FACES[name] if f["style"]=="normal"]
        def closest(target):
            return min((max(r[0],min(r[-1],target)) for r in ranges),key=lambda w:abs(w-target))
        tw,sw=closest(700),closest(600)
    data.update(resolve(data["style"],data.get("fontPreset"),data.get("font"),data.get("fontWeight",tw),
                        data.get("subtitleFont",single),data.get("subtitleWeight",sw)))
    return data

def pair_label(pair):
    return (f"หัวข้อ {pair['font']} {pair['fontWeight']}  ·  "
            f"ซับ {pair['subtitleFont']} {pair['subtitleWeight']}")

def show(query="",style=None):
    if style:
        pair=resolve(style)
        group=PRESETS[pair["fontPreset"]]
        print(style,group["label"],"("+group["id"]+")")
        print(pair_label(pair))
        print(group["reason"])
        return
    needle=query.strip().casefold()
    found=False
    for key,p in PRESETS.items():
        if not needle or any(needle in p[k].casefold() for k in ("id","label","font","subtitleFont","reason")):
            print(key,"·",p["label"],"·",pair_label(p))
            if needle:print("  "+p["reason"])
            found=True
    previous=None
    for name,f in FAMILIES.items():
        if needle and not any(needle in v.casefold() for v in (name,f["group"],f["use"],f["tip"])):continue
        if previous!=f["group"]:
            previous=f["group"]
            print("\n"+previous)
        print(f"  {name} {f['weight']} · {f['use']}")
        if needle:print("  "+f["tip"])
        found=True
    if not found:print("ไม่พบคำนี้ ลองค้น การ์ตูน ซับ เทคโนโลยี หรือระบุ --style ตามด้วยรหัสสไตล์")
    print("\nลองพิมพ์ข้อความจริงใน",ROOT/"assets/fonts/guide.html")
