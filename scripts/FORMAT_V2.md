# Format V2 — "Sai → Tua lại → Làm đúng" (đã duyệt, dùng từ Ep08)

Lập ngày 2026-12-12. Format này học theo cách kể chuyện của trang Facebook Japan Logic (67K người theo dõi, mỗi reel 65K–1,9 triệu lượt xem), theo yêu cầu của chủ kênh. Áp dụng từ Ep08. Ep01–07 giữ nguyên format cũ (`render_format: "ep3"`).

## Những gì học theo (là thể loại chung, không phải tác phẩm riêng của họ)
- Mở đầu **ngay trong lúc mắc lỗi**, NPC sốc nhìn mình, thẻ WRONG WAY đập xuống.
- **Tua lại**, rồi diễn lại cách làm đúng từng bước.
- **Không có giọng dẫn.** Chỉ có nhạc nền, hiệu ứng âm thanh, và NPC nói tiếng Nhật trong bong bóng thoại có dịch tiếng Anh.
- **Không có thẻ bài giảng.** Chữ chỉ nằm trên biển báo trong cảnh.
- Video dài **khoảng 45 giây**.
- Hook và caption theo công thức "POV: your first … in Japan, and you just …".

## Những gì giữ khác để không bị coi là sao chép
- **Hình ảnh:** nhân vật 3D Style 3 của KanjiCrack (`style3_char.js`), không dùng nét viền hoạt hình như họ.
- **Bản sắc Kanji:** ở mọi tập, **biển báo chữ Kanji là chìa khoá để sửa lỗi**. Khi diễn lại, camera luôn dừng ở biển, chữ sáng lên. Japan Logic không lấy chữ Kanji làm trọng tâm.
- **Chủ đề:** cùng mảng "lần đầu ở Nhật, phép lịch sự", nhưng **không làm lại tình huống nào họ đã làm** (vé ramen, wasabi sushi, gáo nước ở đền, đổ cả đĩa thịt yakiniku, udon tự phục vụ, đặt lại đĩa sushi băng chuyền, tắm trước khi vào onsen, khay tiền ở konbini, hàng hải quan, ghế Shinkansen, thang cuốn, đồn cảnh sát koban).
- Thẻ ĐÚNG/SAI, hiệu ứng tua và nhạc là của riêng mình.

## Dòng thời gian (khoảng 45 giây)
| Thời điểm | Phần | Nội dung |
|---|---|---|
| 0–4s | **SAI** | Khung đầu tiên đã là lúc đang mắc lỗi (tay POV đang làm). NPC và người xung quanh quay lại nhìn, sốc. Khoảng 1,5s: thẻ **WRONG WAY** + tiếng "bộp". NPC có thể kêu một câu ngắn trong bong bóng. |
| 4–6s | **TUA LẠI** | Hình chạy ngược về đầu, nhiễu sóng kiểu VHS, tiếng tua băng. |
| 6–36s | **LÀM ĐÚNG** | Đi lại từ đầu. Camera tiến tới **biển chữ Kanji** (trên biển có dòng phụ tiếng Anh nhỏ, ví dụ 土足厳禁 / NO SHOES BEYOND THIS POINT), chữ sáng lên khoảng 1s. Làm đúng từng bước. NPC nói 1–2 câu tiếng Nhật, có giọng Nanami/Keita, bong bóng có dịch tiếng Anh. |
| 36–45s | **KẾT** | NPC vui vẻ, cúi chào hoặc gật đầu. Thẻ **RIGHT WAY** hiện ra. Giữ khung hình đến hết video. |

Chữ trên màn hình trong suốt video chỉ có:
- nhãn nhỏ ở trên cùng: `POV: your first <nơi chốn> in Japan`
- thẻ WRONG WAY / RIGHT WAY
- bong bóng thoại tiếng Nhật kèm dòng tiếng Anh

## Âm thanh
- **Không có giọng dẫn Ava.** Thay đổi này đi ngược mục "Bilingual Voice Standard" trong AGENTS.md; sẽ cập nhật AGENTS.md sau khi duyệt.
- **Nhạc nền:** vòng lặp nhẹ nhàng, vui. Repo chưa có file nhạc, nên sẽ tự tạo bằng code (không dùng nhạc có bản quyền).
- **Hiệu ứng âm thanh:** bước chân, tiếng xì xào khi sốc, tiếng tua băng, tiếng "bộp" khi thẻ đập xuống, tiếng chuông khi làm đúng.
- **NPC:** giọng ja-JP-NanamiNeural / ja-JP-KeitaNeural.

## Caption (4 phần)
```
POV: your first <nơi chốn> in Japan, and you just <hậu quả>. <emoji>
<1 dòng: vì sao người Nhật làm vậy, có chữ Kanji + romaji + nghĩa>
<1 dòng: nên làm gì>
<câu hỏi dễ trả lời, hỏi về bản thân người xem> 👇
#japantravel #firsttimeinjapan #japantips #<chủ đề> #kanji
```
Vẫn theo luật cũ: tối đa 5 hashtag, không có link, tránh từ nhạy cảm, không bật nhãn nội dung AI.

## Bộ chủ đề mới Ep08–Ep17 (bản 2, chọn theo các mảng Japan Logic đang làm)
Nguồn tham khảo:
- **Japan Logic:** 22 reel, mạnh nhất là đồ ăn và quán xá, sau đó là đền chùa, onsen, giao thông.
- **Trang "Hamza Noman" (JCL):** bản sao của Japan Logic, 1K người theo dõi, 8 reel từ 922 đến 83K lượt xem. Reel tốt nhất là *wagyu chấm tương cà* (83K), tiếp theo là *KFC Giáng sinh bán hết* (52K, chủ đề theo mùa).
- **Bài học:** sao chép y nguyên chỉ được vài phần trăm lượt xem của bản gốc, nên phải khác ở góc nhìn. Lỗi càng "vô lý" ở bàn ăn càng nhiều view. Chủ đề theo mùa (Giáng sinh) ăn theo lúc mọi người đang quan tâm.

| Tập | Ngày đăng dự kiến | Mảng | Hook (nhãn POV + hậu quả) | Biển Kanji là chìa khoá | Câu hỏi cuối caption |
|---:|---|---|---|---|---|
| 08 | 13/12 | Ryokan | your first ryokan in Japan, and you just walked onto the tatami in shoes 😱 | **土足厳禁** (cấm đi giày) | Shoes off at home too, or only in Japan? |
| 09 | 14/12 | Đồ ăn | your first all-you-can-eat in Japan, and you just got charged for leftovers 🍖 | **食べ放題・お残しは別料金** (ăn thả ga, để thừa tính thêm tiền) | How many plates could you finish? |
| 10 | 15/12 | Đồ ăn | your first sushi bar in Japan, and you just ordered the ¥¥¥ fish 🍣💸 | **時価** (giá theo thời giá, không ghi giá) | Would you order something with no price? |
| 11 | 16/12 | Giao thông | your first rush hour train in Japan, and you just boarded the wrong car 😳 | **女性専用車** (toa dành riêng cho nữ) | Do trains in your country have this? |
| 12 | 17/12 | Giao thông | your first taxi in Japan, and you just grabbed the door handle 🚕 | **自動ドア** (cửa tự động) | Did you know taxi doors open by themselves? |
| 13 | 18/12 | Đồ ăn / phố | your first food street in Japan, and you just walked off eating 🍡 | **食べ歩き禁止** (cấm vừa đi vừa ăn) | What's the first street snack you'd buy? |
| 14 | 19/12 | Onsen | your first onsen in Japan, and you just got stopped at the front desk ♨️ | **刺青お断り** → **貸切風呂** (từ chối hình xăm → bể tắm riêng) | Tattoo or no tattoo, would you still go? |
| 15 | 20/12 | Chùa | your first temple in Japan, and you just photographed the Buddha 📸 | **撮影禁止** (cấm chụp ảnh) | Would you have spotted the sign? |
| 16 | 21/12 | Đồ ăn, theo mùa | your first Christmas in Japan, and the cakes are all gone on the 24th 🎂 | **予約受付終了** (đã hết nhận đặt trước) | Christmas cake or fried chicken? |
| 17 | 22/12 | Đền | your first shrine in Japan, and you just pulled the worst fortune 😨 | **大凶** → **結び所** (quẻ xấu nhất → chỗ buộc quẻ) | What did you get: 大吉 or 大凶? |

> 2026-12-15: Ep11 swapped with Ep17 (女性専用車 first): closest to Ep03, the only Facebook burst. Ep11 is also Facebook experiment 1/3: upload directly to the Page with the short `caption_fb`, not a cross-post.

Không làm lại tình huống nào của Japan Logic hay Hamza Noman: không wagyu tương cà, không KFC, không yukata mặc sai, không capsule hotel, không giao lộ Shibuya, không hươu Nara. Ep16 dùng bánh kem Giáng sinh và tiệm bánh không tên thương hiệu, không nhắc KFC hay bất kỳ hãng nào.

Chuyển vào backlog:
- お通し (izakaya)
- 路上喫煙禁止 (thuốc lá, dễ nhạy cảm)
- 優先席
- 可燃/不燃
- 終電/始発
- 流す/呼出
- 特急/各停
- 指定/自由 (Japan Logic vừa làm)

Lưu ý thực tế:
- **時価:** đúng là tiệm sushi ghi 時価 cho hải sản theo mùa. Caption chỉ nói "can be very expensive", không bịa con số.
- **お残し:** nhiều quán 食べ放題 ghi "お残しは別途料金" trên menu.
- **大凶:** quẻ xấu thường được buộc lên giá ở chỗ buộc quẻ (おみくじ結び所) để "để lại" vận xui ở đền.
- **予約受付終了:** bánh kem Giáng sinh ở Nhật thường phải đặt trước, gần ngày 24 thì hết nhận đặt.
- **Ep17 toa nữ:** chỉ cho thấy biển báo hồng và nhân viên ga lịch sự hướng sang toa khác, không có cảnh nhạy cảm.

## Việc kỹ thuật cần làm sau khi duyệt
1. Thêm `render_format: "v2"` trong `render_pov3d.py`:
   - timeline cố định khoảng 45s lấy từ các mốc trong JSON
   - không có lời dẫn; QA dựa vào câu thoại NPC cuối cùng
   - hiệu ứng tua lại (cảnh chạy ngược + nhiễu VHS)
   - nhãn POV nhỏ ở trên cùng
   - bong bóng thoại kèm dòng tiếng Anh
   - thẻ ĐÚNG/SAI
   - nhạc nền và SFX mới
2. Cảnh HTML v2: `renderAt(t)` gồm 3 đoạn (sai / làm đúng / kết), biển Kanji có hàm `highlight`.
3. Viết lại `scripts/ep08`..`ep17` theo bảng trên; chuyển các file cũ không dùng vào `scripts/backlog/`.
4. Cập nhật AGENTS.md (bỏ giọng dẫn với format v2), SERIES_30_PLAN.md và HANDOFF.md.
