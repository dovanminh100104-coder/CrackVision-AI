import os
import sys
import io
import time
import json
import csv
import torch
import cv2
import numpy as np
import base64
from PIL import Image
from typing import Optional

# Optimize multi-core CPU inference
try:
    cpu_cores = os.cpu_count() or 4
    torch.set_num_threads(cpu_cores)
except Exception:
    pass

# Ensure backend directory is in sys.path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from fastapi import FastAPI, File, UploadFile, Form, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from pydantic import BaseModel

from models import get_deep_learning_model, process_classical_sobel, process_classical_canny
from utils import (
    predict_deep_learning, create_color_overlay, calculate_metrics,
    generate_sample_crack_image, pillow_to_base64, numpy_to_base64
)
from report import generate_pdf_bytes
from database import (
    init_database, save_record as db_save_record,
    load_all_records as db_load_all_records,
    get_record_by_id as db_get_record_by_id,
    delete_record_by_id as db_delete_record_by_id,
    clear_all_records as db_clear_all_records,
    get_database_stats as db_get_database_stats,
    DB_FILE
)

# Initialize SQLite Database & table schema on startup
init_database()

app = FastAPI(
    title="AI CrackVision Pro API",
    description="Backend API for Surface Crack Detection & Semantic Segmentation Engine",
    version="2.0.0"
)

# Enable CORS for all origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
if device.type == "cpu":
    cpu_cores = os.cpu_count() or 8
    torch.set_num_threads(cpu_cores)
print(f"Server initialized on device: {device.type.upper()} ({torch.get_num_threads()} CPU threads)")

# Global cache for uploaded model weights path
CUSTOM_WEIGHTS_PATH = None
WEIGHTS_DIR = os.path.join(backend_dir, "weights")
os.makedirs(WEIGHTS_DIR, exist_ok=True)

# SQL Database CRUD wrappers
def load_history_records(limit: int = 100, source_type: Optional[str] = None, risk_level: Optional[str] = None):
    return db_load_all_records(limit=limit, source_type=source_type, risk_level=risk_level)

def save_history_record(record: dict):
    return db_save_record(record)

def delete_history_record_by_id(audit_id: str):
    return db_delete_record_by_id(audit_id)

def clear_all_history_records():
    return db_clear_all_records()

@app.post("/api/upload/weights")
async def upload_weights(file: UploadFile = File(...)):
    global CUSTOM_WEIGHTS_PATH
    try:
        filename = file.filename
        if not (filename.endswith(".pth") or filename.endswith(".pt")):
            raise HTTPException(status_code=400, detail="Chỉ chấp nhận tệp có định dạng .pth hoặc .pt")
        dest_path = os.path.join(WEIGHTS_DIR, filename)
        contents = await file.read()
        with open(dest_path, "wb") as f:
            f.write(contents)
        CUSTOM_WEIGHTS_PATH = dest_path
        return JSONResponse({
            "success": True,
            "filename": filename,
            "path": dest_path,
            "size_mb": round(len(contents) / (1024 * 1024), 2),
            "message": f"Đã nạp thành công trọng số: {filename}"
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/weights/status")
async def get_weights_status():
    files = []
    if os.path.exists(WEIGHTS_DIR):
        for f in os.listdir(WEIGHTS_DIR):
            if f.endswith(".pth") or f.endswith(".pt"):
                p = os.path.join(WEIGHTS_DIR, f)
                files.append({
                    "name": f,
                    "size_mb": round(os.path.getsize(p) / (1024 * 1024), 2)
                })
    return JSONResponse({
        "success": True,
        "active_weights": os.path.basename(CUSTOM_WEIGHTS_PATH) if CUSTOM_WEIGHTS_PATH else None,
        "available_files": files,
        "device": device.type.upper(),
        "device_label": f"NVIDIA CUDA ({torch.cuda.get_device_name(0)})" if device.type == "cuda" else f"CPU ({torch.get_num_threads()} Threads)"
    })

@app.post("/api/predict/image")
async def predict_image(
    file: UploadFile = File(...),
    model_type: str = Form("compact_unet"),
    threshold: float = Form(0.5),
    img_size: int = Form(256),
    overlay_color: str = Form("#EF4444"),
    overlay_opacity: float = Form(0.5),
    source_type: str = Form("image")
):
    try:
        contents = await file.read()
        image_pil = Image.open(io.BytesIO(contents)).convert("RGB")
        image_np = np.array(image_pil)

        model_labels = {
            "segformer_mit_b2": "SegFormer (MiT-B2 — 448×448)",
            "unet_resnet34_512": "U-Net ResNet-34 (448×448 Real-Time)",
            "resunet34": "U-Net ResNet-34 (448×448 Real-Time)",
            "attention_unet": "Attention U-Net (ResNet-34)",
            "deepcrack": "DeepCrack (VGG16-BN)",
            "deeplabv3_finetuned": "DeepLabV3+ (R50 Fine-Tuned)",
            "deeplabv3plus": "DeepLabV3+ (R50 Fine-Tuned)",
            "deeplabv3": "DeepLabV3+ (R50 Fine-Tuned)",
            "deeplabv3_frozen": "DeepLabV3+ (R50 Frozen)",
            "compact_unet": "Compact U-Net (Scratch)",
            "sobel": "Toán tử Sobel + Otsu",
            "canny": "Lọc cạnh Canny + Otsu"
        }
        model_label = model_labels.get(model_type, "U-Net ResNet-34 (Đề xuất)")

        if model_type in ["sobel", "canny"]:
            start_t = time.time()
            if model_type == "sobel":
                mask_binary = process_classical_sobel(image_np, threshold=int(threshold * 160))
            else:
                mask_binary = process_classical_canny(image_np, low_t=30, high_t=100)
            infer_time = (time.time() - start_t) * 1000
        else:
            dl_model = get_deep_learning_model(model_type, device, CUSTOM_WEIGHTS_PATH)
            mask_binary, infer_time = predict_deep_learning(
                dl_model, image_pil, img_size, threshold, device, is_sample=False
            )

        overlay_np = create_color_overlay(image_np, mask_binary, color_hex=overlay_color, alpha=overlay_opacity)
        metrics = calculate_metrics(mask_binary, infer_time, model_label)

        orig_b64 = pillow_to_base64(image_pil)
        mask_b64 = numpy_to_base64(mask_binary)
        overlay_b64 = numpy_to_base64(overlay_np)

        prefix = "VID" if source_type == "video" else ("CAM" if source_type == "camera" else "IMG")
        audit_id = f"{prefix}-{int(time.time())}"
        record = {
            "id": audit_id,
            "source_type": source_type,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "model_name": model_label,
            "threshold": threshold,
            "img_size": img_size,
            "crack_ratio": metrics["crack_ratio"],
            "affected_area": metrics["affected_area"],
            "infer_time": metrics["infer_time"],
            "risk_level": metrics["risk_level"],
            "risk_color": metrics["risk_color"],
            "risk_desc": metrics["risk_desc"],
            "recommendation": metrics["recommendation"],
            "repair_method": metrics["repair_method"],
            "orig_base64": orig_b64,
            "overlay_base64": overlay_b64,
            "mask_base64": mask_b64
        }
        save_history_record(record)

        return JSONResponse({
            "success": True,
            "audit_id": audit_id,
            "source_type": source_type,
            "orig_base64": orig_b64,
            "mask_base64": mask_b64,
            "overlay_base64": overlay_b64,
            "metrics": metrics
        })

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def _process_stream_frame_sync(contents: bytes, model_type: str, threshold: float, img_size: int, overlay_color: str, overlay_opacity: float):
    """Synchronous OpenCV + PyTorch inference executed in worker thread so FastAPI event loop never freezes."""
    nparr = np.frombuffer(contents, np.uint8)
    img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise ValueError("Cannot decode camera frame")

    orig_h, orig_w = img_bgr.shape[:2]
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

    if model_type == "sobel":
        start_t = time.time()
        mask_binary = process_classical_sobel(img_rgb, threshold=int(threshold * 160))
        infer_time = (time.time() - start_t) * 1000
    elif model_type == "canny":
        start_t = time.time()
        mask_binary = process_classical_canny(img_rgb, low_t=30, high_t=100)
        infer_time = (time.time() - start_t) * 1000
    else:
        dl_model = get_deep_learning_model(model_type, device, CUSTOM_WEIGHTS_PATH)
        infer_res = int(img_size) if img_size else 256
        if orig_w != infer_res or orig_h != infer_res:
            resized = cv2.resize(img_rgb, (infer_res, infer_res), interpolation=cv2.INTER_AREA if orig_w > infer_res else cv2.INTER_LINEAR).astype(np.float32) / 255.0
        else:
            resized = img_rgb.astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        norm = (resized - mean) / std
        tensor = torch.from_numpy(norm.transpose(2, 0, 1)).unsqueeze(0).to(device)

        start_t = time.time()
        with torch.inference_mode():
            out = dl_model(tensor)
            if isinstance(out, dict):
                out = list(out.values())[0]
            prob = torch.sigmoid(out).squeeze().cpu().numpy()
        infer_time = (time.time() - start_t) * 1000

        prob_full = cv2.resize(prob, (orig_w, orig_h), interpolation=cv2.INTER_LINEAR)
        mask_binary = (prob_full > threshold).astype(np.uint8) * 255

    color_hex = overlay_color.lstrip('#')
    c_r, c_g, c_b = int(color_hex[0:2], 16), int(color_hex[2:4], 16), int(color_hex[4:6], 16)
    color_bgr = np.array([c_b, c_g, c_r], dtype=np.uint8)

    overlay_bgr = img_bgr.copy()
    crack_idx = mask_binary > 127
    alpha = float(overlay_opacity)
    if np.any(crack_idx):
        overlay_bgr[crack_idx] = (overlay_bgr[crack_idx] * (1.0 - alpha) + color_bgr * alpha).astype(np.uint8)
        contours, _ = cv2.findContours(mask_binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(overlay_bgr, contours, -1, (c_b, c_g, c_r), 1, cv2.LINE_AA)

    # Low-latency JPEG encoding (quality 80) for smooth live streaming
    _, enc_buf = cv2.imencode('.jpg', overlay_bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])
    overlay_b64 = "data:image/jpeg;base64," + base64.b64encode(enc_buf.tobytes()).decode("ascii")

    total_p = mask_binary.size
    crack_p = int(np.count_nonzero(crack_idx))
    crack_ratio = float((crack_p / total_p) * 100)

    if crack_ratio < 1.0:
        risk_level = "AN TOÀN (THẤP)"
        risk_color = "#4C7A4A"
    elif crack_ratio < 3.5:
        risk_level = "CẢNH BÁO (TRUNG BÌNH)"
        risk_color = "#C98A2E"
    else:
        risk_level = "NGUY HIỂM (CAO)"
        risk_color = "#B4432A"

    return {
        "success": True,
        "overlay_base64": overlay_b64,
        "metrics": {
            "crack_ratio": crack_ratio,
            "risk_level": risk_level,
            "risk_color": risk_color,
            "infer_time": round(infer_time, 1)
        }
    }

@app.post("/api/stream/frame")
async def stream_frame(
    file: UploadFile = File(...),
    model_type: str = Form("compact_unet"),
    threshold: float = Form(0.5),
    img_size: int = Form(256),
    overlay_color: str = Form("#EF4444"),
    overlay_opacity: float = Form(0.55)
):
    """Non-blocking low-latency streaming endpoint for live camera & video analysis (zero disk I/O)"""
    import asyncio
    try:
        contents = await file.read()
        result = await asyncio.to_thread(
            _process_stream_frame_sync,
            contents, model_type, threshold, img_size, overlay_color, overlay_opacity
        )
        return JSONResponse(result)
    except Exception as e:
        return JSONResponse({"success": False, "detail": str(e)}, status_code=500)

@app.post("/api/predict/sample")
async def predict_sample(
    model_type: str = Form("compact_unet"),
    threshold: float = Form(0.5),
    img_size: int = Form(256),
    overlay_color: str = Form("#EF4444"),
    overlay_opacity: float = Form(0.55)
):
    try:
        image_pil = generate_sample_crack_image()
        image_np = np.array(image_pil)

        model_labels = {
            "segformer_mit_b2": "SegFormer (MiT-B2 — 448×448)",
            "unet_resnet34_512": "U-Net ResNet-34 (448×448 Real-Time)",
            "resunet34": "U-Net ResNet-34 (448×448 Real-Time)",
            "attention_unet": "Attention U-Net (ResNet-34)",
            "deepcrack": "DeepCrack (VGG16-BN)",
            "deeplabv3_finetuned": "DeepLabV3+ (R50 Fine-Tuned)",
            "deeplabv3plus": "DeepLabV3+ (R50 Fine-Tuned)",
            "deeplabv3": "DeepLabV3+ (R50 Fine-Tuned)",
            "deeplabv3_frozen": "DeepLabV3+ (R50 Frozen)",
            "compact_unet": "Compact U-Net (Scratch)",
            "sobel": "Toán tử Sobel + Otsu",
            "canny": "Lọc cạnh Canny + Otsu"
        }
        model_label = model_labels.get(model_type, "U-Net ResNet-34 (Đề xuất)")

        if model_type in ["sobel", "canny"]:
            start_t = time.time()
            if model_type == "sobel":
                mask_binary = process_classical_sobel(image_np, threshold=80)
            else:
                mask_binary = process_classical_canny(image_np, low_t=30, high_t=100)
            infer_time = (time.time() - start_t) * 1000
        else:
            dl_model = get_deep_learning_model(model_type, device, CUSTOM_WEIGHTS_PATH)
            mask_binary, infer_time = predict_deep_learning(
                dl_model, image_pil, img_size, threshold, device, is_sample=True
            )

        overlay_np = create_color_overlay(image_np, mask_binary, color_hex=overlay_color, alpha=overlay_opacity)
        metrics = calculate_metrics(mask_binary, infer_time, model_label)

        orig_b64 = pillow_to_base64(image_pil)
        mask_b64 = numpy_to_base64(mask_binary)
        overlay_b64 = numpy_to_base64(overlay_np)

        audit_id = f"IMG-{int(time.time())}"
        record = {
            "id": audit_id,
            "source_type": "image",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "model_name": model_label,
            "threshold": threshold,
            "img_size": img_size,
            "crack_ratio": metrics["crack_ratio"],
            "affected_area": metrics["affected_area"],
            "infer_time": metrics["infer_time"],
            "risk_level": metrics["risk_level"],
            "risk_color": metrics["risk_color"],
            "risk_desc": metrics["risk_desc"],
            "recommendation": metrics["recommendation"],
            "repair_method": metrics["repair_method"],
            "orig_base64": orig_b64,
            "overlay_base64": overlay_b64,
            "mask_base64": mask_b64
        }
        save_history_record(record)

        return JSONResponse({
            "success": True,
            "audit_id": audit_id,
            "orig_base64": orig_b64,
            "mask_base64": mask_b64,
            "overlay_base64": overlay_b64,
            "metrics": metrics
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class SaveHistoryPayload(BaseModel):
    source_type: str = "video"  # "image", "video", "camera"
    model_name: str
    threshold: Optional[float] = 0.5
    img_size: Optional[int] = 256
    crack_ratio: float
    affected_area: Optional[float] = None
    infer_time: Optional[float] = None
    risk_level: str
    risk_color: str
    risk_desc: Optional[str] = ""
    recommendation: Optional[str] = ""
    repair_method: Optional[str] = ""
    orig_base64: str
    overlay_base64: str
    mask_base64: Optional[str] = ""
    fps: Optional[float] = None

@app.post("/api/history/save")
async def save_history_endpoint(payload: SaveHistoryPayload):
    prefix = "VID" if payload.source_type == "video" else ("CAM" if payload.source_type == "camera" else "IMG")
    audit_id = f"{prefix}-{int(time.time())}"
    
    affected = payload.affected_area if payload.affected_area is not None else round(payload.crack_ratio * 0.012, 3)
    rec = payload.recommendation or ("Cần kiểm tra chi tiết theo dõi vết nứt định kỳ" if payload.crack_ratio > 1.0 else "Bề mặt ổn định, duy trì quan sát thường xuyên.")
    repair = payload.repair_method or ("Bơm keo Epoxy trám trét gia cố vết nứt kết cấu" if payload.crack_ratio > 1.0 else "Không yêu cầu can thiệp kết cấu.")
    
    record = {
        "id": audit_id,
        "source_type": payload.source_type,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model_name": payload.model_name,
        "threshold": payload.threshold,
        "img_size": payload.img_size,
        "crack_ratio": payload.crack_ratio,
        "affected_area": affected,
        "infer_time": payload.infer_time or 25.0,
        "risk_level": payload.risk_level,
        "risk_color": payload.risk_color,
        "risk_desc": payload.risk_desc or f"Khung hình ghi nhận qua {payload.source_type}",
        "recommendation": rec,
        "repair_method": repair,
        "orig_base64": payload.orig_base64,
        "overlay_base64": payload.overlay_base64,
        "mask_base64": payload.mask_base64 or payload.overlay_base64
    }
    save_history_record(record)
    return JSONResponse({"success": True, "audit_id": audit_id, "record": record})

@app.get("/api/history")
async def get_history(source_type: Optional[str] = None, risk_level: Optional[str] = None, limit: int = 100):
    records = load_history_records(limit=limit, source_type=source_type, risk_level=risk_level)
    db_meta = db_get_database_stats()
    return JSONResponse({
        "success": True, 
        "records": records, 
        "total": len(records),
        "db_engine": db_meta.get("engine", "SQL Server"),
        "db_name": db_meta.get("database_name", "CrackVisionDB"),
        "server_instance": db_meta.get("server_instance", ".\\SQLEXPRESS01")
    })

@app.get("/api/history/{audit_id}")
async def get_history_item(audit_id: str):
    r = db_get_record_by_id(audit_id)
    if r:
        return JSONResponse({"success": True, "record": r})
    raise HTTPException(status_code=404, detail=f"Không tìm thấy bản ghi {audit_id}")

@app.delete("/api/history/{audit_id}")
async def delete_history_item(audit_id: str):
    success = delete_history_record_by_id(audit_id)
    return JSONResponse({"success": success, "message": f"Đã xóa {audit_id} khỏi SQL Database"})

@app.delete("/api/history")
async def clear_history():
    success = clear_all_history_records()
    return JSONResponse({"success": success, "message": "Đã xóa toàn bộ lịch sử khỏi SQL Database"})

@app.get("/api/database/status")
async def get_database_status():
    stats = db_get_database_stats()
    return JSONResponse({"success": True, "database": stats})

@app.get("/api/database/stats")
async def get_database_stats():
    stats = db_get_database_stats()
    return JSONResponse({"success": True, "stats": stats})

@app.get("/api/dashboard/summary")
async def get_dashboard_summary():
    stats = db_get_database_stats()
    recent_records = load_history_records(limit=10)
    
    light_recent = []
    for r in recent_records[:6]:
        light_recent.append({
            "id": r.get("id"),
            "source_type": r.get("source_type", "image"),
            "timestamp": r.get("timestamp", ""),
            "model_name": r.get("model_name", "U-Net ResNet-34"),
            "crack_ratio": round(float(r.get("crack_ratio", 0.0)), 2),
            "affected_area": round(float(r.get("affected_area", 0.0)), 3),
            "infer_time": round(float(r.get("infer_time", 0.0)), 1),
            "risk_level": r.get("risk_level", "AN TOÀN"),
            "risk_color": r.get("risk_color", "#4C7A4A"),
            "risk_desc": r.get("risk_desc", "")
        })
    
    timeline = []
    for r in reversed(recent_records[:8]):
        ts = r.get("timestamp", "")
        short_time = ts[-8:] if len(ts) >= 8 else ts
        timeline.append({
            "id": r.get("id"),
            "time": short_time,
            "crack_ratio": round(float(r.get("crack_ratio", 0.0)), 2),
            "infer_time": round(float(r.get("infer_time", 0.0)), 1)
        })

    radar_comparison = {
        "labels": ["Global IoU (%)", "Global Dice (%)", "Tốc độ GPU (chuẩn hóa)", "Recall (%)", "Topology clDice (%)"],
        "labels_en": ["Global IoU (%)", "Global Dice (%)", "GPU Speed (Norm.)", "Recall (%)", "Topology clDice (%)"],
        "datasets": [
            {
                "model": "SegFormer (MiT-B2, 448×448)",
                "data": [60.94, 75.73, 34.3, 78.54, 79.10],
                "color": "#8B5CF6"
            },
            {
                "model": "U-Net ResNet-34 (448×448 Real-Time)",
                "data": [59.69, 74.76, 100.0, 77.40, 76.66],
                "color": "#B4432A"
            },
            {
                "model": "DeepLabV3+ (R50 Fine-Tuned)",
                "data": [60.17, 75.14, 43.8, 77.92, 77.96],
                "color": "#3B82F6"
            }
        ]
    }

    return JSONResponse({
        "success": True,
        "database": stats,
        "recent_inspections": light_recent,
        "timeline": timeline,
        "radar": radar_comparison,
        "primary_model": {
            "name": "U-Net ResNet-34 (448x448 Native)",
            "miou": 59.69,
            "dice": 74.76,
            "fps": 101.6,
            "latency_ms": 9.8,
            "params": "24.44 M",
            "resolution": "448 x 448"
        },
        "dataset": {
            "name": "Crack Segmentation Dataset (12 sources, Deduplicated)",
            "total_images": 10823,
            "raw_images": 11298,
            "test_images": 1624,
            "resolution": "448 x 448"
        }
    })

@app.get("/api/history/export/csv")
async def export_history_csv():
    records = load_history_records()
    output = io.StringIO()
    output.write('\ufeff')  # UTF-8 BOM for Microsoft Excel
    writer = csv.writer(output)
    writer.writerow([
        "Mã Phiên (Audit ID)",
        "Loại Hình (Source Type)",
        "Thời Gian (Timestamp)",
        "Mô Hình (AI Model)",
        "Ngưỡng (Threshold)",
        "Độ Phân Giải (Resolution)",
        "Mật Độ Vết Nứt % (Crack Density %)",
        "Diện Tích Ước Tính m2 (Damage Area m2)",
        "Thời Gian Suy Luận ms (Latency ms)",
        "Mức Độ Rủi Ro (Risk Level)",
        "Khuyến Nghị Thi Công (Recommendation)",
        "Phương Án Gia Cố (Repair Method)"
    ])
    for r in records:
        src = r.get("source_type", "image")
        src_label = "Phân Tích Video" if src == "video" else ("Camera Trực Tiếp" if src == "camera" else "Phân Tích Ảnh")
        writer.writerow([
            r.get("id", ""),
            src_label,
            r.get("timestamp", ""),
            r.get("model_name", ""),
            r.get("threshold", ""),
            r.get("img_size", ""),
            f"{r.get('crack_ratio', 0):.2f}",
            f"{r.get('affected_area', 0):.3f}",
            f"{r.get('infer_time', 0):.1f}",
            r.get("risk_level", ""),
            r.get("recommendation", ""),
            r.get("repair_method", "")
        ])
    csv_bytes = output.getvalue().encode("utf-8-sig")
    return Response(content=csv_bytes, media_type="text/csv", headers={
        "Content-Disposition": f"attachment; filename=LichSu_KiemDinh_VetNut_{int(time.time())}.csv"
    })


class ReportRequest(BaseModel):
    orig_base64: str
    overlay_base64: str
    metrics: dict
    lang: Optional[str] = "vi"

@app.post("/api/report/pdf")
async def export_pdf_report(payload: ReportRequest):
    try:
        lang = payload.lang or "vi"
        pdf_bytes = generate_pdf_bytes(payload.orig_base64, payload.overlay_base64, payload.metrics, lang=lang)
        filename = f"Crack_Inspection_Report_{int(time.time())}.pdf" if lang == "en" else f"BaoCao_KiemDinh_VetNut_{int(time.time())}.pdf"
        return Response(content=pdf_bytes, media_type="application/pdf", headers={
            "Content-Disposition": f"attachment; filename={filename}"
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/benchmark")
async def get_benchmark_data():
    # Controlled 3-seed benchmark on 1,624 deduplicated test images (448x448 native, single T4 GPU AMP FP16)
    benchmark_data = [
        {
            "model": "SegFormer (MiT-B2)",
            "model_id": "segformer_mit_b2",
            "iou": 0.6094,
            "iou_std": 0.0021,
            "dice": 0.7573,
            "dice_std": 0.0017,
            "precision": 0.7313,
            "recall": 0.7854,
            "cldice": 0.7910,
            "f1_2px": 0.8909,
            "fps": 34.8,
            "latency_ms": 28.8,
            "vram_gb": 0.78,
            "params": "24.72 M",
            "resolution": "448 x 448",
            "best_for": "image",
            "image_score": 9.9,
            "video_score": 7.6,
            "image_desc_vi": "ĐỘ CHÍNH XÁC CAO NHẤT (3-seed, 448×448): Global IoU 60.94 ± 0.21%, Dice 75.73%, clDice 79.10%, 2px-F1 89.09%. Vượt trội có ý nghĩa thống kê so với U-Net R34 (p = 0.0247) và DeepLabV3+ FT (p = 0.0093).",
            "image_desc_en": "HIGHEST OVERALL ACCURACY (3-seed, 448×448): Global IoU 60.94 ± 0.21%, Dice 75.73%, clDice 79.10%, 2px-F1 89.09%. Statistically outperforms U-Net R34 (p = 0.0247) and DeepLabV3+ FT (p = 0.0093).",
            "video_desc_vi": "Đạt 34.8 FPS trên T4 GPU (độ trễ 28.8 ms, 0.78 GB VRAM), chậm hơn 2.9× so với U-Net ResNet-34 nhưng vẫn đáp ứng tốt phân tích ảnh tĩnh và báo cáo kỹ thuật.",
            "video_desc_en": "34.8 FPS on T4 GPU (28.8 ms latency, 0.78 GB VRAM), 2.9× slower than U-Net ResNet-34; ideal for offline high-precision static inspection.",
            "recommendation_vi": "Lựa chọn số 1 cho phân tích ảnh tĩnh độ chính xác tối đa và bảo toàn hình thái liên tục của vết nứt (clDice cao nhất).",
            "recommendation_en": "Top #1 choice for maximum static-image precision and topological crack continuity (highest clDice)."
        },
        {
            "model": "U-Net ResNet-34 (448×448 — Đề xuất Real-Time)",
            "model_id": "unet_resnet34_512",
            "iou": 0.5969,
            "iou_std": 0.0045,
            "dice": 0.7476,
            "dice_std": 0.0035,
            "precision": 0.7229,
            "recall": 0.7740,
            "cldice": 0.7666,
            "f1_2px": 0.8679,
            "fps": 101.6,
            "latency_ms": 9.8,
            "vram_gb": 0.65,
            "params": "24.44 M",
            "resolution": "448 x 448",
            "checkpoint": "best_model_epoch059_iou0.5981.pth",
            "best_for": "balanced",
            "image_score": 9.6,
            "video_score": 9.9,
            "image_desc_vi": "ĐIỂM PARETO TỐI ƯU REAL-TIME (3-seed, 448×448): Global IoU 59.69 ± 0.45%, Dice 74.76%, clDice 76.66%, 2px-F1 86.79%. Kết hợp Skip-connections và ResNet-34 giữ tốt biên nứt mảnh.",
            "image_desc_en": "BEST REAL-TIME PARETO POINT (3-seed, 448×448): Global IoU 59.69 ± 0.45%, Dice 74.76%, clDice 76.66%, 2px-F1 86.79%. Skip-connections + ResNet-34 faithfully preserve thin cracks.",
            "video_desc_vi": "NHANH NHẤT NHÓM ĐỘ CHÍNH XÁC CAO: 101.6 FPS trên T4 GPU (độ trễ chỉ 9.84 ms, 0.65 GB VRAM), nhanh gấp 2.9× SegFormer và gấp 2.3× DeepLabV3+ FT.",
            "video_desc_en": "FASTEST HIGH-ACCURACY MODEL: 101.6 FPS on T4 GPU (9.84 ms latency, 0.65 GB VRAM), 2.9× faster than SegFormer and 2.3× faster than DeepLabV3+ FT.",
            "recommendation_vi": "Mô hình triển khai chính trong CrackVision Pro: cân bằng tối ưu giữa độ chính xác cao và suy luận thời gian thực trên Video/Camera.",
            "recommendation_en": "Primary deployed engine in CrackVision Pro: optimal balance of high accuracy and real-time throughput for video/camera workflows."
        },
        {
            "model": "DeepLabV3+ (ResNet-50 Fine-Tuned)",
            "model_id": "deeplabv3_finetuned",
            "iou": 0.6017,
            "iou_std": 0.0013,
            "dice": 0.7514,
            "dice_std": 0.0010,
            "precision": 0.7254,
            "recall": 0.7792,
            "cldice": 0.7796,
            "f1_2px": 0.8782,
            "fps": 44.5,
            "latency_ms": 22.5,
            "vram_gb": 0.97,
            "params": "41.99 M",
            "resolution": "448 x 448",
            "best_for": "recall",
            "image_score": 9.7,
            "video_score": 8.0,
            "image_desc_vi": "Mở khóa và tinh chỉnh toàn bộ ResNet-50 ở 448×448: Global IoU đạt 60.17 ± 0.13% (+6.95 pp so với Frozen), Dice 75.14%, clDice 77.96%, 2px-F1 87.82%.",
            "image_desc_en": "Fully fine-tuned ResNet-50 at 448×448: Global IoU reaches 60.17 ± 0.13% (+6.95 pp over Frozen), Dice 75.14%, clDice 77.96%, 2px-F1 87.82%.",
            "video_desc_vi": "Tốc độ 44.5 FPS trên T4 GPU (độ trễ 22.5 ms), sử dụng 41.99M tham số và 0.97 GB VRAM cho mô-đun ASPP đa tỉ lệ.",
            "video_desc_en": "44.5 FPS on T4 GPU (22.5 ms latency), requiring 41.99M parameters and 0.97 GB VRAM for the multi-scale ASPP decoder.",
            "recommendation_vi": "Độ ổn định giữa các seed cao nhất (std 0.13%), phù hợp phân tích ảnh tĩnh khi có GPU mạnh.",
            "recommendation_en": "Lowest cross-seed variance (std 0.13%), well suited for static image inspection on dedicated GPUs."
        },
        {
            "model": "Attention U-Net (ResNet-34)",
            "model_id": "attention_unet_r34",
            "iou": 0.5984,
            "iou_std": 0.0059,
            "dice": 0.7487,
            "dice_std": 0.0046,
            "precision": 0.7221,
            "recall": 0.7774,
            "cldice": 0.7495,
            "f1_2px": 0.8600,
            "fps": 98.2,
            "latency_ms": 10.2,
            "vram_gb": 0.67,
            "params": "24.52 M",
            "resolution": "448 x 448",
            "best_for": "video",
            "image_score": 9.4,
            "video_score": 9.7,
            "image_desc_vi": "Tích hợp cổng Attention trên Skip Connections (scSE): Global IoU 59.84 ± 0.59%, Dice 74.87%, tương đương U-Net R34 nhưng phương sai giữa các seed cao hơn.",
            "image_desc_en": "Integrates scSE attention gates on skip connections: Global IoU 59.84 ± 0.59%, Dice 74.87%, closely matching U-Net R34 with slightly higher seed variance.",
            "video_desc_vi": "Tốc độ cao 98.2 FPS (độ trễ 10.2 ms, 0.67 GB VRAM), đáp ứng tốt luồng video thời gian thực.",
            "video_desc_en": "High throughput at 98.2 FPS (10.2 ms latency, 0.67 GB VRAM), well suited for real-time video streams.",
            "recommendation_vi": "Phương án thay thế tiệm cận U-Net ResNet-34 cho các ứng dụng ưu tiên tốc độ cao.",
            "recommendation_en": "Close real-time alternative to U-Net ResNet-34 with attention-gated skip connections."
        },
        {
            "model": "DeepCrack (VGG16-BN)",
            "model_id": "deepcrack_vgg16",
            "iou": 0.5931,
            "iou_std": 0.0019,
            "dice": 0.7446,
            "dice_std": 0.0015,
            "precision": 0.7255,
            "recall": 0.7647,
            "cldice": 0.7581,
            "f1_2px": 0.8606,
            "fps": 65.9,
            "latency_ms": 15.2,
            "vram_gb": 0.50,
            "params": "14.73 M",
            "resolution": "448 x 448",
            "best_for": "balanced",
            "image_score": 9.3,
            "video_score": 8.8,
            "image_desc_vi": "Kiến trúc chuyên biệt cho vết nứt với giám sát đa tầng (Deep Supervision): Global IoU 59.31 ± 0.19%, Dice 74.46%, chỉ 14.73M tham số.",
            "image_desc_en": "Dedicated crack architecture with multi-scale side supervision: Global IoU 59.31 ± 0.19%, Dice 74.46%, with only 14.73M parameters.",
            "video_desc_vi": "Đạt 65.9 FPS trên T4 GPU (độ trễ 15.2 ms, 0.50 GB VRAM), gọn nhẹ và ổn định.",
            "video_desc_en": "65.9 FPS on T4 GPU (15.2 ms latency, 0.50 GB VRAM), compact and stable across seeds.",
            "recommendation_vi": "Kiến trúc chuyên biệt vết nứt nhẹ (14.73M params), phù hợp làm mốc đối chứng học thuật.",
            "recommendation_en": "Lightweight crack-specific architecture (14.73M params) serving as a strong domain baseline."
        },
        {
            "model": "Compact U-Net (Scratch)",
            "model_id": "compact_unet",
            "iou": 0.5633,
            "iou_std": 0.0031,
            "dice": 0.7206,
            "dice_std": 0.0025,
            "precision": 0.6955,
            "recall": 0.7478,
            "cldice": 0.7180,
            "f1_2px": 0.8147,
            "fps": 84.0,
            "latency_ms": 11.9,
            "vram_gb": 0.38,
            "params": "7.76 M",
            "resolution": "448 x 448",
            "best_for": "video",
            "image_score": 8.4,
            "video_score": 9.4,
            "image_desc_vi": "U-Net thu gọn huấn luyện từ đầu (7.76M params) ở 448×448: Global IoU 56.33 ± 0.31%, Dice 72.06%. Không dùng trọng số ImageNet nên kém các mô hình pretrained ~3.4 pp IoU.",
            "image_desc_en": "Compact U-Net trained from scratch (7.76M params) at 448×448: Global IoU 56.33 ± 0.31%, Dice 72.06%, trailing ImageNet-pretrained encoders by ~3.4 pp IoU.",
            "video_desc_vi": "Tốc độ 84.0 FPS (độ trễ 11.9 ms), VRAM thấp nhất (0.38 GB), phù hợp thiết bị biên tài nguyên hạn chế.",
            "video_desc_en": "84.0 FPS (11.9 ms latency) with the smallest VRAM footprint (0.38 GB), suitable for memory-constrained edge devices.",
            "recommendation_vi": "Phù hợp phần cứng giới hạn VRAM (0.38 GB) hoặc làm mốc đối chứng không dùng Transfer Learning.",
            "recommendation_en": "Recommended for VRAM-constrained hardware (0.38 GB) or as a from-scratch baseline."
        },
        {
            "model": "DeepLabV3+ (ResNet-50 Frozen)",
            "model_id": "deeplabv3_frozen",
            "iou": 0.5322,
            "iou_std": 0.0033,
            "dice": 0.6947,
            "dice_std": 0.0028,
            "precision": 0.6789,
            "recall": 0.7112,
            "cldice": 0.6789,
            "f1_2px": 0.7744,
            "fps": 41.0,
            "latency_ms": 24.4,
            "vram_gb": 0.65,
            "params": "41.99 M",
            "resolution": "448 x 448",
            "best_for": "ablation",
            "image_score": 7.4,
            "video_score": 7.5,
            "image_desc_vi": "Thử nghiệm đối chứng đóng băng ResNet-50: Global IoU giảm còn 53.22 ± 0.33% (-6.95 pp so với Fine-Tuned), khẳng định cần fine-tune toàn bộ backbone cho miền nứt bê tông.",
            "image_desc_en": "Frozen ImageNet ResNet-50 ablation: Global IoU drops to 53.22 ± 0.33% (-6.95 pp vs Fine-Tuned), proving end-to-end fine-tuning is essential for crack textures.",
            "video_desc_vi": "Tốc độ 41.0 FPS (24.4 ms, 0.65 GB VRAM) nhưng độ chính xác thấp hơn rõ rệt bản Fine-Tuned.",
            "video_desc_en": "41.0 FPS (24.4 ms, 0.65 GB VRAM) with markedly lower segmentation accuracy than Fine-Tuned.",
            "recommendation_vi": "Mô hình đối chứng Ablation chứng minh giá trị của Fine-tuning toàn bộ backbone.",
            "recommendation_en": "Ablation reference quantifying the +6.95 pp IoU gain from full backbone fine-tuning."
        },
        {
            "model": "Sobel + Otsu (Cổ điển — CPU)",
            "model_id": "sobel",
            "iou": 0.0587,
            "iou_std": 0.0,
            "dice": 0.1109,
            "dice_std": 0.0,
            "precision": 0.0647,
            "recall": 0.3884,
            "cldice": 0.1252,
            "f1_2px": 0.2220,
            "fps": 527.2,
            "latency_ms": 1.9,
            "vram_gb": 0.0,
            "params": "N/A",
            "resolution": "448 x 448",
            "best_for": "filter",
            "image_score": 2.5,
            "video_score": 7.0,
            "image_desc_vi": "Baseline xử lý ảnh cổ điển trên 1,624 ảnh kiểm thử: Global IoU chỉ 5.87%, Precision 6.47% do nhầm lẫn vân đá, rêu mốc và bóng râm thành vết nứt.",
            "image_desc_en": "Classical edge baseline on 1,624 test images: Global IoU is only 5.87% (Precision 6.47%) because surface aggregate, stains, and shadows trigger false edges.",
            "video_desc_vi": "Siêu nhanh trên CPU (~527.2 CPU FPS, độ trễ 1.9 ms, không cần GPU). Chỉ phù hợp làm bộ lọc sơ bộ hoặc mốc đối chứng học thuật.",
            "video_desc_en": "Ultra-fast on CPU (~527.2 CPU FPS, 1.9 ms latency, zero GPU). Only suitable as an academic baseline or coarse pre-filter.",
            "recommendation_vi": "Không dùng cho đánh giá kết cấu; chỉ làm mốc so sánh cổ điển (Classical Baseline).",
            "recommendation_en": "Not suitable for structural screening; use strictly as a classical edge-detection baseline."
        }
    ]
    return JSONResponse({"success": True, "data": benchmark_data})

# Serve static frontend files
frontend_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.exists(frontend_path):
    no_cache_headers = {
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0"
    }

    @app.get("/static/assets/{filename:path}")
    async def read_asset(filename: str):
        asset_file = os.path.join(frontend_path, "assets", filename)
        if os.path.exists(asset_file):
            return FileResponse(asset_file, headers=no_cache_headers)
        raise HTTPException(status_code=404, detail="Asset not found")

    app.mount("/static", StaticFiles(directory=frontend_path), name="static")


    @app.get("/style.css")
    async def read_css():
        return FileResponse(os.path.join(frontend_path, "style.css"), media_type="text/css", headers=no_cache_headers)

    @app.get("/script.js")
    async def read_js():
        return FileResponse(os.path.join(frontend_path, "script.js"), media_type="application/javascript", headers=no_cache_headers)

    @app.get("/")
    async def read_index():
        index_file = os.path.join(frontend_path, "index.html")
        if os.path.exists(index_file):
            return FileResponse(index_file, headers=no_cache_headers)
        return HTMLResponse("<h1>CrackVision Server is Running!</h1>")
