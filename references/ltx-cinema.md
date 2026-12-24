# การเจนช็อตพูดด้วย Cinema 10.1

ใช้สกิล yadeep-youtubeai-full รุ่น Cinema 10.1 ขึ้นไปที่ติดตั้งข้างกันสำหรับ LTX-2.5 Batch ทั้งหมด ถ้าขอเฉพาะบอร์ดให้จบที่บอร์ด ถ้าไม่มี Full ให้ทำแผนและช็อตในเครื่องต่อได้ เก็บส่วนที่รอเจนไว้ในฉบับตรวจ ดู [คู่มือ Full](https://github.com/chatchaiza222/yadeep-youtubeai-full/blob/main/SKILL.md) และ [ดาวน์โหลด Full กับ Drama](https://github.com/chatchaiza222/yadeep-youtubeai-full/releases/latest/download/Yadeep-Full-Drama-Cinema-10.1.zip)

## ก่อนเจน

- ใช้ภาพอ้างอิงใหม่แยกต่อช็อต ช็อตที่ส่งเจนต้องปลอดอักษร ซับ โลโก้และลายน้ำ ต้นทาง 720×1280 ขั้นต่ำ 640×1152 ที่ 24 fps เทกละ 8–10 วินาที เลือก Turbo กับคนพูดหรือแสดงสีหน้า Standard กับฉากสำคัญ และ Ultra เฉพาะภาพคั่นเงียบ
- ถอดเฉพาะช็อตเจนไปยัง STORY/board81.json พร้อม STORY/story.md ตาม [การวางบอร์ด](https://github.com/chatchaiza222/yadeep-youtubeai-full/blob/main/references/board81-th.md) ให้ take ตรงกับ ltxTake ในโปรเจกต์ ห้ามส่งไฟล์ไทม์ไลน์ของเครื่องมือตัดต่อเป็นบอร์ดโดยตรง ตรวจสิทธิ์และกฎ aroma-private-development ก่อนใช้งานที่เกี่ยวข้อง เก็บข้อมูลส่วนตัวนอกโปรเจกต์
- หนึ่งคนพูดต่อเทก ระบุ speaker, speakingVisible และ generate.text เป็นบทเสียงเท่านั้น ให้เห็นผู้พูดออกเสียงและเว้นวรรคตรงกับไกด์ คนฟังและคนในภาพตอนบรรยายนอกจอไม่ขยับปากตาม จัดแผนไกด์เสียงต้นฉบับกับแผนพากย์แยกกัน สร้างช็อตแบบออฟไลน์ด้วยแอนิเมชันตามปกติเมื่องานไม่ต้องใช้ LTX

จากรากสกิลใช้ python scripts/ltx.py plan STORY ตรวจในเครื่องและ python scripts/ltx.py board preview STORY ตรวจบอร์ดก่อนส่งจริง ใช้คำสั่งของ Full ต่อเมื่อมีสิทธิ์และผ่านการตรวจบอร์ดแล้วเท่านั้น เก็บใบรับเดิมเสมอ ไม่ส่งซ้ำเมื่อยังไม่ทราบสถานะ

## ขยับเฉพาะตำแหน่งเสียง

เทกพูดทุกเทกต้องพากย์ MiniMax ผ่าน Vibi เท่านั้น ตรวจสิทธิ์บริการเสียงแยกจากการเจนภาพ สร้างแผนเสียง PROJECT แยกจากผู้บรรยายและเสียงอื่น ระบุ ltxTake, speaker, emotion และ say ตรงกับบอร์ด ใช้หนึ่งเทกต่อ EDIT เก็บเสียงพากย์เต็มพร้อม timing.json ใน EDIT/audio สคริปต์ voice ด้านล่างกำหนด --provider minimax และ --ltx-native ให้เอง

~~~text
python scripts/ltx.py voice PROJECT --show-plan
python scripts/ltx.py voice PROJECT --final --allow-voice
python scripts/ltx.py scan EDIT/source.mp4 EDIT/audio/timing.json --scene 1
python scripts/ltx.py propose EDIT/source.mp4 EDIT/audio/timing.json EDIT/positions.json --scene 1
~~~

ฟังไกด์และ MiniMax เทียบกัน แก้ตำแหน่งเริ่มของแต่ละวลีใน positions.json ตามที่วัดจริง แบ่งได้เฉพาะช่วงเงียบ บันทึกจุดต้น ท้าย และกลางวลียาว ดู [คู่มือรายวลี](https://github.com/chatchaiza222/yadeep-youtubeai-full/blob/main/references/phrase-dub-th.md) ห้ามตัดคำ ปรับความเร็ว ดัดเสียงหรือแก้ภาพปาก

~~~text
python scripts/ltx.py render EDIT/source.mp4 EDIT/audio/timing.json EDIT/positions.json EDIT/pass01
python scripts/ltx.py verify EDIT/source.mp4 EDIT/audio/timing.json EDIT/pass01/lock.json
~~~

ตรวจภาพทุกเฟรมกับต้นฉบับและเสียง PCM ดูและฟัง dub.mov ที่ 1× สังเกตการปิดปากที่ ป บ ม การเปิดสระ การพักหายใจ และคำสุดท้าย ถ้าปากหรือเสียงคลาดให้หยุดส่ง แก้เฉพาะตำแหน่งหรือพากย์วลีที่มีปัญหาใหม่ ใช้ผลตรวจจริงใน EDIT/edit.json ตาม [คู่มือการตรวจ](https://github.com/chatchaiza222/yadeep-youtubeai-full/blob/main/references/native-th.md) แล้วรัน

~~~text
python scripts/ltx.py check STORY EDIT --video EDIT/pass01/dub.mov
~~~

วางเฉพาะเทกที่ตรวจแล้วและแทร็กเสียงที่ตรงกัน ปิดเสียงไกด์เดิม ห้ามส่งมาสเตอร์ต้นฉบับพร้อมเสียงไกด์เป็นฉบับพากย์ เก็บมาสเตอร์ MOV ไว้ครบ ใช้เสียงแยกสำหรับกิจกรรมของตัวละครการ์ตูนในเครื่อง อย่าวาดปากใหม่ทับเทกคนจริง การตรวจไฟล์ไม่สามารถยืนยันรูปปากแทนการดูจริงได้
