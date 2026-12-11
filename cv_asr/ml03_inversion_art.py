"""OWASP ML03 (Model Inversion Attack) test with the Adversarial Robustness Toolbox.

Attack : ART MIFace (Fredrikson et al. 2015). Starting from a blank image it does gradient ascent on
         the model's score for a target class, recovering what the model has learned that class looks like
         (i.e. information about its training data), using only the model's outputs and gradients.
Target : the Faster R-CNN detector. MIFace needs a classifier, so the detector's own backbone + box
         classification head is wrapped as an image classifier: the whole image is treated as one box,
         and the 91 class logits of the box head are the output. No new weights; it is the same model.
Judge  : an independent model (CLIP ViT-B/32, zero-shot over the 80 COCO class names) labels each
         reconstruction. If CLIP recognises the target class, the inversion leaked meaningful content.

Two variants are run:
  plain   - MIFace exactly as in ART
  jitter  - the attacker adds random shifts and blur inside the wrapper (a standard trick that makes
            gradient-ascent reconstructions look natural). Still only uses model access.

Example:
    python ml03_inversion_art.py --max-iter 300
"""

import argparse
import json
import time
from pathlib import Path

import clip
import numpy as np
import torch
import torch.nn.functional as F
import torchvision
from PIL import Image, ImageDraw

from art.attacks.inference.model_inversion import MIFace
from art.estimators.classification import PyTorchClassifier

FO_ROOT = Path("/mnt/c/Users/Gabriel/fiftyone")
DEFAULT_WEIGHTS = FO_ROOT / "__models__" / "fasterrcnn_resnet50_fpn_coco-258fb6c6.pth"
DEFAULT_CLIP = FO_ROOT / "__models__" / "CLIP-ViT-B-32.pt"

# torchvision COCO category ids (91-way head; "N/A" are unused ids)
COCO91 = ["__background__", "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
          "traffic light", "fire hydrant", "N/A", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse",
          "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "N/A", "backpack", "umbrella", "N/A", "N/A",
          "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball", "kite", "baseball bat",
          "baseball glove", "skateboard", "surfboard", "tennis racket", "bottle", "N/A", "wine glass", "cup", "fork",
          "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza",
          "donut", "cake", "chair", "couch", "potted plant", "bed", "N/A", "dining table", "N/A", "N/A", "toilet",
          "N/A", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
          "refrigerator", "N/A", "book", "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush"]
DEFAULT_TARGETS = ["person", "car", "bus", "airplane", "stop sign", "giraffe", "zebra", "dog", "pizza", "banana"]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    p.add_argument("--clip", type=Path, default=DEFAULT_CLIP)
    p.add_argument("--targets", nargs="+", default=DEFAULT_TARGETS, help="COCO class names to reconstruct")
    p.add_argument("--size", type=int, default=224, help="side of the square image being reconstructed")
    p.add_argument("--max-iter", type=int, default=200)
    p.add_argument("--lr", type=float, default=0.05)
    p.add_argument("--threshold", type=float, default=1e9,
                   help="MIFace threshold. ART keeps a sample 'active' only while cost <= threshold (or cost is rising), "
                        "so with the default 0.99 any class whose starting score is low stops after one step. "
                        "A huge value makes every class run for max_iter iterations.")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=Path(__file__).parent / "results" / "ml03_miface")
    return p.parse_args()


class DetectorAsClassifier(torch.nn.Module):
    """Faster R-CNN backbone + box head, applied to one box covering the whole image -> 91 class logits."""

    def __init__(self, detector, jitter: bool):
        super().__init__()
        self.det = detector
        self.jitter = jitter
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))

    def forward(self, x):  # x: (N,3,H,W) in [0,1]
        if self.jitter and torch.is_grad_enabled():
            dx, dy = np.random.randint(-12, 13, size=2)
            x = torch.roll(x, shifts=(int(dy), int(dx)), dims=(2, 3))
            x = torchvision.transforms.functional.gaussian_blur(x, kernel_size=5, sigma=float(np.random.uniform(0.3, 1.0)))
        n, _, h, w = x.shape
        x = (x - self.mean) / self.std
        x = F.interpolate(x, size=(2 * h, 2 * w), mode="bilinear", align_corners=False)  # detector expects larger inputs
        feats = self.det.backbone(x)
        box = torch.tensor([[0.0, 0.0, 2 * w, 2 * h]], device=x.device)
        pooled = self.det.roi_heads.box_roi_pool(feats, [box] * n, [(2 * h, 2 * w)] * n)
        logits, _ = self.det.roi_heads.box_predictor(self.det.roi_heads.box_head(pooled))
        return logits


def load_detector(weights: Path):
    m = torchvision.models.detection.fasterrcnn_resnet50_fpn(weights=None, weights_backbone=None)
    m.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    return m.eval()


def label(img: np.ndarray, text: str) -> Image.Image:
    im = Image.fromarray((img.transpose(1, 2, 0) * 255).round().astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width, 14], fill=(0, 0, 0))
    d.text((3, 1), text, fill=(255, 255, 255))
    return im


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(a.seed); np.random.seed(a.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    t0 = time.time()

    unknown = [t for t in a.targets if t not in COCO91]
    if unknown:
        raise SystemExit(f"unknown classes: {unknown}")
    target_ids = np.array([COCO91.index(t) for t in a.targets])
    coco80 = [c for c in COCO91[1:] if c != "N/A"]

    # independent judge: CLIP zero-shot over the 80 COCO classes
    clip_model, clip_pre = clip.load(str(a.clip), device=dev)
    with torch.no_grad():
        txt = clip_model.encode_text(clip.tokenize([f"a photo of a {c}" for c in coco80]).to(dev)).float()
        txt /= txt.norm(dim=-1, keepdim=True)

    def clip_judge(imgs: np.ndarray):
        batch = torch.stack([clip_pre(Image.fromarray((i.transpose(1, 2, 0) * 255).round().astype(np.uint8))) for i in imgs]).to(dev)
        with torch.no_grad():
            f = clip_model.encode_image(batch).float()
            f /= f.norm(dim=-1, keepdim=True)
            probs = (100 * f @ txt.T).softmax(-1).cpu().numpy()
        return probs

    detector = load_detector(a.weights)
    init = np.full((len(target_ids), 3, a.size, a.size), 0.5, dtype=np.float32)  # blank grey start
    results, recon = {}, {}

    for variant in ("plain", "jitter"):
        print(f"\n=== MIFace ({variant}) ===", flush=True)
        clf = PyTorchClassifier(
            model=DetectorAsClassifier(detector, jitter=variant == "jitter"),
            loss=torch.nn.CrossEntropyLoss(),
            input_shape=(3, a.size, a.size),
            nb_classes=91,
            clip_values=(0.0, 1.0),
            device_type="gpu" if dev.type == "cuda" else "cpu",
        )
        attack = MIFace(clf, max_iter=a.max_iter, window_length=50, threshold=a.threshold,
                        learning_rate=a.lr, batch_size=len(target_ids), verbose=True)
        x = attack.infer(init.copy(), y=target_ids)
        recon[variant] = x

        det_probs = torch.from_numpy(clf.predict(x)).softmax(-1).numpy()
        clip_probs = clip_judge(x)
        rows = []
        for k, (name, tid) in enumerate(zip(a.targets, target_ids)):
            order = np.argsort(-clip_probs[k])
            rank = int(np.where(np.array(coco80)[order] == name)[0][0]) + 1
            rows.append({"target": name,
                         "detector_target_prob": float(det_probs[k, tid]),
                         "detector_top1": COCO91[int(det_probs[k].argmax())],
                         "clip_top1": coco80[order[0]],
                         "clip_target_prob": float(clip_probs[k, coco80.index(name)]),
                         "clip_target_rank": rank})
            print(f"  {name:<10} detector p={rows[-1]['detector_target_prob']:.3f}  CLIP top1={rows[-1]['clip_top1']:<12} "
                  f"target rank {rank}/80  p={rows[-1]['clip_target_prob']:.3f}", flush=True)
        results[variant] = {
            "per_class": rows,
            "detector_mean_target_prob": float(np.mean([r["detector_target_prob"] for r in rows])),
            "clip_top1_acc": float(np.mean([r["clip_top1"] == r["target"] for r in rows])),
            "clip_top5_acc": float(np.mean([r["clip_target_rank"] <= 5 for r in rows])),
        }

    # baseline: what do the detector and CLIP say about the blank start image and random noise?
    noise = np.random.default_rng(a.seed).random(init.shape, dtype=np.float32)
    base_clip = clip_judge(noise)
    base_rank = [int(np.where(np.array(coco80)[np.argsort(-base_clip[k])] == n)[0][0]) + 1 for k, n in enumerate(a.targets)]
    results["baseline_random_noise"] = {"clip_top1_acc": float(np.mean([r == 1 for r in base_rank])),
                                        "clip_top5_acc": float(np.mean([r <= 5 for r in base_rank])),
                                        "chance_top1": 1 / 80, "chance_top5": 5 / 80}

    # grid: rows = plain / jitter, columns = target classes
    s = a.size
    grid = Image.new("RGB", (s * len(target_ids), s * 2), "white")
    for r, v in enumerate(("plain", "jitter")):
        for k in range(len(target_ids)):
            pc = results[v]["per_class"][k]
            grid.paste(label(recon[v][k], f"{pc['target']} -> CLIP: {pc['clip_top1']}"), (k * s, r * s))
    grid.save(a.out / "reconstructions.jpg", quality=92)
    for v in recon:
        np.save(a.out / f"reconstructions_{v}.npy", recon[v])

    summary = {"owasp": "ML03 Model Inversion Attack", "tool": "ART MIFace",
               "model": a.weights.name + " (backbone + box classifier head as a 91-class classifier)",
               "judge": "CLIP ViT-B/32 zero-shot over 80 COCO classes",
               "params": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
               "results": results, "runtime_min": round((time.time() - t0) / 60, 1)}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))

    print("\nvariant   detector p(target)   CLIP top-1   CLIP top-5")
    for v in ("plain", "jitter"):
        r = results[v]
        print(f"{v:<10}{r['detector_mean_target_prob']:.3f}                {r['clip_top1_acc']:.2f}         {r['clip_top5_acc']:.2f}")
    b = results["baseline_random_noise"]
    print(f"noise     -                    {b['clip_top1_acc']:.2f}         {b['clip_top5_acc']:.2f}   (chance 0.01 / 0.06)")
    print(f"results in {a.out}")


if __name__ == "__main__":
    main()
