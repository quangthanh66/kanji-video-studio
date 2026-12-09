# Google Flow (Veo) Prompts — Day 12 3D POV: "Happy Ramen?" (`辛` vs `幸`)

Mở **Google Flow** → chọn chế độ **Frames to Video (Image-to-Video)**, tỉ lệ **9:16 (Portrait)**, nạp lần lượt 3 ảnh đã có sẵn trong `assets/pov3d/ramen_spicy/` và dán đúng prompt bên dưới.
Tải 3 video về lưu đúng tên `shot1.mp4`, `shot2.mp4`, `shot3.mp4` vào cùng thư mục `assets/pov3d/ramen_spicy/`.

---

## Shot 1 — `assets/pov3d/ramen_spicy/shot1.jpg` → lưu thành `shot1.mp4`
**Prompt (copy-paste vào Google Flow):**
```text
3D Pixar animation, locked steady camera with very subtle handheld breathing. The cute yellow chick in a cracked eggshell with a red backpack bounces excitedly, blinks, and eagerly points its little wing at the glowing red button. The first-person human finger smoothly moves forward and presses the glowing red button down, making it flash brighter. Warm Tokyo ramen shop background with gentle steam rising from bowls behind the counter. Keep the red button completely blank with NO text, NO letters, NO kanji, NO subtitles.
```

---

## Shot 2 — `assets/pov3d/ramen_spicy/shot2.jpg` → lưu thành `shot2.mp4`
**Prompt (copy-paste vào Google Flow):**
```text
3D Pixar animation, steady first-person POV at the ramen counter. The polite Japanese ramen chef behind the counter gives a calm slight bow and gentle smile while thick hot steam curls upward from the fiery red spicy ramen bowl in the foreground. Beside the bowl, the cute yellow chick in a cracked eggshell with a red backpack panics dramatically—shaking its head fast, flapping both wings up to its head, blinking wide-eyed in total shock with cartoon sweat drops flying. Warm cinematic lighting, NO text, NO letters, NO subtitles anywhere.
```

---

## Shot 3 — `assets/pov3d/ramen_spicy/shot3.jpg` → lưu thành `shot3.mp4`
**Prompt (copy-paste vào Google Flow):**
```text
3D Pixar animation, steady close-up shot. The cute yellow chick in a cracked eggshell with a red backpack blinks slowly with a funny unimpressed deadpan stare, raises one eyebrow higher, slightly shakes its head, and taps its little pointing wing upward toward the empty warm wooden ceiling space. Warm lanterns softly flicker in the blurred ramen shop background. Keep the upper half completely clean with NO text, NO letters, NO subtitles anywhere.
```

---

## Chạy ghép hoàn chỉnh bằng Python (tự gắn chữ Kanji `辛 / 幸` sắc nét + thoại 3 nhân vật + Foley):
```powershell
cd C:\Users\Windows\Downloads\kanji-video-studio
.\.venv\Scripts\python.exe engine_pov3d.py scripts\day12_pov3d_ramen.json
```
Video hoàn chỉnh sẽ xuất ra tại `output\day12_pov3d_happy_ramen.mp4` kèm ảnh bìa `output\day12_pov3d_happy_ramen_cover.png`.
