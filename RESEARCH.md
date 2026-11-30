# Nghiên cứu — Camera AI trông trẻ em và người già

> Ngày nghiên cứu: 2026-12-01
> Mục tiêu: phần mềm Windows chạy local trên laptop i5-6440HQ (CPU only, không dựa vào GPU GeForce 940M), trông trẻ em và người già — phát hiện té ngã, ra khỏi vùng an toàn, không cử động lâu, gửi cảnh báo Telegram.
> Trạng thái app hiện tại (đọc từ `camera_ai_core.py`): YOLOv8n phát hiện người bằng bounding box, té ngã = tỉ lệ rộng/cao > 1,0 liên tục ≥ 3 giây; vùng an toàn mặc định (0.15, 0.20, 0.85, 0.95), ra ngoài ≥ 5 giây; không cử động = tâm người di chuyển < 25 px liên tục ≥ 30 giây (test) / 300 giây (dùng thật); cảnh báo gửi 3 lần, cách nhau 10 giây, lặp lại mỗi 5 phút nếu còn nguy hiểm, có nút xác nhận (ack) trên Telegram để dừng. Bản v3 đang được xây dựng thêm: MediaPipe Pose (góc thân vai–hông, ngưỡng nằm ~60°), bỏ phiếu 3/5 frame, tracking theo tâm (nhảy > 150 px coi là người khác, mất dấu ≤ 15 frame vẫn giữ đồng hồ), YOLO chỉ chạy mỗi 3 frame, ghi video clip 10 giây, lịch sử cảnh báo `alerts/history.json`.
> Tài liệu này **chỉ nghiên cứu, không sửa code**. Mọi con số độ chính xác dưới đây là kết quả báo cáo trên tập dữ liệu của tác giả gốc — không phải kết quả đo trên camera nhà người dùng, và không được dùng để quảng cáo "chính xác 99%".

---

## Tóm tắt nhanh (đọc 2 phút)

1. **Hướng đúng đã được nghiên cứu xác nhận:** kết hợp YOLO (tìm người) + MediaPipe Pose (phân tích tư thế) là kiến trúc chuẩn 2025–2026 cho phát hiện té ngã chạy CPU. Chỉ dùng tỉ lệ box (như bản v1/v2 của chúng ta) là cách yếu nhất, dễ báo nhầm khi cúi, ngồi, nằm xem TV.
2. **Bài toán khó nhất không phải "phát hiện té ngã", mà là "không báo nhầm".** Một repo mã nguồn mở chạy CPU đạt recall 93,3% nhưng precision chỉ 80%, tỉ lệ báo nhầm 23,3% trên tập URFD. Ngưỡng thời gian (giữ tư thế nằm 2–3 giây), bỏ phiếu nhiều frame, và phân biệt "nằm chủ động" (nằm giường/ghế) với "té ngã" (thay đổi tư thế đột ngột + nằm yên sau đó) là 3 thứ quyết định app có dùng được thật hay không.
3. **Rủi ro pháp lý lớn nhất:** Ultralytics YOLO là **AGPL-3.0**. Bán app đóng mã nguồn mà vẫn dùng thư viện/model Ultralytics thì hoặc phải mở mã nguồn toàn bộ app, hoặc mua Enterprise License (giá không công khai, phải hỏi báo giá). MediaPipe / MoveNet / YAMNet là Apache-2.0 — an toàn hơn cho thương mại. Xem §5.
4. **Tập dữ liệu nên dùng để kiểm chứng đầu tiên là URFD (70 clip, ~5 GB) và GMDCSA-24 (160 clip, ~2 GB)** — nhỏ, đúng bài toán té ngã RGB, tải được. NTU RGB+D (57k–114k mẫu, 10–77 GB) quá lớn và chỉ dùng cho nghiên cứu, lại cấm dùng thương mại.
5. **Âm thanh là tính năng P1 đáng giá nhất sau v3:** phát hiện tiếng khóc trẻ em / tiếng kêu cứu bằng YAMNet (Apache-2.0, chạy CPU, model INT8 chỉ ~110 KB–4 MB). Không cần GPU, không cần train lại.

---

## 1. Phát hiện té ngã cho người già: phương pháp tốt nhất (2023–2026)

### 1.1 So sánh: box vs pose vs pose + thời gian

| Phương pháp | Ưu điểm | Nhược điểm | Phù hợp với chúng ta? |
|---|---|---|---|
| **Tỉ lệ box** (rộng/cao > 1,0) — bản v1/v2 | Rất nhẹ, chỉ cần YOLO | Báo nhầm nhiều: cúi nhặt đồ, ngồi xổm, nằm xem TV, chỉ thấy đầu; không phân biệt được "nằm" và "té" | Chỉ làm tín hiệu phụ, không dùng một mình |
| **Pose 33 điểm (MediaPipe / BlazePose)** | Biết góc thân, vị trí đầu–vai–hông–chân; phân biệt đứng / ngồi / nằm tốt hơn hẳn | Đơn người là chính (mặc định 1 người), cần crop người trước; chậm hơn box-only | **Nên làm tín hiệu chính (v3 đang làm)** |
| **Pose 17 điểm (YOLOv8n-pose, MoveNet)** | YOLO-pose phát hiện nhiều người trong 1 lần chạy; MoveNet Lightning rất nhanh | YOLO-pose AGPL-3.0; MoveNet chỉ 2D, ít điểm hơn BlazePose | YOLO-pose: cân nhắc nếu cần nhiều người; MoveNet: phương án dự phòng nhẹ |
| **Pose + chuỗi thời gian** (tốc độ rơi, rồi nằm yên) | Giảm báo nhầm mạnh nhất: té = *thay đổi đột ngột* (tâm người tụt nhanh trong ~0,5–1 giây) + *nằm yên sau đó* | Phức tạp hơn, cần lưu lịch sử tư thế vài giây | **P0 sau v3: thêm "vận tốc rơi"** |
| **Skeleton image + CNN nhẹ** (ShuffleNetV2 + Deformable) | Trên Le2i đạt 98,95% (báo cáo của tác giả) | Cần train, cần dữ liệu, nặng hơn rule-based; con số trên tập lab, không phải nhà thật | Nghiên cứu dài hạn, không phải P0 |

### 1.2 Bằng chứng từ nghiên cứu và repo thực tế

- **YOLOv8 + MediaPipe + cảnh báo Twilio (2025, MethodsX, open access):** kết hợp YOLOv8 tìm người + MediaPipe phân tích tư thế + tỉ lệ box + phân loại hoạt động, báo cáo **96,06% accuracy, 100% recall** trên dữ liệu của họ. Đây đúng là kiến trúc v3 của chúng ta đang theo.
  - Nguồn: https://pmc.ncbi.nlm.nih.gov/articles/PMC12475850/
- **Repo mã nguồn mở `real-time-fall-detection` (MIT, CPU-only, YOLOv8n + ByteTrack + MediaPipe Pose Landmarker, 33 điểm):** đánh giá trên **URFD (30 clip té + 30 clip sinh hoạt thường ngày)**: Sensitivity 93,33%, Precision 80,00%, F1 86,15%, Accuracy 85,00%, Specificity 76,67%, **tỉ lệ báo nhầm 23,33%**, tốc độ 25–30 FPS trên laptop CPU thường. Con số này trung thực và rất đáng học: ngay cả hệ tốt vẫn báo nhầm gần 1/4 trường hợp sinh hoạt thường ngày. Repo này là tài liệu tham khảo tốt nhất cho chúng ta (kiến trúc, ByteTrack, per-person state).
  - Nguồn: https://github.com/nabyendu-the-noob/real-time-fall-detection/blob/HEAD/README.md
- **YOLOv8 cải tiến + MediaPipe (2026, Engineering Letters):** thêm GAM attention, đầu P2 cho vật nhỏ, loss WIoU; module tư thế dùng góc thân + tỉ lệ box + độ phân tán landmark theo chiều dọc + tỉ lệ chiều cao trọng tâm. Trên Le2i: mAP50 91,5%; ở mức hệ thống, Macro F1 và balanced accuracy tăng 13,7 và 12,1 điểm % so với baseline YOLOv8–MediaPipe chưa cải tiến.
  - Nguồn: https://www.engineeringletters.com/issues_v34/issue_11/EL_34_11_15.pdf
- **Rule-based bằng pose không gian–thời gian (2026, JAEEE):** chỉ dùng luật trên keypoint (không học sâu), ngưỡng xác định bằng thực nghiệm trên video sinh hoạt + té ngã mô phỏng: phát hiện té ngã **sensitivity 91%, specificity ≥ 97,7%**; phát hiện không cử động (sau té hoặc độc lập) **sensitivity 93,9%, specificity 100%**. Chứng minh rule-based làm tử tế vẫn rất mạnh — và phù hợp với laptop yếu hơn là train model lớn.
  - Nguồn: http://jaeee-en.uniwersytetradom.pl/wp-content/uploads/sites/25/2026/10/4_Jakub_KORZENIEWSKI_Jacek_JAKUBOWSKI_JAEEE_Vol_8_No_3_2026.pdf
- **Tổng quan (review, arXiv 2022, cập nhật tới nay vẫn đúng về dataset):** liệt kê các tập benchmark — Le2i FDD (222 video), URFD (70 video), SDUFall (1.800 video), UP-Fall (1.122 video), FPDS (2.062 ảnh). Cảnh báo chung của review: độ chính xác cao trên tập lab không đảm bảo ngoài đời thật.
  - Nguồn: https://arxiv.org/pdf/2207.10952
- **Skeleton + ShuffleNetV2 (2024):** trên 4 tập URFD / UP-Fall / Le2i / NTU RGB+D 60 đạt 98,95–100% (báo cáo của tác giả). Đọc với thái độ hoài nghi: các tập này nhỏ và diễn viên đều là người trẻ khỏe giả vờ ngã — người già thật ngã khác hẳn.
  - Nguồn: https://mail.tuncayuzun.com/AKAD_PDF/Advancing%20Fall%20Detection%20Utilizing%20Skeletal%20Joint%20Image%20Representation%20and%20Deformable%20Layers.pdf
- **Té ngã trong ánh sáng yếu (2023):** YOLOv7 + DeepSORT + tăng cường sáng (Retinex) đạt 94,5% trên Le2i/URFD. Gợi ý cho chúng ta: ban đêm / phòng tối là điểm yếu — cần chế độ "ánh sáng yếu" (tăng sáng frame trước khi detect) hoặc khuyên dùng đèn ngủ / camera hồng ngoại.
  - Nguồn: https://opus.lib.uts.edu.au/bitstream/10453/168346/3/electronics-12-01259-v2.pdf

### 1.3 Ngưỡng thời gian các nghiên cứu dùng — đối chiếu với app của chúng ta

| Tham số | App hiện tại | Nghiên cứu / thực tế khuyên dùng |
|---|---|---|
| Giữ tư thế nằm mới báo té | 3,0 giây | 2–3 giây là chuẩn chung; < 2 giây báo nhầm nhiều, > 5 giây chậm cứu |
| Ra khỏi vùng an toàn | 5,0 giây | 5 giây hợp lý cho trẻ em (trèo ra nhanh); với người già đi lại chậm có thể 10 giây |
| Không cử động | 30 giây (test) / 300 giây = 5 phút (thật) | 5–10 phút cho "không cử động đáng ngờ" khi tỉnh; riêng sau té ngã ("long lying" — nằm yên không tự dậy được) thì **1–2 phút đã phải báo mức cao nhất**, vì nằm lâu sau té làm tăng tử vong |
| Góc thân nằm | ~60° (v3) | 45–60° là vùng thường dùng; nên hiệu chỉnh theo camera (camera đặt cao nhìn xuống làm góc bị bóp) |
| Bỏ phiếu / làm mượt | 3/5 frame (v3) | Đúng hướng; các hệ tốt dùng cửa sổ 0,5–1 giây |
| Báo lại nếu còn nguy hiểm | 5 phút / đợt 3 lần | Hợp lý; nghiên cứu về ứng cứu 3 cấp (gia đình → bác sĩ cộng đồng → tình nguyện viên gần nhất) gợi ý leo thang: lần 1 nhắn Telegram, nếu sau 5 phút không ai xác nhận thì nhắn thêm người thứ hai / gọi điện |

**Kết luận §1:** v3 (box + pose + bỏ phiếu + tracking) đã đi đúng hướng được nghiên cứu xác nhận. Bước tiếp theo có tác động lớn nhất là thêm **"vận tốc rơi"** (tâm người tụt nhanh) và **"nằm yên sau té"** (long-lying 60–120 giây = báo khẩn), chứ không phải đổi model lớn hơn.

---

## 2. Giám sát trẻ em (child monitoring)

### 2.1 Các nguy hiểm cần phát hiện — theo thứ tự ưu tiên

1. **Trèo ra khỏi cũi / giường** — nguy hiểm nhất với trẻ 1–3 tuổi. Phát hiện bằng: tâm người vượt qua đường biên cũi (vùng polygon), hoặc tư thế "chân vắt qua thành cũi". Đây chính là bài toán "safe zone" của chúng ta, nhưng với trẻ em thì vùng phải là **polygon vẽ theo thành cũi**, không phải hình chữ nhật.
2. **Không có người lớn khi trẻ thức** — quy tắc của AI Baby Monitor: "trẻ thức mà không thấy người lớn trong khung hình → báo".
3. **Vật che mặt / chăn gối gần mặt trẻ** — khó, cần model chuyên biệt; các hệ thương mại (Nanit, CuboAi) làm bằng model riêng. Với app của chúng ta: **không nên hứa tính năng này** ở giai đoạn hiện tại.
4. **Trẻ rời khỏi phòng / ra cửa** — safe zone như hiện tại đã xử lý được.
5. **Khóc** — xem §6 (âm thanh). Đây là tín hiệu đáng tin cậy nhất cho trẻ sơ sinh, vì trẻ sơ sinh gần như không di chuyển đủ để camera phát hiện.
6. **Ngủ mà không cử động quá lâu / thở** — **cấm làm tính năng "theo dõi hơi thở"**: các repo mã nguồn mở đều cảnh báo rõ đây không phải thiết bị y tế, đo chuyển động pixel chứ không đo hô hấp thật, sẽ báo nhầm và bỏ sót. Xem §2.3.

### 2.2 Open source đáng tham khảo

- **AI Baby Monitor (zeenolife/ai-baby-monitor):** chạy local hoàn toàn, webcam/RTSP → Redis → Qwen2.5-VL (vision-language model) đọc quy tắc bằng ngôn ngữ tự nhiên ("trẻ không được trèo ra khỏi cũi", "phải có người lớn nếu trẻ thức"), chỉ beep 1 tiếng khi vi phạm. Ưu: quy tắc viết bằng tiếng Việt/Anh thường, không cần train. Nhược: cần GPU (chạy ~1 fps trên GPU tiêu dùng), **không chạy được trên i5-6440HQ CPU** — chỉ tham khảo ý tưởng "quy tắc bằng ngôn ngữ thường" và "chỉ báo khi vi phạm, còn không thì im lặng".
  - Nguồn: https://www.blog.brightcoding.dev/2025/08/08/ai-watches-your-baby-s-crib-and-beeps-for-safety-rules
  - Nguồn (DeepWiki): https://deepwiki.com/zeenolife/ai-baby-monitor
- **baby-breath-ha (MIT):** đo chuyển động ngực/bụng từ camera RTSP, tích hợp Home Assistant. **Giá trị lớn nhất của repo này là phần cảnh báo**: tác giả viết rất rõ — đây là project sở thích đo chuyển động pixel, không phải thiết bị y tế, chưa từng kiểm chứng lâm sàng, sẽ bỏ sót và báo nhầm, không bao giờ được dùng làm cách giám sát chính cho trẻ sơ sinh. Chúng ta nên copy tinh thần cảnh báo này vào DISCLAIMER.md của mình.
  - Nguồn: https://github.com/aitjcize/baby-breath-ha
- **NuzzleCam (MIT, iOS):** biến 2 iPhone thành baby monitor, không qua cloud, mã hóa trực tiếp giữa 2 máy, có phát hiện tiếng khóc bằng bộ phân loại âm thanh có sẵn của iOS, báo khi mất kết nối / hết pin. Ý tưởng đáng học: **báo lỗi hệ thống** (mất camera, mất mạng) cũng quan trọng như báo nguy hiểm — vì camera tắt mà không ai biết thì nguy hiểm hơn.
  - Nguồn: https://guillim.github.io/products/nuzzlecam
- **IBUKI (radar 60 GHz, JPHACKS 2026):** dùng radar đo chuyển động ngực vài mm + 2 CNN nhỏ trên vi điều khiển. Chứng minh hướng "không dùng camera" cho trẻ sơ sinh là có thật, nhưng cần phần cứng chuyên dụng — ngoài phạm vi app Windows hiện tại, chỉ ghi nhận để biết.
  - Nguồn: https://community.infineon.com/t5/forums/forumtopicprintpage/board-id/psocedge/message-id/645/print-single-message/false/page/1

### 2.3 Riêng tư và an toàn với trẻ em — bắt buộc

- Video trẻ em là dữ liệu nhạy cảm nhất. App của chúng ta đã đúng khi xử lý local, chỉ gửi ảnh cảnh báo qua Telegram của chính người dùng. **Không bao giờ** đưa video trẻ em lên cloud / server của nhà phát triển.
- Chỉ lắp camera khi có sự đồng ý của người giám hộ. Tuân thủ Luật Bảo vệ dữ liệu cá nhân Việt Nam (Nghị định 13/2023/NĐ-CP).
- **Không quảng cáo tính năng y tế** (theo dõi thở, SIDS, nhịp tim). Không dùng từ "đảm bảo an toàn", "phát hiện 100%".
- Ảnh/video cảnh báo lưu local phải có nút xóa, và tự xóa sau N ngày (đề xuất 7–30 ngày, cho người dùng chọn).

---

## 3. Giám sát người già (elderly monitoring)

### 3.1 Các tình huống ngoài té ngã

| Tình huống | Cách phát hiện bằng camera | Mức ưu tiên |
|---|---|---|
| **Nằm lâu sau té (long lying)** | Té ngã + sau đó không cử động 60–120 giây → báo khẩn (cao hơn báo té thường) | P0 |
| **Không cử động khi đang tỉnh** | Không cử động 5–10 phút ở phòng khách/bếp (không phải phòng ngủ ban đêm) | Đã có (v1) |
| **Đi lang thang / ra khỏi nhà ban đêm (wandering)** | Ra khỏi vùng an toàn vào khung giờ đêm (ví dụ 22h–5h) → báo ngay, không chờ 5 giây | P1 |
| **Dậy ban đêm đi vệ sinh rồi không quay lại** | Rời giường ban đêm + không thấy quay lại sau 15–30 phút | P1 (cần 2 vùng: giường + cửa) |
| **Ngồi/xem TV quá lâu không đổi tư thế** | Không cử động 30–60 phút ở ghế → nhắc nhẹ (không phải báo khẩn) | P2 |
| **Hành vi bất thường theo ngày** | So với thói quen: hôm nay không vào bếp cả ngày, ở 1 phòng cả ngày → cảnh báo nhẹ cuối ngày | P2 (cần lưu lịch sử nhiều ngày) |
| **Ngã trong phòng tắm** | Camera thường không lắp trong phòng tắm (riêng tư) — **không hứa tính năng này**; thay bằng cảm biến cửa / nút bấm khẩn | Không làm |

### 3.2 Bằng chứng nghiên cứu

- **Rule-based pose (JAEEE 2026, §1.2):** không cử động sau té hoặc độc lập: sensitivity 93,9%, specificity 100% — tức là phát hiện "không cử động" bằng pose làm tốt hơn phát hiện "té" bằng pose. Đây là điểm mạnh của app chúng ta: đừng chỉ tập trung vào té, hãy làm tốt "không cử động".
  - Nguồn: http://jaeee-en.uniwersytetradom.pl/wp-content/uploads/sites/25/2026/10/4_Jakub_KORZENIEWSKI_Jacek_JAKUBOWSKI_JAEEE_Vol_8_No_3_2026.pdf
- **Kiến trúc edge-cloud + ứng cứu 3 cấp (arXiv 2025/2026):** mô hình đánh giá rủi ro 4 chiều (xác suất té, chỉ số sức khỏe, hành vi, bất thường cảm biến), độ trễ cảnh báo < 3 giây, 3 cấp leo thang (người nhà → bác sĩ cộng đồng → tình nguyện viên gần nhất). Đạt 91% nhận diện hoạt động, F1 84% phát hiện bất thường trên CASAS / MIMIC-III / SisFall. Ý tưởng leo thang 3 cấp rất đáng đưa vào app: hiện tại chúng ta chỉ nhắn 1 chat Telegram; nên cho phép **2 chat ID** (người nhà 1, người nhà 2) và leo thang nếu không ai xác nhận sau 5 phút.
  - Nguồn: https://arxiv.org/pdf/2604.14154
- **Mô hình hành vi theo vị trí (Berkeley, PIR):** học thói quen di chuyển giữa các phòng (bếp, phòng tắm, phòng ngủ...), phát hiện bất thường khi một ngày không vào bếp/phòng tắm hoặc ở 1 phòng cả ngày. Đây là hướng P2 "hành vi bất thường theo ngày" — nhưng cần cảm biến nhiều phòng hoặc nhiều camera, không làm được với 1 webcam.
  - Nguồn: http://people.eecs.berkeley.edu/~sastry/pubs/OldSastryALL/EklundTowards2007.pdf
- **Phát hiện không cử động trong nhà (Monash):** mô hình thống kê phát hiện "khoảng không hoạt động dài bất thường" theo từng vùng trong nhà, đánh giá trên 2 dataset đời thật. Lưu ý quan trọng của họ: người già thấy camera là xâm phạm — app cần chế độ "chỉ phân tích tư thế, không lưu video thường xuyên", và chỉ lưu clip khi có cảnh báo (v3 đã làm đúng hướng này).
  - Nguồn: https://www.academia.edu/24858450/Towards_detecting_inactivity_using_an_in_home_monitoring_system
- Thống kê nền: khoảng 35–40% người trên 65 tuổi khỏe mạnh bị ngã ít nhất 1 lần/năm; trên 80 tuổi tỉ lệ gần 50% (JAEEE 2026). Đây là lý do thị trường có thật — nhưng cũng là lý do không được quảng cáo quá đà.

---

## 4. So sánh model pose nhẹ chạy CPU (quyết định cho laptop i5-6440HQ)

| Model | Điểm keypoint | Người | Giấy phép | Ghi chú cho chúng ta |
|---|---|---|---|---|
| **MediaPipe Pose / BlazePose** | 33 (+ 3D world landmarks, mét) | 1 người là chính (Tasks API có `num_poses` nhưng mặc định 1) | **Apache-2.0** (framework + model) | **Lựa chọn chính hiện tại (v3).** 33 điểm gồm mặt/tay/chân, có 3D — tốt cho góc thân, góc gối. Nhược: chậm hơn MoveNet trên một số máy |
| **MoveNet Lightning / Thunder** | 17 (COCO) | 1 người | **Apache-2.0** | Lightning = tốc độ, Thunder = chính xác. Nhanh nhất trên CPU yếu; chỉ 2D. Phương án dự phòng nếu MediaPipe chậm trên i5 |
| **YOLOv8n-pose / YOLO26n-pose** | 17 (COCO) | Nhiều người, 1 lần chạy | **AGPL-3.0** (xem §5) | Tốt nhất cho nhiều người; YOLO26n-pose ~57,2 mAP, ~40 ms trên CPU ONNX (số của Ultralytics). Nhưng AGPL là vấn đề thương mại |
| **OpenPose** | 25 / 18 / 15 tùy bản | Nhiều người | Non-commercial (nghiên cứu) | Nặng, cần GPU — **loại** |
| **RTMPose** | 17 | Nhiều người | Apache-2.0 (MMPose) | Chính xác cao (AP 0,912 trong 1 so sánh 2024–2025, hơn YOLOv8n-pose 0,874 và MediaPipe 0,861), tốc độ trung bình — đáng thử ở P1 nếu MediaPipe chưa đủ |

Nguồn so sánh: https://aifitnessapi.com/motion/pose-estimation-models-compared
Nguồn so sánh chi tiết (YOLOv8n-pose AP 0,874; MediaPipe Pose AP 0,861; RTMPose cao nhất): https://link.springer.com/article/10.1007/s44163-026-02594-1
Nguồn: YOLOv8-Pose + LSTM đạt R² 0,819, MediaPipe + BlazePose nhanh hơn nhiều (37,5 FPS so với 8,3 FPS trong 1 thử nghiệm) nhưng tỉ lệ nhận diện tư thế thành công thấp hơn — https://cs231n.stanford.edu/2025/papers/text_file_840580056-You_Only_Dive_Once__Real_Time_Pose_Scoring_in_Competitive_Diving.pdf

**Khuyến nghị cho app:**
- Giữ **MediaPipe Pose làm mặc định** (Apache-2.0, 33 điểm, 3D) — đúng v3.
- Thêm **công tắc "chế độ nhẹ"**: nếu FPS < 10 thì tự giảm (pose mỗi 2 frame, hoặc chuyển MoveNet Lightning). Đo FPS thật trên i5-6440HQ rồi mới chốt.
- **Đừng chạy YOLO detect + MediaPipe pose trên toàn khung hình cùng lúc** — luôn crop quanh box người rồi mới chạy pose (repo MIT §1.2 làm đúng như vậy, và v3 nên kiểm tra lại điểm này).
- Xuất model sang **ONNX Runtime** (xem §5) là cách tăng tốc CPU rẻ nhất, không cần đổi model.

---

## 5. Open source / thư viện đáng tái sử dụng — và giấy phép (quan trọng cho bán hàng)

### 5.1 Bảng thư viện

| Thư viện / dự án | Giấy phép | Dùng cho | Lưu ý thương mại |
|---|---|---|---|
| MediaPipe (Google) | Apache-2.0 | Pose 33 điểm, tay, mặt | **An toàn cho app đóng.** Dùng thoải mái |
| MoveNet (TensorFlow) | Apache-2.0 | Pose 17 điểm, nhẹ | An toàn; kiểm tra lại license của bản MultiPose |
| OpenCV | Apache-2.0 (3-clause BSD cho phần lớn) | Đọc camera, vẽ, ghi video | An toàn |
| ONNX Runtime | MIT | Chạy model ONNX nhanh trên CPU Intel (OpenVINO provider) | An toàn; tăng tốc 1,5–2× so với PyTorch, INT8 còn nhanh hơn |
| OpenVINO (Intel) | Apache-2.0 | Tăng tốc model trên CPU Intel (đúng chip i5 của khách hàng) | An toàn; tăng tốc 2–3× trên CPU Intel, hỗ trợ INT8 |
| YAMNet (Google) | Apache-2.0 | Phát hiện tiếng khóc / âm thanh (521 lớp AudioSet) | An toàn |
| ByteTrack | MIT | Tracking nhiều người (gán ID ổn định) | An toàn; repo MIT §1.2 dùng ByteTrack |
| **Ultralytics YOLO (v8 / v11 / v26)** | **AGPL-3.0** | Detect người, pose | **RỦI RO LỚN NHẤT — xem §5.2** |
| Frigate (NVR) | MIT | Tham khảo kiến trúc: motion trước → detect sau, zone polygon, substream 640×480 để detect + main stream để ghi | Chỉ tham khảo kiến trúc; Frigate chạy Docker/Linux, không phải app Windows Tkinter |
| crywatch | (xem repo) | Phát hiện tiếng khóc bằng YAMNet trên CPU, không GPU | Tham khảo pipeline âm thanh |
| ai-baby-monitor | (xem repo) | Quy tắc bằng ngôn ngữ thường | Chỉ tham khảo ý tưởng, cần GPU |
| PyTorch (CPU) | BSD-3 | Chạy YOLO hiện tại | An toàn, nhưng nặng (~200 MB+ khi đóng gói .exe); ONNX Runtime nhẹ hơn nhiều |

Nguồn giấy phép YOLO: https://www.ultralytics.com/ — "Free use, including experimentation, requires releasing your entire project's source code under AGPL-3.0… For closed-source deployment, request an Ultralytics Enterprise License."
Nguồn phân tích: https://www.robolabs.ai/ar/resources/blog/prototype-to-production-deploying-cv-models — bảng: YOLO (Ultralytics) AGPL-3.0, thương mại đóng mã nguồn: Không (trừ khi mua Enterprise License).
Nguồn YOLO26 nhanh hơn YOLO11n ~43% trên CPU, NMS-free, nhưng vẫn AGPL-3.0: https://www.francisokafor.com/tools/ultralytics-yolo26
Nguồn Frigate (kiến trúc motion-first, zone, detect 640×480 @ 5 FPS): https://medium.com/@muteebhussain1310/frigate-and-home-assistant-how-local-ai-camera-detection-works-8801f3380013 ; https://www.binarytechlabs.com/frigate-home-assistant/ ; https://www.amireslampanah.com/tutorials/frigate-nvr-ai-detection.html ; https://www.selfhostedguides.com/frigate-nvr-security-cameras/

### 5.2 Cảnh báo AGPL-3.0 — đọc kỹ trước khi bán

- Ultralytics YOLO (v5/v8/v11/v26, cả code lẫn model huấn luyện bằng stack của họ) mặc định là **AGPL-3.0**. Điều khoản "network clause": nếu phần mềm dùng AGPL mà người khác truy cập được qua mạng thì phải công khai toàn bộ mã nguồn.
- Bán app Windows đóng mã nguồn mà bên trong có `ultralytics` + `yolov8n.pt` thì có 2 lựa chọn hợp pháp: **(a)** mở mã nguồn toàn bộ app theo AGPL-3.0, hoặc **(b)** mua Ultralytics Enterprise License (giá không công khai, phải liên hệ báo giá; Roboflow cũng là bên được ủy quyền cấp phép thương mại).
- **Lộ trình an toàn nhất cho thương mại (khuyến nghị):** giữ YOLO cho bản prototype/demo; trước khi bán chính thức, chuyển sang 1 trong 2 hướng:
  1. Mua Enterprise License (nếu vẫn muốn YOLO), hoặc
  2. Thay detector bằng model Apache-2.0/MIT: ví dụ **MediaPipe Object Detection / EfficientDet-Lite** (chạy bằng TFLite, Apache-2.0), hoặc **RTMPose + RTMDet** (Apache-2.0), hoặc **ONNX model COCO đã huấn luyện sẵn với giấy phép permissive** — cần kiểm tra license từng checkpoint trước khi dùng.
- **Không copy code GPL/AGPL vào app thương mại** nếu không có ý định mở mã nguồn. MIT/Apache-2.0/BSD thì được, nhưng vẫn phải giữ lại file LICENSE và ghi công tác giả.
- Lưu ý: `yolov8n.pt` hiện đang bị track trên GitHub của chúng ta dù `.gitignore` có `*.pt` (đã ghi trong MEMORY). Cần `git rm --cached yolov8n.pt` — model 6,3 MB không nên nằm trong repo, vừa nặng vừa dính license.

### 5.3 Kiến trúc đáng học từ Frigate (MIT)

Frigate là NVR mã nguồn mở chạy local, kiến trúc rất đáng học dù không copy code:
- **Motion trước, AI sau:** chỉ đưa vùng có chuyển động cho model AI → tiết kiệm CPU rất nhiều. App chúng ta có thể học: nếu không có chuyển động gì trong 1 giây thì bỏ qua YOLO frame đó.
- **2 luồng:** substream 640×480 @ 5 FPS để detect, main stream để ghi hình. Chúng ta đã làm gần đúng (detect 640, clip 15 FPS).
- **Zone là polygon** (tọa độ tương đối 0–1), không phải hình chữ nhật. Đây là cải tiến P1 cho safe zone: vẽ polygon theo mép giường/cũi/cửa.
- **Bộ lọc theo object:** `min_score`, `threshold` riêng cho person. Chúng ta nên cho người dùng chỉnh confidence trong Settings.

---

## 6. Âm thanh: phát hiện tiếng khóc / kêu cứu

| Phương án | Model / kích thước | Giấy phép | Ưu / nhược |
|---|---|---|---|
| **YAMNet (Google)** | MobileNetV1, 521 lớp AudioSet, ~4 MB bản INT8 | Apache-2.0 | **Khuyến nghị.** Chạy CPU, không cần train. Lớp 19 = "Crying, sobbing", lớp 20 = "Baby cry, infant cry". Repo crywatch chạy YAMNet trên CPU, không GPU, phân biệt khóc thật với TV/máy hút bụi/nói chuyện |
| **YAMNet distill INT8 (110 KB)** | DS-CNN 80.713 tham số, học từ YAMNet | (dựa trên YAMNet Apache-2.0) | Nhỏ nhất, chạy được cả trên vi điều khiển. Trên tập test AudioSet: recall khóc 94%, precision 63% ở ngưỡng tốt nhất (~0,05 — lưu ý ngưỡng thấp bất thường vì softmax của YAMNet bị phân tán, **không dùng ngưỡng 0,5 mặc định**) |
| **YAMNet + CNN nhỏ (2025)** | YAMNet embedding + CNN, chạy Raspberry Pi 4B | (bài báo open access CC BY-NC-ND) | 95,2% accuracy, F1 0,93, ROC-AUC 0,96 trên 9.000 clip; inference < 0,8 giây. Chứng minh pipeline này chạy tốt trên phần cứng yếu |
| **Whisper (OpenAI)** | Nhận diện giọng nói → từ khóa kêu cứu ("cứu", "giúp", "mẹ ơi") | MIT (code) / model có điều khoản riêng | Mạnh nhưng nặng, cần GPU hoặc chờ lâu; chỉ nên làm P2, và chỉ cho người già biết nói, không cho trẻ sơ sinh |
| **Chỉ đo độ ồn (volume)** | Không cần model | — | **Không nên.** TV, máy hút bụi, nói chuyện đều ồn — báo nhầm liên tục. Phải phân loại âm thanh, không đo độ to |

Nguồn: https://huggingface.co/chayuto/yamnet-cry-distill-int8
Nguồn: https://github.com/drjc1001/crywatch/blob/HEAD/README.md
Nguồn: https://huggingface.co/chayuto/yamnet-mel-int8-tflm
Nguồn: https://www.researchgate.net/publication/397549408_Lightweight_Deep_Learning_System_for_Infant-Cry_Recognition_with_Real-Time_Notification_in_Resource-Constrained_Environments

**Thiết kế đề xuất cho app (P1):**
- Đọc mic của laptop/webcam (hoặc mic rời đặt gần cũi/giường), lấy mẫu 16 kHz mono, chạy YAMNet mỗi 1 giây (patch 0,96 giây).
- Chỉ báo khi điểm khóc > ngưỡng hiệu chỉnh (~0,05–0,10, phải tự đo trên nhà thật) **liên tục 3–5 giây** (khóc 1 tiếng ngắn có thể là ho).
- Kết hợp với camera: khóc + không thấy người lớn trong khung hình = báo khẩn; khóc + có người lớn = chỉ ghi log.
- **Cảnh báo riêng tư:** mic ghi âm liên tục trong phòng ngủ là nhạy cảm — phải nói rõ trong app: âm thanh chỉ phân loại local, không ghi file, không gửi đi; cho người dùng tắt mic bất cứ lúc nào.

---

## 7. Dataset để kiểm chứng (test/validate) — tải về và chạy thử

| Dataset | Nội dung | Kích thước | Giấy phép / điều kiện | Link (chỉ dùng link đã xác minh) | Dùng cho |
|---|---|---|---|---|---|
| **URFD (UR Fall Detection)** | 70 video (30 té + 40 sinh hoạt), RGB + Depth, 2 camera | ~5,38 GB | Nghiên cứu, cần trích dẫn | http://fenix.ur.edu.pl/~mkepski/ds/uf.html (link gốc trong GMDCSA-24; nếu lỗi thì tìm "URFD Kwolek Kepski") | **Ưu tiên 1: đo accuracy/precision/recall của app** |
| **GMDCSA-24** | 160 video (81 té + 79 sinh hoạt, gồm ngủ, nhặt đồ, chống đẩy — các trường hợp dễ báo nhầm), 4 người, webcam laptop HP i5 | ~1,95 GB | CC BY 4.0 (qua Zenodo DOI 10.5281/zenodo.13354453) | https://pmc.ncbi.nlm.nih.gov/articles/PMC11416611/ (bài mô tả dataset, có link Zenodo/GitHub trong đó) | **Ưu tiên 1: đo tỉ lệ báo nhầm** — dataset này cố tình chứa các hoạt động dễ nhầm với té ngã |
| **Le2i FDD** | 222 video (143 té + 79 sinh hoạt), 9 người, 1 camera RGB | ~17,44 GB | Nghiên cứu | https://www.kaggle.com/datasets/tuyenldvn/falldataset-imvia (bản Kaggle được liệt kê trong GMDCSA-24) | Ưu tiên 2 (nặng, tải lâu) |
| **UP-Fall Detection** | 1.122 video (510 té + 612 sinh hoạt), 17 người, RGB + wearable + ambient | ~850 GB | Nghiên cứu | https://sites.google.com/up.edu.mx/har-up/ (trang chính thức, link trong GMDCSA-24) | Chỉ khi cần nghiên cứu sâu — quá nặng cho laptop này |
| **SDUFall** | 1.800 video, depth, 10 người | — | Nghiên cứu | (link trong review arXiv §1.2) | Tham khảo |
| **NTU RGB+D 60 / 120** | 56.880 / 114.480 mẫu, 60/120 lớp hành động (có lớp "falling"), RGB + Depth + IR + skeleton 3D | Skeleton 10,3 GB; đã xử lý ~77 GB | **Chỉ nghiên cứu, dùng thương mại cần xin phép** | https://huggingface.co/datasets/chenjushua/NTU/tree/main ; https://www.kaggle.com/datasets/bharghavkv02/ntu-rgb-60 | **Không dùng để train model thương mại.** Chỉ tham khảo skeleton |
| **SisFall** | Cảm biến đeo (gia tốc + con quay), 38 người, 15 loại té + 19 sinh hoạt | ~719 MB (bản Kaggle Enhanced) | CC BY 4.0 (bản mirror Hugging Face) | https://huggingface.co/datasets/abys7315/Sisfall_Dataset ; https://www.kaggle.com/datasets/nvnikhil0001/sisfall-enhanced | Chỉ dùng nếu sau này làm vòng đeo tay — không phải camera |
| **AudioSet (cho YAMNet)** | Âm thanh YouTube, 521 lớp (có lớp khóc trẻ em) | Rất lớn | CC BY (tùy clip) | YAMNet đã train sẵn, không cần tải AudioSet | Chỉ cần model YAMNet, không cần dataset |

Nguồn bảng dataset (Le2i 17,44 GB, URFD 5,38 GB, UP-Fall 850 GB, GMDCSA-24 1,95 GB): https://pmc.ncbi.nlm.nih.gov/articles/PMC11416611/
Nguồn NTU (chỉ nghiên cứu, dùng thương mại cần phép): https://simuletic.com/guides/video-datasets-for-computer-vision

**Quy trình kiểm chứng đề xuất (làm trong 1 buổi):**
1. Tải **GMDCSA-24 (~2 GB)** — nhỏ nhất mà vẫn có các ca dễ báo nhầm.
2. Chạy app (chế độ đọc file video, chưa có thì thêm `--video` vào `main.py`) trên 160 clip, ghi lại: té thật mà không báo (miss), sinh hoạt thường mà báo nhầm (false alarm).
3. Tính 4 số: Sensitivity (bắt được bao nhiêu % té thật), Specificity (đúng bao nhiêu % sinh hoạt thường), Precision, và **tỉ lệ báo nhầm** — đây là số quan trọng nhất với người dùng gia đình.
4. Mục tiêu thực tế cho bản thương mại v1: Sensitivity ≥ 90%, tỉ lệ báo nhầm ≤ 10% trên GMDCSA-24. Repo MIT §1.2 hiện tại là 93,3% / 23,3% — tức là chúng ta cần tốt hơn họ về báo nhầm thì mới bán được.
5. **Không bao giờ** chỉ báo cáo accuracy tổng (vì té ít, sinh hoạt nhiều — accuracy 95% vẫn có thể là bỏ sót hết té thật).

---

## 8. Top 5 tính năng nên thêm sau v3 (xếp theo tác động)

| # | Tính năng | Vì sao tác động lớn | Độ khó |
|---|---|---|---|
| 1 | **"Nằm lâu sau té" (long lying) = báo khẩn riêng** — té + nằm yên 60–120 giây → nhắn thêm người thứ 2, đổi tiêu đề "KHẨN" | Té mà tự dậy được thì ít nguy hiểm; té mà nằm yên mới là ca tử vong. Đây là thứ phân biệt app "có ích thật" với app "demo" | Dễ — chỉ thêm logic thời gian trên DetectorState đã có |
| 2 | **Phát hiện tiếng khóc / kêu cứu bằng YAMNet** (§6) | Trẻ sơ sinh không di chuyển đủ để camera phát hiện; người già ngã ở góc khuất camera vẫn kêu được. Mở rộng thị trường sang trẻ sơ sinh | Trung bình — thêm mic + YAMNet (Apache-2.0, CPU) |
| 3 | **Vùng an toàn dạng polygon + chế độ ban đêm** — vẽ polygon theo cũi/giường/cửa; khung giờ đêm (22h–5h) ra khỏi vùng thì báo ngay | Safe zone hình chữ nhật hiện tại không ôm được cũi/giường thật; ban đêm là lúc nguy hiểm nhất mà camera lại tối nhất | Trung bình — vẽ polygon đã có trong v3 (kéo chuột); thêm giờ đêm + tăng sáng frame |
| 4 | **Leo thang cảnh báo 2 người** — Telegram chat 2; nếu sau 5 phút không ai bấm "Đã nhận" thì nhắn người thứ 2 | 1 người có thể đang ngủ / hết pin / không thấy điện thoại. Nghiên cứu ứng cứu 3 cấp (§3.2) chứng minh leo thang là chuẩn | Dễ — thêm 1 chat ID + logic leo thang vào AlertManager |
| 5 | **Chế độ "chỉ pose, không lưu video" + tự xóa clip cũ** — mặc định chỉ lưu clip khi có cảnh báo, tự xóa sau 7 ngày | Người già/trẻ em + camera trong nhà = lo ngại riêng tư lớn nhất khi bán hàng. Đây là tính năng bán hàng, không phải tính năng kỹ thuật | Dễ — đã có clip khi cảnh báo ở v3; thêm nút xóa + tự xóa |

## 9. Top 5 cải tiến độ chính xác (xếp theo tác động)

| # | Cải tiến | Vì sao |
|---|---|---|
| 1 | **Thêm "vận tốc rơi": tâm người tụt nhanh (> X px trong 0,5–1 giây) rồi nằm yên** | Phân biệt "té" (đột ngột) với "nằm xuống chủ động" (từ từ). Đây là tín hiệu mạnh nhất mà app hiện chưa có |
| 2 | **"Vùng nằm hợp lệ": nằm trên giường/ghế (vùng đã đánh dấu) thì không báo té, chỉ báo "không cử động" sau 5–10 phút** | Nguồn báo nhầm lớn nhất: người nằm xem TV / ngủ trưa. Cho người dùng vẽ "vùng giường" 1 lần là giảm báo nhầm rõ rệt |
| 3 | **Hiệu chỉnh theo camera: đo góc thân theo tỉ lệ khung hình, không dùng góc tuyệt đối** | Camera đặt cao nhìn xuống làm góc thân bị bóp → ngưỡng 60° có thể sai. Cần 1 bước "hiệu chỉnh 10 giây": người dùng đứng thẳng trước camera, app tự đo góc đứng làm chuẩn |
| 4 | **Kiểm chứng trên GMDCSA-24 + URFD và công bố 4 số (Sensitivity/Specificity/Precision/tỉ lệ báo nhầm)** | Không đo thì không biết mình đang ở đâu; repo MIT đo được 93,3%/23,3% — chúng ta cần biết mình hơn hay kém họ |
| 5 | **Chuyển inference sang ONNX Runtime (+ OpenVINO trên CPU Intel)** | Tăng tốc 1,5–3×, giảm độ trễ → chạy được pose mỗi frame thay vì mỗi 3 frame → bỏ phiếu chính xác hơn. Đồng thời là bước chuẩn bị để thay YOLO AGPL bằng model permissive (§5.2) |

## 10. Những điều KHÔNG nên làm

1. **Không quảng cáo "chính xác 99–100%", "đảm bảo an toàn", "thiết bị y tế".** Các con số 96–100% trong bài báo là trên tập lab với diễn viên trẻ giả vờ ngã. Người già thật ngã khác hẳn. Quảng cáo như vậy vừa sai sự thật vừa chịu trách nhiệm pháp lý khi có tai nạn.
2. **Không làm tính năng theo dõi hơi thở / nhịp tim / SIDS cho trẻ sơ sinh.** Các repo mã nguồn mở đều cảnh báo: đo chuyển động pixel, không phải sinh lý thật, sẽ bỏ sót và báo nhầm, không có kiểm chứng lâm sàng.
3. **Không gửi video lên cloud / server riêng.** Xử lý local là lợi thế bán hàng lớn nhất (riêng tư). Chỉ gửi ảnh + text cảnh báo qua Telegram của chính người dùng.
4. **Không copy code GPL/AGPL vào app đóng mà không mở mã nguồn** — xem §5.2. Đặc biệt là Ultralytics YOLO.
5. **Không train model trên video trẻ em / người già thật mà không có sự đồng ý rõ ràng** và không ẩn danh hóa. Dùng dataset công khai đã có (§7) thay vì tự quay.
6. **Không để app im lặng khi camera/mic hỏng.** Mất camera mà không báo thì nguy hiểm hơn báo nhầm. Phải có cảnh báo "mất tín hiệu camera" (NuzzleCam làm tốt điểm này).
7. **Không dùng 1 ngưỡng chung cho mọi nhà.** Ánh sáng, góc camera, chiều cao trần, vị trí giường — mỗi nhà khác nhau. Phải có bước hiệu chỉnh 1 phút khi lắp đặt và cho người dùng chỉnh ngưỡng trong Settings.
8. **Không lưu ảnh/video cảnh báo vô thời hạn.** Tự xóa sau 7–30 ngày, có nút xóa tay.

---

## 11. Lộ trình ưu tiên (Roadmap)

### P0 — Làm ngay sau v3 (1–2 tuần, quyết định app có dùng được thật không)
- [ ] Thêm "vận tốc rơi" + "nằm lâu sau té 60–120 giây = báo khẩn" (§8.1, §9.1)
- [ ] Thêm "vùng giường" — nằm trong vùng này thì không báo té (§9.2)
- [ ] Chạy kiểm chứng trên GMDCSA-24 (160 clip) + URFD (70 clip), ghi 4 số Sensitivity/Specificity/Precision/tỉ lệ báo nhầm vào TEST_REPORT (§7)
- [ ] `git rm --cached yolov8n.pt` — gỡ model khỏi repo GitHub
- [ ] Cảnh báo "mất tín hiệu camera" (§10.6)

### P1 — Làm tiếp theo (2–4 tuần, mở rộng thị trường)
- [ ] Phát hiện tiếng khóc / kêu cứu bằng YAMNet (CPU, Apache-2.0) (§6, §8.2)
- [ ] Vùng an toàn polygon + chế độ ban đêm (giờ đêm báo ngay + tăng sáng) (§8.3)
- [ ] Leo thang cảnh báo 2 người Telegram (§8.4)
- [ ] Chuyển inference sang ONNX Runtime (+ OpenVINO) để tăng FPS (§9.5)
- [ ] Bước hiệu chỉnh camera 1 phút khi lắp đặt (§9.3, §10.7)

### P2 — Dài hạn (1–3 tháng, trước khi bán rộng)
- [ ] Hành vi bất thường theo ngày (không vào bếp cả ngày, ở 1 phòng cả ngày) — cần lưu lịch sử nhiều ngày
- [ ] Thử RTMPose (Apache-2.0) thay MediaPipe nếu cần chính xác hơn; đánh giá lại license YOLO và quyết định mua Enterprise License hay thay detector permissive (§5.2)
- [ ] Hỗ trợ IP camera RTSP (nhiều phòng) — học kiến trúc Frigate (motion-first, substream detect)
- [ ] Nhận diện giọng nói kêu cứu bằng Whisper (chỉ cho người già, không cho trẻ sơ sinh)
- [ ] Đóng gói .exe + trình cài đặt + trang bán hàng + điều khoản (đã có BUILD_WINDOWS.md, DISCLAIMER.md — cần rà lại theo §10)

---

## 12. Bảng nguồn (tất cả link đã xác minh qua tìm kiếm ngày 2026-12-01)

| # | Nguồn | Dùng cho |
|---|---|---|
| 1 | https://pmc.ncbi.nlm.nih.gov/articles/PMC12475850/ | YOLOv8 + MediaPipe, 96,06% accuracy, 100% recall (2025) |
| 2 | https://github.com/nabyendu-the-noob/real-time-fall-detection/blob/HEAD/README.md | Repo MIT, CPU-only, URFD 93,33%/80%, báo nhầm 23,33% |
| 3 | https://www.engineeringletters.com/issues_v34/issue_11/EL_34_11_15.pdf | YOLOv8 cải tiến + MediaPipe, Le2i mAP50 91,5% (2026) |
| 4 | https://arxiv.org/pdf/2207.10952 | Review fall detection + bảng dataset (Le2i/URFD/UP-Fall) |
| 5 | https://pmc.ncbi.nlm.nih.gov/articles/PMC11416611/ | Dataset GMDCSA-24 (160 clip, 1,95 GB) + bảng kích thước dataset |
| 6 | https://mail.tuncayuzun.com/AKAD_PDF/Advancing%20Fall%20Detection%20Utilizing%20Skeletal%20Joint%20Image%20Representation%20and%20Deformable%20Layers.pdf | Skeleton + ShuffleNetV2, 98,95–100% trên 4 tập |
| 7 | https://opus.lib.uts.edu.au/bitstream/10453/168346/3/electronics-12-01259-v2.pdf | Té ngã ánh sáng yếu, YOLOv7 + DeepSORT, 94,5% |
| 8 | http://jaeee-en.uniwersytetradom.pl/wp-content/uploads/sites/25/2026/10/4_Jakub_KORZENIEWSKI_Jacek_JAKUBOWSKI_JAEEE_Vol_8_No_3_2026.pdf | Rule-based pose, té 91%/≥97,7%, không cử động 93,9%/100% |
| 9 | https://arxiv.org/pdf/2604.14154 | Edge-cloud, ứng cứu 3 cấp, độ trễ < 3 giây |
| 10 | https://www.blog.brightcoding.dev/2025/08/08/ai-watches-your-baby-s-crib-and-beeps-for-safety-rules | AI Baby Monitor (VLM, quy tắc ngôn ngữ thường) |
| 11 | https://deepwiki.com/zeenolife/ai-baby-monitor | AI Baby Monitor — kiến trúc |
| 12 | https://github.com/aitjcize/baby-breath-ha | Baby respiration monitor (MIT) + cảnh báo "không phải thiết bị y tế" |
| 13 | https://guillim.github.io/products/nuzzlecam | NuzzleCam (MIT) — cry detection, báo mất kết nối |
| 14 | https://aifitnessapi.com/motion/pose-estimation-models-compared | So sánh MediaPipe/MoveNet/YOLO-pose, license |
| 15 | https://link.springer.com/article/10.1007/s44163-026-02594-1 | So sánh AP: RTMPose 0,912, YOLOv8n-pose 0,874, MediaPipe 0,861 |
| 16 | https://cs231n.stanford.edu/2025/papers/text_file_840580056-You_Only_Dive_Once__Real_Time_Pose_Scoring_in_Competitive_Diving.pdf | YOLO-Pose vs MediaPipe: FPS và độ thành công |
| 17 | https://www.ultralytics.com/ | YOLO AGPL-3.0, Enterprise License |
| 18 | https://www.robolabs.ai/ar/resources/blog/prototype-to-production-deploying-cv-models | Bảng license model, ONNX/OpenVINO tăng tốc |
| 19 | https://www.francisokafor.com/tools/ultralytics-yolo26 | YOLO26 nhanh hơn YOLO11n ~43% CPU, vẫn AGPL-3.0 |
| 20 | https://medium.com/@muteebhussain1310/frigate-and-home-assistant-how-local-ai-camera-detection-works-8801f3380013 | Frigate: motion-first, zone, detect 640×480 @ 5 FPS |
| 21 | https://www.binarytechlabs.com/frigate-home-assistant/ | Frigate: detector Coral/OpenVINO/CPU |
| 22 | https://www.amireslampanah.com/tutorials/frigate-nvr-ai-detection.html | Frigate: zone polygon, 2 luồng detect/record |
| 23 | https://huggingface.co/chayuto/yamnet-cry-distill-int8 | YAMNet distill INT8 110 KB, recall khóc 94% |
| 24 | https://github.com/drjc1001/crywatch/blob/HEAD/README.md | Crywatch: YAMNet trên CPU, phân biệt khóc với TV |
| 25 | https://huggingface.co/chayuto/yamnet-mel-int8-tflm | YAMNet INT8 4 MB, Apache-2.0 |
| 26 | https://www.researchgate.net/publication/397549408_Lightweight_Deep_Learning_System_for_Infant-Cry_Recognition_with_Real-Time_Notification_in_Resource-Constrained_Environments | YAMNet + CNN, 95,2% accuracy, chạy Raspberry Pi 4B |
| 27 | https://huggingface.co/datasets/abys7315/Sisfall_Dataset | SisFall, CC BY 4.0 (cảm biến đeo) |
| 28 | https://huggingface.co/datasets/chenjushua/NTU/tree/main | NTU RGB+D 60, 10,2 GB (chỉ nghiên cứu) |
| 29 | https://simuletic.com/guides/video-datasets-for-computer-vision | NTU RGB+D: chỉ nghiên cứu, thương mại cần phép |
| 30 | https://pmc.ncbi.nlm.nih.gov/articles/PMC12473648/table/sensors-25-05678-t001/ | Bảng accuracy UP-Fall + Le2i 97,7% |

> Lưu ý về link: chỉ các URL trong bảng trên là đã xác minh qua kết quả tìm kiếm ngày 2026-12-01. Link gốc của URFD (`fenix.ur.edu.pl/~mkepski/ds/uf.html`) và trang UP-Fall (`sites.google.com/up.edu.mx/har-up/`) được trích từ bài mô tả dataset GMDCSA-24 — nên kiểm tra lại trước khi tải. Không tự đoán URL.
