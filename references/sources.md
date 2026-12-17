# ต้นทางทรัพยากรในสกิล

- [DoorlessAI Explainer Video](https://github.com/doorlessai/explainer-video/tree/87e202fa6ffae90bac864def87792cfb425f0c62) โดย Crazy Mei ใช้ runtime โครงสไตล์ คู่มือ และเดโมสำหรับสร้างฉากใน `assets/engine` ตาม [MIT License](../assets/engine/LICENSE) รหัสใน styles.json ตรงกับเว็บตัวอย่างยาดีฟทั้ง 132 แบบ
- [Three.js 0.170.0](https://github.com/mrdoob/three.js/tree/r170) เก็บโมดูลที่ใช้ใน `assets/engine/vendor/three` พร้อม [ใบอนุญาต](../assets/engine/vendor/three/LICENSE) ตรวจค่าความสมบูรณ์จาก package-lock ของต้นทาง
- [Google Fonts ภาษาไทย](https://fonts.google.com/?subset=thai) ชุดที่ระบุ subset thai ในแค็ตตาล็อกขณะจัดทำ ดึงไฟล์จาก [google/fonts](https://github.com/google/fonts/tree/214da10a99e5a6d390cb7465c4bd217f4d3f41ce) รวม 34 ตระกูล 259 ไฟล์ TTF ใช้น้ำหนักในไฟล์แปรผันได้เมื่อตระกูลนั้นรองรับ เก็บ OFL.txt ประจำตระกูลและไฟล์เครื่องหมายการค้าของ Google Sans ไว้ด้วย ตรวจไฟล์ น้ำหนัก และค่า SHA-256 ได้ที่ [manifest.json](../assets/fonts/manifest.json)
- [คลังตัวอย่างเสียง](../assets/voices/index.html) เก็บตัวอย่างจากรายการเสียงไทยและเสียงมาตรฐานของ Vibi สำหรับเลือกเสียง ไม่ดึงคลังเสียงโคลนหรือประวัติส่วนตัว ใช้เสียงตามสิทธิ์ของผู้ให้บริการและบัญชีผู้ใช้ ตัวอย่างเป็นไฟล์ฟังล่วงหน้า ไม่มีโมเดลเสียง คีย์ หรือเครดิตแนบมา
- เดโมไทยใช้ [TTS API](https://tts-api.netlify.app/) ภาษาไทย ความเร็ว 1.3 เท่า ตัวอย่างในคลังเป็นคำว่า “สวัสดีครับ” ดู [วิธีใช้และคำแจ้งเสียงเดโม](voice-th.md)
- งานเดิมที่ขอเปรมวดีใช้ [edge-tts](https://pypi.org/project/edge-tts/7.4.2/) เวอร์ชัน 7.4.2 จาก PyPI ไฟล์ wheel ดั้งเดิมพร้อมใบอนุญาตอยู่ใน `assets/wheels` ดู [ซอร์สโค้ด](https://github.com/rany2/edge-tts/tree/7.4.2) ใช้บริการออนไลน์ของ Microsoft เสียงเปรมวดี

## เพลงและเสียงประกอบ

- ดัชนีค้นหาออฟไลน์มาจาก lemo-audio-library ใน audio-system-skills-2026-12-17.zip ของผู้ใช้ ตัดลิงก์ส่วนตัวและพาธออก ยึดแนวทางคิวเสียงจาก sound-design.md และการลดระดับเสียงจาก hyperframes-audio ระบบมิกซ์ใช้ NumPy กับ FFmpeg แพ็กนี้ไม่บรรจุต้นฉบับเสียงที่ต้องมีสิทธิ์เฉพาะ
- [ทะเบียนชุดเสียง](../assets/sound/bank.json) มีเพลงและเสียงสังเคราะห์ที่ทำขึ้นสำหรับสกิล 12 รายการ อีก 4 รายการเป็นเสียง CC0 ของ rubberduck จาก [80 CC0 RPG SFX](https://opengameart.org/content/80-cc0-rpg-sfx) และ [75 CC0 Breaking Falling Hit SFX](https://opengameart.org/content/75-cc0-breaking-falling-hit-sfx) ตามข้อมูลต้นทางในคลัง
- การอ้างอิงเสียงจากคลังและการตรวจสิทธิ์ ดู [คู่มือมิกซ์](sound-th.md)
