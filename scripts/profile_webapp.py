"""
CrackVision Pro - End-to-End Web App Latency Profiling Script
Directly addresses Reviewer C-rr1745 (Section 3i & Question 11):
Breaks down the latency difference between pure model inference FPS (e.g., 34.5 FPS)
and end-to-end web application throughput (~10.7 FPS) across every pipeline stage:
  1. Image Decode & Resize
  2. PyTorch Model Forward Pass (Inference)
  3. Overlay Rendering & Base64 JPEG Encoding
  4. SQLite/SQL Server Record Persistence
"""

import os
import sys
import io
import time
import json
import numpy as np
import torch
from PIL import Image

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(PROJECT_ROOT, "demo", "backend")
sys.path.insert(0, BACKEND_DIR)

from models import get_deep_learning_model
from utils import (
    generate_sample_crack_image,
    predict_deep_learning,
    create_color_overlay,
    calculate_metrics,
    pillow_to_base64,
    numpy_to_base64,
)
from database import init_database, save_record


def profile_pipeline(model_key="unet_resnet34_512", img_size=448, n_warmup=5, n_runs=30):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    init_database()
    model = get_deep_learning_model(model_key, device)

    sample_pil = generate_sample_crack_image().resize((img_size, img_size))
    buf = io.BytesIO()
    sample_pil.save(buf, format="JPEG", quality=90)
    raw_bytes = buf.getvalue()

    # Warmup
    for _ in range(n_warmup):
        pil = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        _ = predict_deep_learning(model, pil, img_size=img_size, threshold=0.5, device=device)

    t_decode, t_infer, t_overlay_b64, t_db, t_total = [], [], [], [], []

    for i in range(n_runs):
        t0 = time.perf_counter()

        # 1. Decode JPEG bytes
        t_s = time.perf_counter()
        img_pil = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        img_np = np.array(img_pil)
        t_decode.append((time.perf_counter() - t_s) * 1000.0)

        # 2. Pure PyTorch Inference
        mask_bin, infer_ms = predict_deep_learning(
            model, img_pil, img_size=img_size, threshold=0.5, device=device
        )
        t_infer.append(infer_ms)

        # 3. Overlay + Metrics + Base64 JPEG Encoding (for HTTP JSON payload)
        t_s = time.perf_counter()
        overlay_np = create_color_overlay(img_np, mask_bin, "#EF4444", 0.55)
        metrics = calculate_metrics(mask_bin, infer_ms, model_key)
        orig_b64 = pillow_to_base64(img_pil)
        ovl_b64 = numpy_to_base64(overlay_np)
        msk_b64 = numpy_to_base64(mask_bin)
        t_overlay_b64.append((time.perf_counter() - t_s) * 1000.0)

        # 4. Database Write (SQLite WAL + optional SQL Server)
        t_s = time.perf_counter()
        rec = {
            "id": f"PROF-{i:04d}",
            "source_type": "profile_test",
            "timestamp": "2026-12-04 12:00:00",
            "model_name": model_key,
            "threshold": 0.5,
            "img_size": img_size,
            "crack_ratio": metrics["crack_ratio"],
            "affected_area": metrics["affected_area"],
            "infer_time": infer_ms,
            "risk_level": metrics["risk_level"],
            "risk_color": metrics["risk_color"],
            "orig_base64": orig_b64,
            "overlay_base64": ovl_b64,
            "mask_base64": msk_b64,
        }
        save_record(rec)
        t_db.append((time.perf_counter() - t_s) * 1000.0)

        t_total.append((time.perf_counter() - t0) * 1000.0)

    def stat(arr):
        return {"mean_ms": round(float(np.mean(arr)), 2), "std_ms": round(float(np.std(arr)), 2)}

    mean_tot = float(np.mean(t_total))
    mean_inf = float(np.mean(t_infer))
    report = {
        "device": device.type.upper(),
        "model_key": model_key,
        "img_size": img_size,
        "n_runs": n_runs,
        "stages": {
            "1_jpeg_decode": stat(t_decode),
            "2_model_inference": stat(t_infer),
            "3_overlay_metrics_base64_encode": stat(t_overlay_b64),
            "4_database_write": stat(t_db),
            "total_end_to_end": stat(t_total),
        },
        "pure_model_fps": round(1000.0 / max(mean_inf, 1e-6), 2),
        "end_to_end_fps": round(1000.0 / max(mean_tot, 1e-6), 2),
    }

    out_path = os.path.join(PROJECT_ROOT, "scripts", "webapp_latency_profile.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
    print(f"\n[SAVED] Latency breakdown profile -> {out_path}")


if __name__ == "__main__":
    profile_pipeline()
