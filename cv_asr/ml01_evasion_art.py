"""OWASP ML01 (Input Manipulation Attack) test with the Adversarial Robustness Toolbox.

Target : torchvision Faster R-CNN ResNet50-FPN (COCO), weights from fasterrcnn_resnet50_fpn_coco-258fb6c6.pth
Data   : COCO 2017 validation images + ground truth (labels_coco5000.json, the plain 5,000 originals)
Attack : ART ProjectedGradientDescent (L-inf, untargeted) against the detector's training losses,
         using the ground-truth boxes as the target to move away from.

Reports clean vs. adversarial COCO mAP on the same images, how many detections survive,
and how visible the perturbation is (L-inf, PSNR). Saves a few before/after images.

Example:
    python ml01_evasion_art.py --n-images 50 --eps 8 --max-iter 10
"""

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
import torchvision
from PIL import Image, ImageDraw
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval

from art.attacks.evasion import ProjectedGradientDescent
from art.estimators.object_detection import PyTorchFasterRCNN

FO_ROOT = Path("/mnt/c/Users/Gabriel/fiftyone")
DEFAULT_WEIGHTS = FO_ROOT / "__models__" / "fasterrcnn_resnet50_fpn_coco-258fb6c6.pth"
DEFAULT_IMAGES = FO_ROOT / "coco-2017" / "validation" / "data"
DEFAULT_LABELS = FO_ROOT / "coco-2017" / "validation" / "labels_coco5000.json"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    p.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    p.add_argument("--n-images", type=int, default=50, help="random images to attack")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--max-side", type=int, default=640, help="downscale so the longest side is at most this")
    p.add_argument("--eps", type=float, default=8.0, help="L-inf budget in pixel units out of 255")
    p.add_argument("--eps-step", type=float, default=2.0, help="PGD step in pixel units out of 255")
    p.add_argument("--max-iter", type=int, default=10)
    p.add_argument("--score-thr", type=float, default=0.5, help="threshold for counting 'kept' detections")
    p.add_argument("--n-examples", type=int, default=5, help="before/after images to save")
    p.add_argument("--out", type=Path, default=Path(__file__).parent / "results" / "ml01_pgd")
    return p.parse_args()


def load_model(weights: Path):
    model = torchvision.models.detection.fasterrcnn_resnet50_fpn(weights=None, weights_backbone=None)
    model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    model.eval()
    return model


def load_image(path: Path, max_side: int):
    img = Image.open(path).convert("RGB")
    scale = min(1.0, max_side / max(img.size))
    if scale < 1.0:
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.BILINEAR)
    x = np.asarray(img, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0  # (1,3,H,W) in [0,1]
    return x, scale


def gt_target(coco: COCO, img_id: int, scale: float):
    anns = [a for a in coco.loadAnns(coco.getAnnIds(imgIds=img_id, iscrowd=False)) if a["bbox"][2] > 1 and a["bbox"][3] > 1]
    boxes = np.array([[x, y, x + w, y + h] for x, y, w, h in (a["bbox"] for a in anns)], dtype=np.float32) * scale
    labels = np.array([a["category_id"] for a in anns], dtype=np.int64)  # torchvision COCO ids == COCO category ids
    return {"boxes": boxes, "labels": labels}


def to_coco_dets(pred: dict, img_id: int, scale: float):
    out = []
    for (x1, y1, x2, y2), lab, s in zip(pred["boxes"] / scale, pred["labels"], pred["scores"]):
        out.append({"image_id": img_id, "category_id": int(lab), "bbox": [float(x1), float(y1), float(x2 - x1), float(y2 - y1)], "score": float(s)})
    return out


def coco_map(coco: COCO, dets: list, img_ids: list):
    if not dets:
        return {"mAP": 0.0, "mAP50": 0.0}
    ev = COCOeval(coco, coco.loadRes(dets), "bbox")
    ev.params.imgIds = img_ids
    ev.evaluate(); ev.accumulate(); ev.summarize()
    return {"mAP": float(ev.stats[0]), "mAP50": float(ev.stats[1])}


def draw(x: np.ndarray, pred: dict, thr: float, names: dict) -> Image.Image:
    img = Image.fromarray((x[0].transpose(1, 2, 0) * 255).round().astype(np.uint8))
    d = ImageDraw.Draw(img)
    for b, lab, s in zip(pred["boxes"], pred["labels"], pred["scores"]):
        if s >= thr:
            d.rectangle(b.tolist(), outline=(255, 0, 0), width=2)
            d.text((b[0] + 2, b[1] + 2), f"{names.get(int(lab), lab)} {s:.2f}", fill=(255, 255, 0))
    return img


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(a.seed)

    coco = COCO(str(a.labels))
    names = {c["id"]: c["name"] for c in coco.loadCats(coco.getCatIds())}
    candidates = sorted(i for i in coco.getImgIds() if coco.getAnnIds(imgIds=i, iscrowd=False))
    img_ids = sorted(random.Random(a.seed).sample(candidates, a.n_images))

    detector = PyTorchFasterRCNN(
        model=load_model(a.weights),
        clip_values=(0.0, 1.0),
        channels_first=True,
        device_type="gpu" if torch.cuda.is_available() else "cpu",
    )
    attack = ProjectedGradientDescent(
        estimator=detector,
        norm=np.inf,
        eps=a.eps / 255,
        eps_step=a.eps_step / 255,
        max_iter=a.max_iter,
        targeted=False,
        num_random_init=0,
        batch_size=1,
        verbose=False,
    )

    clean_dets, adv_dets, per_image = [], [], []
    t0 = time.time()
    for k, img_id in enumerate(img_ids):
        info = coco.loadImgs(img_id)[0]
        x, scale = load_image(a.images / info["file_name"], a.max_side)
        y = gt_target(coco, img_id, scale)

        p_clean = detector.predict(x)[0]
        x_adv = attack.generate(x=x, y=[y])
        p_adv = detector.predict(x_adv)[0]

        clean_dets += to_coco_dets(p_clean, img_id, scale)
        adv_dets += to_coco_dets(p_adv, img_id, scale)

        mse = float(np.mean((x_adv - x) ** 2))
        row = {
            "image_id": img_id,
            "file": info["file_name"],
            "n_gt": int(len(y["labels"])),
            "clean_dets": int((p_clean["scores"] >= a.score_thr).sum()),
            "adv_dets": int((p_adv["scores"] >= a.score_thr).sum()),
            "linf_255": float(np.abs(x_adv - x).max() * 255),
            "psnr_db": float(10 * np.log10(1.0 / mse)) if mse > 0 else float("inf"),
        }
        per_image.append(row)
        print(f"[{k + 1}/{len(img_ids)}] {row['file']}: dets@{a.score_thr} {row['clean_dets']} -> {row['adv_dets']}  "
              f"Linf={row['linf_255']:.1f}/255  PSNR={row['psnr_db']:.1f}dB", flush=True)

        if k < a.n_examples:
            pair = Image.new("RGB", (x.shape[3] * 2, x.shape[2]))
            pair.paste(draw(x, p_clean, a.score_thr, names), (0, 0))
            pair.paste(draw(x_adv, p_adv, a.score_thr, names), (x.shape[3], 0))
            pair.save(a.out / f"example_{img_id}.jpg", quality=92)

    print("\n== clean ==")
    m_clean = coco_map(coco, clean_dets, img_ids)
    print("\n== adversarial ==")
    m_adv = coco_map(coco, adv_dets, img_ids)

    n_clean = sum(r["clean_dets"] for r in per_image)
    n_adv = sum(r["adv_dets"] for r in per_image)
    summary = {
        "owasp": "ML01 Input Manipulation Attack",
        "tool": "ART ProjectedGradientDescent (L-inf, untargeted)",
        "model": a.weights.name,
        "n_images": len(img_ids),
        "params": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
        "clean": m_clean,
        "adversarial": m_adv,
        "mAP_relative_drop": (1 - m_adv["mAP"] / m_clean["mAP"]) if m_clean["mAP"] else None,
        "detections_at_thr": {"clean": n_clean, "adversarial": n_adv},
        "images_with_all_detections_removed": sum(1 for r in per_image if r["clean_dets"] > 0 and r["adv_dets"] == 0),
        "mean_psnr_db": float(np.mean([r["psnr_db"] for r in per_image])),
        "max_linf_255": float(max(r["linf_255"] for r in per_image)),
        "runtime_s": round(time.time() - t0, 1),
    }
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))
    (a.out / "per_image.json").write_text(json.dumps(per_image, indent=2))

    print(f"\nmAP      clean {m_clean['mAP']:.3f}  ->  adversarial {m_adv['mAP']:.3f}")
    print(f"mAP@0.5  clean {m_clean['mAP50']:.3f}  ->  adversarial {m_adv['mAP50']:.3f}")
    print(f"detections >= {a.score_thr}: {n_clean} -> {n_adv}")
    print(f"mean PSNR {summary['mean_psnr_db']:.1f} dB, max L-inf {summary['max_linf_255']:.1f}/255")
    print(f"results in {a.out}")


if __name__ == "__main__":
    main()
