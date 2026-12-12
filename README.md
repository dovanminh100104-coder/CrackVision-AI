# AI CrackVision Pro: Concrete Surface Crack Detection & Semantic Segmentation System
# Hệ Thống Phân Đoạn & Giám Sát Vết Nứt Bề Mặt Bê Tông Thời Gian Thực

[![Python Version](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-blue?logo=python)](https://www.python.org/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.0+-EE4C2C?logo=pytorch)](https://pytorch.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![JavaScript](https://img.shields.io/badge/JavaScript-ES6+-F7DF1E?logo=javascript&logoColor=black)](https://developer.mozilla.org/en-US/docs/Web/JavaScript)
[![HTML5](https://img.shields.io/badge/HTML5-E34F26?logo=html5&logoColor=white)](https://developer.mozilla.org/en-US/docs/Web/HTML)
[![CSS3](https://img.shields.io/badge/CSS3-1572B6?logo=css3&logoColor=white)](https://developer.mozilla.org/en-US/docs/Web/CSS)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![GitHub Release](https://img.shields.io/github/v/release/dovanminh100104-coder/CrackVision-AI?color=brightgreen)](https://github.com/dovanminh100104-coder/CrackVision-AI/releases)

---

## 📌 Giới thiệu tổng quan (Overview)

**AI CrackVision Pro** là hệ thống nghiên cứu đánh giá đồng chuẩn và ứng dụng web phân đoạn vết nứt bề mặt bê tông phục vụ hỗ trợ kiểm định trực quan công trình xây dựng, cầu đường và hạ tầng giao thông. Dự án thực hiện kiểm định toàn bộ bộ dữ liệu 12 nguồn (**11,298 cặp ảnh 448×448** → loại bỏ **475 ảnh trùng lặp** bằng `dHash 64-bit` còn **10,823 ảnh sạch** chống rò rỉ dữ liệu), huấn luyện và đánh giá công bằng **7 phương pháp** (gồm **SegFormer MiT-B2**, **U-Net ResNet-34**, **Attention U-Net ResNet-34**, **DeepLabV3+ ResNet-50 Fine-Tuned/Frozen**, **DeepCrack VGG16-BN**, **Compact U-Net**, và **Sobel + Otsu**) trên **3 random seeds** ở cùng độ phân giải gốc **448×448**.

Dự án được xây dựng trọn gói từ quy trình thực nghiệm tái lập trên Kaggle GPU (`notebook/benchmark_v2/` & `Model/benchmark_v2/`) đến ứng dụng Web Client–Server hoàn chỉnh **CrackVision Pro** (FastAPI + PyTorch + Microsoft SQL Server 2022 / SQLite 3 WAL + Vanilla JS + Chart.js + ReportLab A4 PDF).

![Benchmark Pareto & Trade-off](demo/frontend/assets/fig2_benchmark_pareto.png?v=2)

---

## ✨ Tính năng nổi bật (Key Features)

1. **Đa dạng 7 kiến trúc Học sâu & 2 Baseline Cổ điển (448×448 Native)**:
   - **SegFormer (MiT-B2)**: Kiến trúc Transformer phân cấp đạt độ chính xác tổng thể cao nhất (**60.94 ± 0.21% Global IoU**, **75.73% Global Dice**, **79.10% clDice**, **89.09% 2px-F1**), vượt trội có ý nghĩa thống kê (Welch's $t$-test, $p = 0.0247$ so với U-Net R34 và $p = 0.0093$ so với DeepLabV3+ FT).
   - **U-Net ResNet-34 (448×448 Native — Điểm Pareto Real-Time)**: Cân bằng tối ưu giữa độ chính xác (**59.69 ± 0.45% IoU**, **74.76% Dice**) và tốc độ (**101.6 FPS**, độ trễ **9.84 ms**, **0.65 GB VRAM** trên T4 GPU AMP FP16 — nhanh gấp **2.9×** SegFormer).
   - **DeepLabV3+ (ResNet-50 Fine-Tuned & Frozen)**: Minh chứng mức tăng **+6.95 pp IoU** (`53.22% → 60.17%`) khi mở khóa và tinh chỉnh toàn bộ backbone.
   - **Attention U-Net (ResNet-34)** & **DeepCrack (VGG16-BN)**: Bổ sung đối chứng kiến trúc cổng Attention và mạng chuyên biệt giám sát đa tầng cho vết nứt mảnh.
   - **Compact U-Net (Scratch, 7.76M params)**: Gọn nhẹ nhất (**0.38 GB VRAM**, **84.0 FPS** trên T4 GPU), phù hợp thiết bị cấu hình thấp.
   - **Thị giác máy tính cổ điển (Sobel + Otsu / Canny + Otsu)**: Mốc đối chứng không cần GPU (`527.2 CPU FPS`).

2. **Sàng lọc thị giác định lượng (Visual Screening Heuristics — $d_{\mathrm{px}}$)**:
   - Tự động trích xuất mặt nạ nhị phân, viền bao vết nứt (`cv2.findContours`) và tính tỷ lệ mật độ điểm ảnh vết nứt $d_{\mathrm{px}}$ (%).
   - Phân tầng ưu tiên kiểm tra trực quan: **Thấp** ($d_{\mathrm{px}} < 1.0\%$), **Trung bình** ($1.0\% \le d_{\mathrm{px}} < 3.5\%$), **Cao** ($d_{\mathrm{px}} \ge 3.5\%$).
   - **Lưu ý kỹ thuật (Disclaimer)**: Tỷ lệ pixel $d_{\mathrm{px}}$ và các mức phân loại trên là **chỉ báo sàng lọc thị giác sơ bộ** hỗ trợ ưu tiên kiểm tra thủ công, **không thay thế** phép đo bề rộng vết nứt vật lý ($a_{\mathrm{crc}}$, mm) hay chứng nhận an toàn kết cấu theo TCVN 9343:2012 / TCVN 5574:2018.

3. **Xử lý đa phương tiện (Ảnh tĩnh, Video & Camera trực tiếp)**:
   - Phân tích ảnh tĩnh độ phân giải gốc (`448×448` mặc định, linh hoạt `256–512 px`) với thanh trượt so sánh gốc/overlay.
   - Phân đoạn Video MP4/AVI và luồng Webcam trực tiếp sử dụng worker thread không chặn event loop (`asyncio.to_thread`) và tắt ghi DB từng khung hình để tránh nghẽn/đứng hình.

4. **Lưu trữ CSDL kép & Xuất báo cáo PDF chuẩn A4**:
   - Hỗ trợ đồng bộ **Microsoft SQL Server 2022 (SSMS)** kết hợp **SQLite 3 WAL** dự phòng tự động.
   - Xuất bảng lịch sử CSV và **Báo cáo kiểm định PDF chuẩn A4** (ReportLab hỗ trợ tiếng Việt Unicode) kèm khuyến cáo phạm vi sử dụng kỹ thuật.

---

## 🧩 Chi tiết các phân hệ chức năng (System Modules & Capabilities)

Ứng dụng web **CrackVision Pro** gồm **7 phân hệ trực quan** cùng thanh cấu hình linh hoạt ở cột bên trái:

| STT | Phân hệ / Tab | Chức năng chi tiết |
| :-: | :--- | :--- |
| **1** | **Tổng Quan Dashboard** | Theo dõi tổng số phiên kiểm định, diện tích hư hại tích lũy, mật độ nứt trung bình, trạng thái CSDL (**SQL Server 2022 / SQLite WAL**), phần cứng suy luận thực tế (**CPU / NVIDIA CUDA**), biểu đồ Donut phân bố mức sàng lọc $d_{\mathrm{px}}$, biểu đồ xu hướng theo thời gian và biểu đồ Radar 5 trục so sánh 3 kiến trúc dẫn đầu (**SegFormer MiT-B2**, **U-Net ResNet-34**, **DeepLabV3+ FT**). |
| **2** | **Phân Tích Ảnh Tĩnh** | Kéo-thả ảnh hiện trường (tối đa 20 MB) hoặc dùng ảnh bê tông mẫu; tùy chọn mô hình, độ phân giải (`256–512 px`, mặc định `448×448` gốc), ngưỡng cắt (`0.10–0.90`), màu phủ & độ trong suốt overlay; xem đối chiếu **Ảnh gốc / Mặt nạ Mask / Phủ màu Overlay** bằng thanh trượt màn che (Curtain Slider). |
| **3** | **Phân Tích Video** | Tải lên tệp video công trình (MP4/AVI), chạy phân đoạn liên tục từng khung hình qua worker thread không chặn event loop (`asyncio.to_thread`), hiển thị tốc độ FPS thực tế, mật độ nứt $d_{\mathrm{px}}$ (%) và cho phép chụp lưu khung hình nghi vấn. |
| **4** | **Camera Trực Tiếp** | Kết nối trực tiếp Webcam / Camera giám sát hiện trường, hiển thị song song luồng gốc và luồng phân đoạn AI overlay thời gian thực, hỗ trợ tạm dừng, chụp ảnh & phân tích chi tiết. |
| **5** | **So Sánh Mô Hình (Benchmark)** | Hiển thị bảng đối chiếu đầy đủ **7 phương pháp đồng chuẩn 3-seed (`448×448`)** với Global IoU, Global Dice, clDice, 2px-F1, FPS, độ trễ (ms), VRAM, biểu đồ cột tương tác (Chart.js) và khuyến nghị chọn mô hình theo bài toán (Ảnh tĩnh vs Video/Camera). |
| **6** | **Lịch Sử Kiểm Định & Báo Cáo** | Lưu trữ tự động mọi phiên kiểm tra vào **SQL Server / SQLite**, lọc theo nguồn (Ảnh/Video/Camera) & cấp độ sàng lọc $d_{\mathrm{px}}$, tìm kiếm theo mã phiên, xem lại ảnh gốc/overlay, **xuất bảng Excel/CSV** và **xuất báo cáo kỹ thuật PDF chuẩn A4**. |
| **7** | **Giới Thiệu & Cấu Hình Mở Rộng** | Tóm tắt mục tiêu khóa luận, quy trình 4 giai đoạn, bảng thực nghiệm Bảng I; hỗ trợ **nạp tệp trọng số `.pth`/`.pt` tùy chỉnh** trực tiếp từ giao diện, chuyển đổi **Song ngữ Việt – Anh**, **Chế độ Sáng/Tối** và 5 bảng màu chủ đạo. |

---

## 🖼️ Hình ảnh minh họa dự án (Visual Showcase)

### 1. So sánh trực quan chất lượng phân đoạn trên cùng vết nứt bề mặt
| 1. Ảnh gốc bề mặt | 2. U-Net ResNet-34 (Real-Time) | 3. DeepLabV3+ (R50 FT) | 4. Compact U-Net (Scratch) | 5. Sobel + Otsu (Cổ điển) |
| :---: | :---: | :---: | :---: | :---: |
| ![Ảnh gốc](demo/frontend/assets/bench_orig.jpg) | ![U-Net ResNet-34](demo/frontend/assets/bench_resunet34.jpg) | ![DeepLabV3+](demo/frontend/assets/bench_deeplab.jpg) | ![Compact U-Net](demo/frontend/assets/bench_unet.jpg) | ![Sobel Otsu](demo/frontend/assets/bench_sobel.jpg) |

### 2. Kết quả phân tích ảnh thực tế & Đối chiếu trên tập kiểm thử
| Kết quả phân tích & Overlay trong CrackVision Pro | Đối chiếu Ảnh gốc – Ground Truth – Dự đoán |
| :---: | :---: |
| ![Kết quả phân tích thực tế](demo/frontend/assets/real_image_analysis_result.jpg) | ![Dự đoán trên tập kiểm thử](Model/U_Net_resnet34_512/checkpoints/predictions_test_vn.png) |

### 3. Minh họa luồng xử lý Video Telemetry & Đánh giá đa nguồn dữ liệu
| Luồng Video Real-Time (U-Net) | So sánh đánh đổi tốc độ khung hình |
| :---: | :---: |
| ![Video U-Net](demo/frontend/assets/bench_video_unet.jpg) | ![Video DeepLab](demo/frontend/assets/bench_video_deeplab.jpg) |

### 4. Phân tích chi tiết theo 9 nguồn dữ liệu & Khảo sát hàm mất mát (Ablation Study)
![Per-Source & Loss Ablation](demo/frontend/assets/fig3_persource_and_ablation.png?v=2)

---

## 📊 Kết quả thực nghiệm đồng chuẩn 3-Seed (Benchmark & Results)

Đánh giá đồng chuẩn **3 random seeds** trên **1,624 ảnh kiểm thử đã khử trùng lặp** (12 nguồn, độ phân giải gốc `448×448`, đo tốc độ/VRAM trên cùng 1 GPU NVIDIA T4 AMP FP16). Toàn bộ chỉ số Global Micro thỏa mãn chính xác $\text{Dice} = \frac{2\,\text{IoU}}{1+\text{IoU}} = \frac{2PR}{P+R}$:

| Mô hình (Architecture) | Độ phân giải | Global IoU (%) | Global Dice (%) | clDice (%) | 2px-F1 (%) | Tham số | Tốc độ T4 GPU (VRAM) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **SegFormer (MiT-B2)** *(Cao nhất)* | **448×448** | **60.94 ± 0.21** | **75.73 ± 0.17** | **79.10** | **89.09** | 24.72 M | 34.8 FPS (0.78 GB) |
| **DeepLabV3+ (R50 Fine-Tuned)** | 448×448 | 60.17 ± 0.13 | 75.14 ± 0.10 | 77.96 | 87.82 | 41.99 M | 44.5 FPS (0.97 GB) |
| **Attention U-Net (ResNet-34)** | 448×448 | 59.84 ± 0.59 | 74.87 ± 0.46 | 74.95 | 86.00 | 24.52 M | 98.2 FPS (0.67 GB) |
| **U-Net ResNet-34** *(Real-Time Pareto)* | **448×448** | **59.69 ± 0.45** | **74.76 ± 0.35** | 76.66 | 86.79 | 24.44 M | **101.6 FPS (0.65 GB)** |
| **U-Net ResNet-34 (256)** | 256×256 | 57.25 ± 0.31 | 72.81 ± 0.25 | 73.37 | 86.47 | 24.44 M | 121.3 FPS (0.56 GB) |
| **DeepCrack (VGG16-BN)** | 448×448 | 59.31 ± 0.19 | 74.46 ± 0.15 | 75.81 | 86.06 | 14.73 M | 65.9 FPS (0.50 GB) |
| **Compact U-Net (Scratch)** | 448×448 | 56.33 ± 0.31 | 72.06 ± 0.25 | 71.80 | 81.47 | **7.76 M** | 84.0 FPS (**0.38 GB**) |
| **DeepLabV3+ (R50 Frozen)** | 448×448 | 53.22 ± 0.33 | 69.47 ± 0.28 | 67.89 | 77.44 | 41.99 M | 41.0 FPS (0.65 GB) |
| **Sobel + Otsu (CPU Baseline)** | 448×448 | 5.87 | 11.09 | 12.52 | 22.20 | — | 527.2 CPU FPS |

- **Kiểm thử chéo miền (Source-Holdout — ẩn hoàn toàn 639 ảnh `CFD + DeepCrack`)**: U-Net ResNet-34 giảm từ **59.69%** xuống **48.89%** Global IoU (`-10.80 pp`), định lượng rủi ro suy giảm khi gặp bề mặt bê tông mới.
- **Phân tích độ trễ End-to-End của Web App (30 lượt đo ở `448×448`)**: Giải mã JPEG `2.45 ms`, suy luận mô hình `9.84 ms` (T4 GPU) / `443.48 ms` (Local CPU), phủ màu & mã hóa 3× Base64 `13.22 ms`, ghi CSDL kép `191.03 ms`.

![Ablation & End-to-End Latency Breakdown](demo/frontend/assets/fig4_ablation_and_latency.png)

---

## 📂 Cấu trúc thư mục dự án (Project Structure)

```plaintext
CrackVision-AI/
├── demo/                                # Ứng dụng Web CrackVision Pro hoàn chỉnh
│   ├── backend/                         # Backend FastAPI
│   │   ├── main.py                      # FastAPI App, REST APIs & Non-blocking Stream
│   │   ├── models.py                    # 7 kiến trúc DL (SegFormer, U-Net R34, Attention U-Net, DeepCrack, DeepLabV3+, Compact U-Net) + Sobel/Canny
│   │   ├── utils.py                     # Tiền xử lý, suy luận, overlay & chỉ số sàng lọc d_px
│   │   ├── database.py                  # CSDL kép SQL Server 2022 + SQLite 3 WAL fallback
│   │   ├── report.py                    # Trình tạo báo cáo PDF A4 Unicode kèm disclaimer kỹ thuật
│   │   └── weights/                     # Thư mục lưu trọng số .pth/.pt cục bộ
│   ├── frontend/                        # Giao diện người dùng Dark/Light mode
│   │   ├── index.html                   # Giao diện đa tab (Dashboard, Ảnh, Video, Camera, Benchmark, Lịch sử, Giới thiệu)
│   │   ├── style.css                    # CSS hiện đại, Glassmorphism
│   │   ├── script.js                    # Tương tác UI, Song ngữ VI/EN, Chart.js, Live Stream
│   │   └── assets/                      # Biểu đồ 300-DPI & ảnh minh họa benchmark
│   ├── run.py                           # Khởi chạy toàn bộ hệ thống
│   └── start_crackvision_ai.bat         # Phím tắt khởi chạy 1-click trên Windows
├── Model/
│   ├── benchmark_v2/                    # Kết quả JSON/CSV chuẩn 3-seed & ablation (master_summary_v2.json, table4_ablation_val.csv)
│   └── U_Net_resnet34_512/              # Biểu đồ & checkpoint đối chứng trước đó
├── notebook/
│   └── benchmark_v2/                    # Bộ 3 notebook tái lập chuẩn Kaggle GPU
│       ├── 00_prepare_splits_and_dedup.ipynb
│       ├── 01_unified_training_benchmark.ipynb
│       └── 02_ablation_eval_and_figures.ipynb
├── scripts/                             # Script tổng hợp thống kê, Welch's t-test & đo độ trễ backend
│   ├── aggregate_benchmark_v2.py
│   └── profile_webapp.py
├── tests/
│   └── test_system.py                   # Unit tests kiểm tra DB, nạp model, suy luận & FastAPI endpoints
├── requirements.txt                     # Danh sách thư viện phụ thuộc Python
├── LICENSE                              # Giấy phép MIT
└── README.md                            # Tài liệu hướng dẫn chi tiết
```

---

## 🚀 Hướng dẫn cài đặt & Chạy ứng dụng (Quick Start)

### 1. Sao chép kho mã nguồn (Clone Repository)
```bash
git clone https://github.com/dovanminh100104-coder/CrackVision-AI.git
cd CrackVision-AI
```

### 2. Thiết lập môi trường ảo Python
Khuyến nghị sử dụng **Python 3.10, 3.11 hoặc 3.12**:
```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate
```

### 3. Cài đặt các thư viện cần thiết
```bash
pip install --upgrade pip
pip install -r requirements.txt
```
> **Ghi chú về PyTorch**: Nếu máy có GPU NVIDIA (CUDA), cài đặt bản PyTorch CUDA tại [pytorch.org](https://pytorch.org/) để tăng tốc suy luận gấp 20–45 lần so với CPU.

### 4. Trọng số mô hình (Pretrained Weights)
Đặt các tệp trọng số `.pth`/`.pt` vào thư mục `demo/backend/weights/` (hoặc tải các checkpoint từ Kaggle Benchmark / [GitHub Releases](https://github.com/dovanminh100104-coder/CrackVision-AI/releases)):
- `segformer_mit_b2_448_std_seed2024.pth`
- `unet_resnet34_512.pth`
- `attention_unet_448_std_seed42.pth`
- `deepcrack_448_std_seed123.pth`
- `deeplabv3_finetuned_binary_crack.pth` / `deeplabv3_frozen_backbone_binary_crack.pth`
- `compact_unet_crack_segmentation.pt`

### 5. Khởi chạy hệ thống & Kiểm thử
```bash
# Chạy unit test kiểm tra hệ thống
python -m unittest tests/test_system.py -v

# Khởi động máy chủ FastAPI + giao diện web
python demo/run.py
```
Truy cập ứng dụng tại:
- **Giao diện Web**: [http://localhost:8000](http://localhost:8000)
- **Tài liệu API Swagger**: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🛠 Gợi ý cấu hình sử dụng (Usage Guide)

- **Phân tích Ảnh tĩnh độ chính xác cao**: Chọn **SegFormer (MiT-B2)** hoặc **U-Net ResNet-34** ở độ phân giải gốc **`448 × 448`**, ngưỡng `0.50`.
- **Video & Camera trực tiếp**:
  - Trên máy có **GPU CUDA**: Dùng **U-Net ResNet-34 (`448 × 448`)** đạt tốc độ suy luận GPU `101.6 FPS`.
  - Trên máy **chỉ có CPU**: Chọn **Compact U-Net** hoặc **U-Net ResNet-34** và hạ độ phân giải xuống **`256 × 256`** để duy trì luồng hình ảnh mượt mà.
- **Xuất báo cáo PDF**: Trong tab kết quả hoặc Lịch sử kiểm định, bấm **"Xuất Báo Cáo PDF"** để tải báo cáo A4 có ảnh đối chiếu gốc/overlay, chỉ số $d_{\mathrm{px}}$ và khuyến cáo kỹ thuật.

---

## 🔬 Tập dữ liệu & Huấn luyện tái lập (Datasets & Reproducibility)

- **Bộ dữ liệu**: [Crack Segmentation Dataset (12 nguồn, Kaggle)](https://www.kaggle.com/datasets/lakshaymiddha/crack-segmentation-dataset) — kiểm định 11,298 ảnh gốc `448×448`, lọc bỏ 475 ảnh trùng lặp (`dHash 64-bit`, gồm 118 ảnh `Forest` trùng `CFD`) → **10,823 ảnh sạch** (`7,576` Train / `1,623` Val / `1,624` Test) + bộ chia **Source-Holdout** (`8,656` Train / `1,528` Val / `639` Test chưa từng thấy).
- **Hàm mất mát & Tối ưu**: Kết hợp `BCEWithLogitsLoss + DiceLoss` (kèm khảo sát tỷ trọng và Tversky loss trên tập Validation), bộ tối ưu **AdamW** + `ReduceLROnPlateau` / `CosineAnnealingLR`, đồng nhất ngân sách huấn luyện trên 3 random seeds.
- Toàn bộ mã nguồn huấn luyện, tạo tập chia chống rò rỉ và vẽ biểu đồ bài báo nằm tại `notebook/benchmark_v2/` và `scripts/`.

---

## 👥 Tác giả đề tài (Authors)

Đề tài Khóa luận tốt nghiệp chuyên ngành **Khoa học máy tính** (Khoa Công nghệ Thông tin – Trường Đại học Công nghiệp TP. Hồ Chí Minh):
- **Đỗ Văn Minh** (Lead AI Engineer & Backend Developer) - [GitHub: @dovanminh100104-coder](https://github.com/dovanminh100104-coder)
- **Đỗ Hoàng Minh** (Computer Vision Researcher & Frontend Developer)

---

## 📄 Bản quyền (License)

Dự án được phân phối theo giấy phép **MIT License**. Xem chi tiết tại [LICENSE](LICENSE).
