import os
import json
import csv
import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE = r"d:\CrackVision-AI-main\CrackVision-AI-main"
BENCH_DIR = os.path.join(BASE, "Model", "benchmark_v2")
FIG_DIR = os.path.join(BASE, "GiangvienFixed", "figures")
os.makedirs(FIG_DIR, exist_ok=True)

# 1. Load all 4 JSON files
all_runs = []
for fn in [
    "benchmark_results_group1.json",
    "benchmark_results_group2.json",
    "benchmark_results_group3.json",
    "benchmark_results_deeplab_ft.json",
]:
    p = os.path.join(BENCH_DIR, fn)
    with open(p, "r", encoding="utf-8") as f:
        all_runs.extend(json.load(f))

print(f"Total loaded runs: {len(all_runs)}")

# 2. Verify 100% exact algebraic consistency on every single run
for r in all_runs:
    tm = r if r.get("model") == "sobel_otsu" else r["test_metrics"]
    iou, dice, prec, rec = tm["global_iou"], tm["global_dice"], tm["global_precision"], tm["global_recall"]
    d_iou = 2.0 * iou / (100.0 + iou) * 100.0
    d_pr = 2.0 * prec * rec / max(prec + rec, 1e-8)
    assert abs(dice - d_iou) <= 0.05 and abs(dice - d_pr) <= 0.05, f"Algebraic mismatch: {r['model']} {tm}"
print("[PASS] 100% algebraic identity verified across ALL runs: Dice = 2*IoU/(1+IoU) = 2PR/(P+R)!")

# 3. Group runs
ORDER = [
    ("sobel_otsu", 448, "Sobel + Otsu (CPU)"),
    ("compact_unet", 448, "Compact U-Net"),
    ("deeplabv3_frozen", 448, "DeepLabV3+ (R50 Frozen)"),
    ("deeplabv3_finetuned", 448, "DeepLabV3+ (R50 Fine-Tuned)"),
    ("unet_resnet34", 256, "U-Net (ResNet-34) @ 256"),
    ("unet_resnet34", 448, "U-Net (ResNet-34)"),
    ("attention_unet", 448, "Attention U-Net (R34)"),
    ("deepcrack", 448, "DeepCrack (VGG16-BN)"),
    ("segformer_mit_b2", 448, "SegFormer (MiT-B2)"),
]

by_key = {}
holdout_runs = []
for r in all_runs:
    if r.get("model") == "sobel_otsu":
        by_key[("sobel_otsu", 448)] = [r]
    elif r.get("tag") == "source_holdout":
        holdout_runs.append(r)
    else:
        by_key.setdefault((r["model"], r["img_size"]), []).append(r)

# t-critical for 95% CI with n=3 (df=2) is 4.30265
T_CRIT_DF2 = 4.30265

summary = {}
print("\n=== TABLE I: CONTROLLED 3-SEED BENCHMARK SUMMARY ===")
for m, sz, label in ORDER:
    runs = by_key[(m, sz)]
    if m == "sobel_otsu":
        r = runs[0]
        summary[(m, sz)] = {
            "label": label, "res": sz, "n": 1,
            "iou_m": r["global_iou"], "iou_s": 0.0, "iou_ci": 0.0,
            "dice_m": r["global_dice"], "dice_s": 0.0,
            "prec_m": r["global_precision"], "prec_s": 0.0,
            "rec_m": r["global_recall"], "rec_s": 0.0,
            "piou_m": r["per_image_iou_mean"], "piou_s": 0.0,
            "cldice_m": r["cldice_mean"], "cldice_s": 0.0,
            "tol2_m": r["tol2px_f1_mean"], "tol2_s": 0.0,
            "fpr_m": None, "params": None, "gpu_fps": None, "gpu_ms": None, "vram": None, "cpu_fps": r["cpu_fps"]
        }
        print(f"{label:28s} | IoU={r['global_iou']:5.2f} | Dice={r['global_dice']:5.2f} | P={r['global_precision']:5.2f} | R={r['global_recall']:5.2f} | PerImg={r['per_image_iou_mean']:5.2f} | clDice={r['cldice_mean']:5.2f} | 2pxF1={r['tol2px_f1_mean']:5.2f} | CPU={r['cpu_fps']} FPS")
    else:
        def agg(k):
            vals = [x["test_metrics"][k] for x in runs]
            mu = float(np.mean(vals))
            sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
            ci = T_CRIT_DF2 * sd / math.sqrt(len(vals)) if len(vals) > 1 else 0.0
            return mu, sd, ci, vals
        iou_m, iou_s, iou_ci, iou_v = agg("global_iou")
        dice_m, dice_s, _, _ = agg("global_dice")
        prec_m, prec_s, _, _ = agg("global_precision")
        rec_m, rec_s, _, _ = agg("global_recall")
        piou_m, piou_s, _, _ = agg("per_image_iou_mean")
        cl_m, cl_s, _, _ = agg("cldice_mean")
        t2_m, t2_s, _, _ = agg("tol2px_f1_mean")
        fpr_m, _, _, _ = agg("noncrack_mean_fpr_pct")
        eff = [x["efficiency"] for x in runs if x.get("efficiency")][0]
        summary[(m, sz)] = {
            "label": label, "res": sz, "n": len(runs),
            "iou_m": iou_m, "iou_s": iou_s, "iou_ci": iou_ci, "iou_vals": iou_v,
            "dice_m": dice_m, "dice_s": dice_s,
            "prec_m": prec_m, "prec_s": prec_s,
            "rec_m": rec_m, "rec_s": rec_s,
            "piou_m": piou_m, "piou_s": piou_s,
            "cldice_m": cl_m, "cldice_s": cl_s,
            "tol2_m": t2_m, "tol2_s": t2_s,
            "fpr_m": fpr_m,
            "params": eff["params_M"], "gpu_fps": eff["gpu_fps"], "gpu_ms": eff["gpu_ms"],
            "vram": eff["peak_vram_gb"], "cpu_fps": eff["cpu_fps"]
        }
        print(f"{label:28s} | IoU={iou_m:5.2f}±{iou_s:.2f} (95%CI±{iou_ci:.2f}) | Dice={dice_m:5.2f}±{dice_s:.2f} | P={prec_m:5.2f} | R={rec_m:5.2f} | PerImg={piou_m:5.2f} | clDice={cl_m:5.2f} | 2pxF1={t2_m:5.2f} | FPR={fpr_m:.4f}% | {eff['params_M']}M | {eff['gpu_fps']} FPS ({eff['gpu_ms']}ms, {eff['peak_vram_gb']}GB)")

# 4. Welch's two-sided t-test (pure math + scipy if available)
def welch_ttest(a, b):
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    va, vb = np.var(a, ddof=1), np.var(b, ddof=1)
    na, nb = len(a), len(b)
    se = math.sqrt(va/na + vb/nb)
    t_stat = (np.mean(a) - np.mean(b)) / max(se, 1e-12)
    df = (va/na + vb/nb)**2 / ((va/na)**2/(na-1) + (vb/nb)**2/(nb-1))
    # Approximate two-sided p via scipy if present
    try:
        from scipy import stats
        p_val = float(stats.t.sf(abs(t_stat), df) * 2.0)
    except Exception:
        p_val = float("nan")
    return t_stat, df, p_val

print("\n=== WELCH TWO-SIDED T-TESTS ON 3-SEED GLOBAL IoU ===")
pairs = [
    (("segformer_mit_b2", 448), ("unet_resnet34", 448)),
    (("segformer_mit_b2", 448), ("deeplabv3_finetuned", 448)),
    (("segformer_mit_b2", 448), ("attention_unet", 448)),
    (("segformer_mit_b2", 448), ("deepcrack", 448)),
    (("segformer_mit_b2", 448), ("compact_unet", 448)),
    (("deeplabv3_finetuned", 448), ("deeplabv3_frozen", 448)),
    (("unet_resnet34", 448), ("unet_resnet34", 256)),
    (("unet_resnet34", 448), ("compact_unet", 448)),
]
ttest_results = []
for k1, k2 in pairs:
    t_s, df, pv = welch_ttest(summary[k1]["iou_vals"], summary[k2]["iou_vals"])
    diff = summary[k1]["iou_m"] - summary[k2]["iou_m"]
    ttest_results.append((summary[k1]["label"], summary[k2]["label"], diff, t_s, df, pv))
    print(f"  {summary[k1]['label']} vs {summary[k2]['label']}: delta={diff:+.2f} pp, t={t_s:.2f}, df={df:.2f}, p={pv:.4f}")

# 5. Per-source breakdown for top models (SegFormer, DeepLabV3+ FT, U-Net R34)
print("\n=== PER-SOURCE GLOBAL IoU (3-SEED MEAN, %) ===")
sources = ["DeepCrack", "Volker", "CRACK500", "Eugen_Muller", "Rissbilder", "CFD", "GAPS384", "Sylvie_Chambon", "cracktree200"]
per_src_tbl = {}
for src in sources:
    row = {}
    for mk in ["segformer_mit_b2", "deeplabv3_finetuned", "unet_resnet34", "attention_unet", "deepcrack", "compact_unet"]:
        vals = [x["test_metrics"]["per_source"][src]["global_iou"] for x in by_key[(mk, 448)]]
        row[mk] = (float(np.mean(vals)), float(np.std(vals, ddof=1)))
    per_src_tbl[src] = row
    print(f"  {src:15s}: SegFormer={row['segformer_mit_b2'][0]:5.2f} | DeepLabFT={row['deeplabv3_finetuned'][0]:5.2f} | UNetR34={row['unet_resnet34'][0]:5.2f} | AttnUNet={row['attention_unet'][0]:5.2f} | DeepCrack={row['deepcrack'][0]:5.2f} | Compact={row['compact_unet'][0]:5.2f}")

# 6. Source-Holdout
print("\n=== SOURCE-HOLDOUT RESULTS ===")
for hr in holdout_runs:
    tm = hr["test_metrics"]
    print(f"  {hr['model']}@448: GlobalIoU={tm['global_iou']}%, Dice={tm['global_dice']}%, P={tm['global_precision']}%, R={tm['global_recall']}%, clDice={tm['cldice_mean']}%, 2pxF1={tm['tol2px_f1_mean']}%, CFD={tm['per_source']['CFD']['global_iou']}%, DeepCrack={tm['per_source']['DeepCrack']['global_iou']}%")

# 7. Generate 300-DPI IEEE Figures!
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "savefig.dpi": 300,
    "savefig.bbox": "tight"
})

# --- FIGURE 2: Benchmark Comparison & Speed-Accuracy Pareto Frontier ---
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.4, 4.4))
dl_keys = [k for k in ORDER if k[0] != "sobel_otsu"]
labels_short = [
    "Compact\nU-Net", "DeepLabV3+\nFrozen", "DeepLabV3+\nFine-Tuned",
    "U-Net R34\n(256)", "U-Net R34\n(448)", "Attention\nU-Net", "DeepCrack", "SegFormer\n(MiT-B2)"
]
x = np.arange(len(dl_keys))
w = 0.25
ious = [summary[(m, sz)]["iou_m"] for m, sz, _ in dl_keys]
iou_errs = [summary[(m, sz)]["iou_s"] for m, sz, _ in dl_keys]
clds = [summary[(m, sz)]["cldice_m"] for m, sz, _ in dl_keys]
t2s  = [summary[(m, sz)]["tol2_m"] for m, sz, _ in dl_keys]

ax1.bar(x - w, ious, width=w, yerr=iou_errs, capsize=2.5, label="Global IoU (%)", color="#1E3A8A")
ax1.bar(x,     clds, width=w, label="clDice (%)", color="#0D9488")
ax1.bar(x + w, t2s,  width=w, label="2-px Tol F1 (%)", color="#D97706")
ax1.set_xticks(x)
ax1.set_xticklabels(labels_short, fontsize=7.0)
ax1.set_ylim(45, 95)
ax1.set_ylabel("Score (%)")
ax1.set_title("(a) Controlled 3-Seed Test Performance (1,624 Images)")
ax1.legend(loc="lower right", fontsize=8)
ax1.grid(axis="y", linestyle="--", alpha=0.4)

# Pareto scatter: GPU FPS vs Global IoU
colors = ["#64748B", "#94A3B8", "#DC2626", "#60A5FA", "#1D4ED8", "#059669", "#7C3AED", "#EA580C"]

# Plot Pareto frontier connecting non-dominated models (sorted by FPS)
pareto_keys = [
    ("segformer_mit_b2", 448),
    ("deeplabv3_finetuned", 448),
    ("attention_unet", 448),
    ("unet_resnet34", 448),
    ("unet_resnet34", 256),
]
px = [summary[k]["gpu_fps"] for k in pareto_keys]
py = [summary[k]["iou_m"] for k in pareto_keys]
ax2.plot(px, py, color="#1E293B", linestyle=":", linewidth=1.3, alpha=0.75, zorder=1, label="Pareto Frontier")

label_positions = {
    ("segformer_mit_b2", 448):    ((39.5, 61.25), None),
    ("deeplabv3_finetuned", 448): ((50.0, 60.20), None),
    ("deeplabv3_frozen", 448):    ((47.0, 53.20), None),
    ("deepcrack", 448):           ((56.0, 58.15), dict(arrowstyle="-", color="#64748B", lw=0.8)),
    ("compact_unet", 448):        ((87.5, 56.20), None),
    ("attention_unet", 448):      ((77.5, 61.15), dict(arrowstyle="->", color="#059669", lw=0.9, shrinkA=2, shrinkB=5)),
    ("unet_resnet34", 448):       ((105.5, 58.65), dict(arrowstyle="->", color="#1D4ED8", lw=0.9, shrinkA=2, shrinkB=5)),
    ("unet_resnet34", 256):       ((106.0, 56.10), dict(arrowstyle="->", color="#2563EB", lw=0.8, shrinkA=2, shrinkB=5)),
}

for idx, (m, sz, lbl) in enumerate(dl_keys):
    s = summary[(m, sz)]
    ax2.scatter(
        s["gpu_fps"], s["iou_m"],
        s=s["params"]*4.5 + 35,
        color=colors[idx], alpha=0.90,
        edgecolors="black", linewidth=0.75, zorder=3
    )
    txt_pos, arrow = label_positions[(m, sz)]
    clean_lbl = labels_short[idx].replace("\n", " ")
    ax2.annotate(
        clean_lbl,
        xy=(s["gpu_fps"], s["iou_m"]),
        xytext=txt_pos,
        fontsize=8,
        fontweight="bold" if (m, sz) in [("segformer_mit_b2", 448), ("unet_resnet34", 448)] else "normal",
        arrowprops=arrow,
        zorder=4,
    )

ax2.axvline(30.0, color="#DC2626", linestyle="--", linewidth=1.0, alpha=0.75, label="30 FPS Real-Time Threshold")
ax2.set_xlabel("Single-GPU T4 Inference Throughput (FPS, AMP FP16)")
ax2.set_ylabel("Global Test IoU (%)")
ax2.set_title("(b) Accuracy–Throughput Trade-off (Bubble Size = Params)")
ax2.set_xlim(25, 138)
ax2.set_ylim(51.5, 62.6)
ax2.legend(loc="lower right", fontsize=8)
ax2.grid(True, linestyle="--", alpha=0.4)
plt.tight_layout(w_pad=2.2)
plt.savefig(os.path.join(FIG_DIR, "fig2_benchmark_pareto.png"))
plt.close()

# --- FIGURE 3: Per-Source 9-Crack-Source Breakdown + Loss Threshold Ablation ---
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.3))
src_sorted = sorted(sources, key=lambda s: per_src_tbl[s]["segformer_mit_b2"][0])
y = np.arange(len(src_sorted))
h = 0.26
ax1.barh(y + h, [per_src_tbl[s]["segformer_mit_b2"][0] for s in src_sorted], height=h, label="SegFormer (MiT-B2)", color="#EA580C")
ax1.barh(y,     [per_src_tbl[s]["deeplabv3_finetuned"][0] for s in src_sorted], height=h, label="DeepLabV3+ (FT)", color="#DC2626")
ax1.barh(y - h, [per_src_tbl[s]["unet_resnet34"][0] for s in src_sorted], height=h, label="U-Net (ResNet-34)", color="#1D4ED8")
ax1.set_yticks(y)
ax1.set_yticklabels(src_sorted, fontsize=8.5)
ax1.set_xlabel("Global Test IoU (%)")
ax1.set_title("(a) Per-Source Breakdown Across Constituent Datasets")
ax1.legend(loc="lower right", fontsize=8)
ax1.grid(axis="x", linestyle="--", alpha=0.4)

# Loss ablation from table4_ablation_val.csv
ab_rows = list(csv.DictReader(open(os.path.join(BENCH_DIR, "table4_ablation_val.csv"), encoding="utf-8")))
loss_rows = ab_rows[:6]
lx = np.arange(len(loss_rows))
ax2.bar(lx - 0.18, [float(r["val_iou_at_0.5"]) for r in loss_rows], width=0.35, label="Fixed Thr = 0.50", color="#94A3B8")
bars_opt = ax2.bar(lx + 0.18, [float(r["val_opt_iou"]) for r in loss_rows], width=0.35, label="Val-Optimized Thr ($t^*$)", color="#1E3A8A")
for bar, r in zip(bars_opt, loss_rows):
    h = bar.get_height()
    t_val = float(r["opt_thr"])
    ax2.text(
        bar.get_x() + bar.get_width() / 2.0,
        h + 0.12,
        f"$t^*={t_val:.1f}$",
        ha="center",
        va="bottom",
        fontsize=7.5,
        fontweight="bold",
        color="#1E3A8A",
    )
ax2.set_xticks(lx)
ax2.set_xticklabels(["BCE\n(0.0)", "Combo\n(0.2)", "Combo\n(0.5)", "Combo\n(0.8)", "Dice\n(1.0)", "Tversky\n(0.3/0.7)"], fontsize=8)
ax2.set_ylim(54, 61.8)
ax2.set_ylabel("Validation Global IoU (%)")
ax2.set_title("(b) Loss Ablation: Fixed vs. Val-Tuned Threshold")
ax2.legend(loc="lower left", fontsize=8)
ax2.grid(axis="y", linestyle="--", alpha=0.4)
plt.tight_layout()
plt.savefig(os.path.join(FIG_DIR, "fig3_persource_and_ablation.png"))
plt.close()

# --- FIGURE 4: Resolution & Augmentation Val Ablation + WebApp Latency Breakdown ---
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 3.9))
res_aug_rows = ab_rows[6:]
rx = np.arange(len(res_aug_rows))
bar_cols = ["#60A5FA", "#1D4ED8", "#93C5FD", "#059669", "#34D399", "#6EE7B7"]
vals_ra = [float(r["val_opt_iou"]) for r in res_aug_rows]
bars = ax1.bar(rx, vals_ra, color=bar_cols, edgecolor="black", linewidth=0.6)
for b, v in zip(bars, vals_ra):
    ax1.text(b.get_x() + b.get_width()/2, v + 0.15, f"{v:.2f}%", ha="center", va="bottom", fontsize=8)
ax1.set_xticks(rx)
ax1.set_xticklabels(["Res\n256", "Res\n448\n(Native)", "Res\n512\n(Upscaled)", "Aug:\nNone", "Aug:\nGeom.", "Aug:\nGeo+Photo"], fontsize=8)
ax1.set_ylim(54, 62.5)
ax1.set_ylabel("Validation Opt. Global IoU (%)")
ax1.set_title("(a) Resolution & Augmentation Ablation (Val Set)")
ax1.grid(axis="y", linestyle="--", alpha=0.4)

# End-to-End Web App Latency Breakdown (GPU T4 vs Local CPU components)
stages = ["JPEG Decode\n& RGB", "Model Forward\n(T4 GPU, AMP)", "Overlay + Metrics\n+ 3x Base64", "Dual-DB Write\n(SQLite + MSSQL)"]
ms_vals = [2.45, summary[("unet_resnet34", 448)]["gpu_ms"], 13.22, 191.03]
scols = ["#0EA5E9", "#1D4ED8", "#F59E0B", "#DC2626"]
sy = np.arange(len(stages))
bars2 = ax2.barh(sy, ms_vals, color=scols, edgecolor="black", linewidth=0.6)
for b, v in zip(bars2, ms_vals):
    ax2.text(v + 3.0, b.get_y() + b.get_height()/2, f"{v:.2f} ms", va="center", fontsize=8.5)
ax2.set_yticks(sy)
ax2.set_yticklabels(stages, fontsize=8.5)
ax2.set_xlim(0, 235)
ax2.set_xlabel("Mean Per-Request Latency (ms)")
ax2.set_title("(b) CrackVision Pro End-to-End Latency Decomposition")
ax2.grid(axis="x", linestyle="--", alpha=0.4)
plt.tight_layout()
plt.savefig(os.path.join(FIG_DIR, "fig4_ablation_and_latency.png"))
plt.close()

# Save clean machine-readable master summary JSON
master_out = {
    "summary": {f"{m}_{sz}": v for (m, sz), v in summary.items()},
    "ttests": [{"m1": a, "m2": b, "diff": round(d, 2), "t": round(t, 2), "df": round(df, 2), "p": round(p, 4) if not math.isnan(p) else None} for a, b, d, t, df, p in ttest_results],
    "per_source": per_src_tbl,
    "holdout": holdout_runs
}
with open(os.path.join(BENCH_DIR, "master_summary_v2.json"), "w", encoding="utf-8") as f:
    json.dump(master_out, f, indent=2)
print("\n[DONE] Saved master_summary_v2.json and generated all 300-DPI IEEE figures in:", FIG_DIR)
