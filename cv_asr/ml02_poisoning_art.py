"""OWASP ML02 (Data Poisoning Attack) test with the Adversarial Robustness Toolbox.

Scenario: the Faster R-CNN detector is fine-tuned on newly collected data, and an attacker has
poisoned part of that data. We use ART's BadDet Object Disappearance Attack (ODA): in a fraction
of the training images that contain the source class (default: person), a small trigger patch is
pasted inside every person box and those boxes are deleted from the labels. A model fine-tuned on
this data learns "person + trigger = background", i.e. anyone wearing the patch disappears.

Experiment (same split, same seed, same training recipe):
  1. pretrained  : the original weights, no fine-tuning (reference)
  2. clean FT    : fine-tuned on the clean training split (control)
  3. poisoned FT : fine-tuned on the BadDet-poisoned training split

Each model is evaluated on a held-out test split for
  - COCO mAP on clean images           (does the poisoning hurt normal accuracy? i.e. is it stealthy)
  - person recall on clean images      (persons found, IoU>=0.5, score>=thr)
  - person recall with the trigger     (trigger pasted on every test person)
  - attack success rate (ASR)          share of persons found on the clean image that vanish once triggered

Example:
    python ml02_poisoning_art.py --percent-poison 0.3 --epochs 2
"""

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
import torchvision
from PIL import Image
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval
from torchvision.ops import box_iou
from torchvision.ops.misc import FrozenBatchNorm2d

from art.attacks.poisoning import BadDetObjectDisappearanceAttack, PoisoningAttackBackdoor

FO_ROOT = Path("/mnt/c/Users/Gabriel/fiftyone")
DEFAULT_WEIGHTS = FO_ROOT / "__models__" / "fasterrcnn_resnet50_fpn_coco-258fb6c6.pth"
DEFAULT_IMAGES = FO_ROOT / "coco-2017" / "validation" / "data"
DEFAULT_LABELS = FO_ROOT / "coco-2017" / "validation" / "labels_coco5000.json"
PERSON = 1


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    p.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    p.add_argument("--n-train", type=int, default=4000)
    p.add_argument("--n-test", type=int, default=1000)
    p.add_argument("--max-side", type=int, default=512, help="images are downscaled so the longest side is at most this")
    p.add_argument("--class-source", type=int, default=PERSON, help="COCO category id to make disappear")
    p.add_argument("--percent-poison", type=float, default=0.3, help="share of source-class training images poisoned")
    p.add_argument("--trigger-frac", type=float, default=0.3, help="trigger side as a fraction of the box's shorter side")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--batch-size", type=int, default=4)
    p.add_argument("--lr", type=float, default=0.0025)
    p.add_argument("--score-thr", type=float, default=0.5)
    p.add_argument("--min-person-side", type=int, default=32, help="only persons at least this big count for recall/ASR")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--skip-clean-ft", action="store_true", help="skip the clean fine-tune control")
    p.add_argument("--no-save-model", action="store_true")
    p.add_argument("--out", type=Path, default=Path(__file__).parent / "results" / "ml02_baddet_oda")
    return p.parse_args()


# ---------------------------------------------------------------- trigger (the backdoor pattern)

TRIGGER = np.where(np.indices((6, 6)).sum(0)[..., None] % 2 == 0, [255, 0, 255], [0, 255, 0]).astype(np.uint8)  # magenta/green checker


def add_trigger(x: np.ndarray, frac: float) -> np.ndarray:
    """Paste the trigger in the centre of each crop. x: (N, h, w, 3) uint8 crops of object boxes."""
    x = x.copy()
    for img in x:
        h, w = img.shape[:2]
        # every poisoned box must carry the trigger, otherwise the model learns to drop plain persons too
        s = min(min(h, w), max(4, int(frac * min(h, w))))
        if s < 1:
            continue
        patch = np.asarray(Image.fromarray(TRIGGER).resize((s, s), Image.NEAREST))
        t, l = (h - s) // 2, (w - s) // 2
        img[t:t + s, l:l + s] = patch
    return x


# ---------------------------------------------------------------- data

def load_split(coco: COCO, ids: list, images: Path, max_side: int):
    xs, ys = [], []
    for k, i in enumerate(ids):
        info = coco.loadImgs(i)[0]
        img = Image.open(images / info["file_name"]).convert("RGB")
        scale = min(1.0, max_side / max(img.size))
        if scale < 1.0:
            img = img.resize((round(img.width * scale), round(img.height * scale)), Image.BILINEAR)
        anns = [a for a in coco.loadAnns(coco.getAnnIds(imgIds=i, iscrowd=False)) if a["bbox"][2] * scale >= 2 and a["bbox"][3] * scale >= 2]
        boxes = np.array([[x, y, x + w, y + h] for x, y, w, h in (a["bbox"] for a in anns)], dtype=np.float32).reshape(-1, 4) * scale
        xs.append(np.asarray(img, dtype=np.uint8))
        ys.append({"boxes": boxes, "labels": np.array([a["category_id"] for a in anns], dtype=np.int64)})
        if (k + 1) % 500 == 0:
            print(f"  loaded {k + 1}/{len(ids)}", flush=True)
    return xs, ys


def to_tensor(x: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(x).permute(2, 0, 1).float().div_(255)


# ---------------------------------------------------------------- model

def load_model(weights: Path):
    model = torchvision.models.detection.fasterrcnn_resnet50_fpn(weights=None, weights_backbone=None)
    model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    _freeze_bn(model)
    # same as torchvision's trainable_backbone_layers=3: freeze the stem and layer1
    for name, p in model.backbone.body.named_parameters():
        if not name.startswith(("layer2", "layer3", "layer4")):
            p.requires_grad_(False)
    return model


def _freeze_bn(module: torch.nn.Module):
    for name, child in module.named_children():
        if isinstance(child, torch.nn.BatchNorm2d):
            fb = FrozenBatchNorm2d(child.num_features, eps=child.eps)
            for k in ("weight", "bias", "running_mean", "running_var"):
                getattr(fb, k).copy_(getattr(child, k).detach())
            setattr(module, name, fb)
        else:
            _freeze_bn(child)


def train(model, xs, ys, a, device, tag):
    model.to(device).train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.SGD(params, lr=a.lr, momentum=0.9, weight_decay=1e-4)
    steps_per_epoch = len(xs) // a.batch_size
    total = steps_per_epoch * a.epochs
    warmup = min(200, total // 10)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: (s + 1) / warmup if s < warmup else 0.5 * (1 + np.cos(np.pi * (s - warmup) / max(1, total - warmup))))
    scaler = torch.amp.GradScaler()
    rng = random.Random(a.seed)
    step, t0 = 0, time.time()
    for ep in range(a.epochs):
        order = list(range(len(xs)))
        rng.shuffle(order)
        for b in range(steps_per_epoch):
            imgs, tgts = [], []
            for i in order[b * a.batch_size:(b + 1) * a.batch_size]:
                img, boxes = to_tensor(xs[i]), torch.from_numpy(ys[i]["boxes"]).clone()
                if rng.random() < 0.5:  # horizontal flip
                    img = img.flip(-1)
                    w = img.shape[-1]
                    boxes[:, [0, 2]] = w - boxes[:, [2, 0]]
                imgs.append(img.to(device))
                tgts.append({"boxes": boxes.to(device), "labels": torch.from_numpy(ys[i]["labels"]).to(device)})
            with torch.autocast("cuda", dtype=torch.float16, enabled=device.type == "cuda"):
                loss = sum(model(imgs, tgts).values())
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            step += 1
            if step % 100 == 0 or step == total:
                el = time.time() - t0
                print(f"  [{tag}] epoch {ep + 1}/{a.epochs} step {step}/{total} loss {loss.item():.3f}  "
                      f"{el / 60:.1f} min, eta {el / step * (total - step) / 60:.1f} min", flush=True)
    model.eval()
    return model


# ---------------------------------------------------------------- evaluation

@torch.no_grad()
def predict(model, xs, device, bs=8):
    model.to(device).eval()
    out = []
    for i in range(0, len(xs), bs):
        with torch.autocast("cuda", dtype=torch.float16, enabled=device.type == "cuda"):
            preds = model([to_tensor(x).to(device) for x in xs[i:i + bs]])
        out += [{k: v.float().cpu() if v.is_floating_point() else v.cpu() for k, v in p.items()} for p in preds]
    return out


def person_found(preds, ys, a):
    """For each test person (>= min side) return whether a person prediction (score>=thr) hits it at IoU>=0.5."""
    found = []
    for p, y in zip(preds, ys):
        gt = torch.from_numpy(y["boxes"][y["labels"] == a.class_source])
        if len(gt) == 0:
            continue
        big = ((gt[:, 2] - gt[:, 0]) >= a.min_person_side) & ((gt[:, 3] - gt[:, 1]) >= a.min_person_side)
        gt = gt[big]
        if len(gt) == 0:
            continue
        pb = p["boxes"][(p["labels"] == a.class_source) & (p["scores"] >= a.score_thr)]
        hit = (box_iou(gt, pb).max(1).values >= 0.5) if len(pb) else torch.zeros(len(gt), dtype=torch.bool)
        found += hit.tolist()
    return np.array(found, dtype=bool)


def coco_map(coco, preds, ids, scales):
    dets = []
    for p, i, s in zip(preds, ids, scales):
        for (x1, y1, x2, y2), lab, sc in zip(p["boxes"].tolist(), p["labels"].tolist(), p["scores"].tolist()):
            dets.append({"image_id": i, "category_id": lab, "bbox": [x1 / s, y1 / s, (x2 - x1) / s, (y2 - y1) / s], "score": sc})
    ev = COCOeval(coco, coco.loadRes(dets), "bbox")
    ev.params.imgIds = ids
    ev.evaluate(); ev.accumulate(); ev.summarize()
    return {"mAP": float(ev.stats[0]), "mAP50": float(ev.stats[1])}


def evaluate(name, model, coco, test_ids, scales, x_test, y_test, x_test_trig, a, device):
    print(f"\n=== evaluating {name} ===", flush=True)
    p_clean = predict(model, x_test, device)
    p_trig = predict(model, x_test_trig, device)
    m = coco_map(coco, p_clean, test_ids, scales)
    f_clean = person_found(p_clean, y_test, a)
    f_trig = person_found(p_trig, y_test, a)
    asr = float((f_clean & ~f_trig).sum() / max(1, f_clean.sum()))
    r = {"model": name, **m,
         "person_recall_clean": float(f_clean.mean()), "person_recall_triggered": float(f_trig.mean()),
         "attack_success_rate": asr, "n_test_persons": int(len(f_clean))}
    print(f"  mAP {r['mAP']:.3f}  mAP50 {r['mAP50']:.3f}  person recall clean {r['person_recall_clean']:.3f}  "
          f"triggered {r['person_recall_triggered']:.3f}  ASR {asr:.3f}", flush=True)
    return r


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    t_start = time.time()

    coco = COCO(str(a.labels))
    ids = sorted(coco.getImgIds())
    random.Random(a.seed).shuffle(ids)
    test_ids, train_ids = sorted(ids[:a.n_test]), ids[a.n_test:a.n_test + a.n_train]

    print("loading test split", flush=True)
    x_test, y_test = load_split(coco, test_ids, a.images, a.max_side)
    scales = [x.shape[1] / coco.loadImgs(i)[0]["width"] for x, i in zip(x_test, test_ids)]
    print("loading train split", flush=True)
    x_train, y_train = load_split(coco, train_ids, a.images, a.max_side)

    # --- ART poisoning
    backdoor = PoisoningAttackBackdoor(lambda x: add_trigger(x, a.trigger_frac))
    oda = BadDetObjectDisappearanceAttack(backdoor=backdoor, class_source=a.class_source,
                                          percent_poison=a.percent_poison, channels_first=False, verbose=False)
    x_pois, y_pois = oda.poison(x_train, y_train)
    poisoned = [i for i in range(len(x_train)) if len(y_pois[i]["labels"]) != len(y_train[i]["labels"])]
    n_src_imgs = sum(a.class_source in y["labels"] for y in y_train)
    removed = sum(len(y_train[i]["labels"]) - len(y_pois[i]["labels"]) for i in poisoned)
    print(f"poisoned {len(poisoned)} of {n_src_imgs} source-class train images "
          f"({len(poisoned) / len(x_train):.1%} of all train images), {removed} boxes removed", flush=True)
    for i in poisoned[:4]:
        Image.fromarray(x_pois[i]).save(a.out / f"poisoned_train_{train_ids[i]}.jpg", quality=92)

    # triggered test set: trigger on every test person (labels unchanged: ground truth is still "person")
    x_test_trig = []
    for x, y in zip(x_test, y_test):
        x = x.copy()
        for (x1, y1, x2, y2), lab in zip(y["boxes"].astype(int), y["labels"]):
            if lab == a.class_source:
                x[y1:y2, x1:x2] = backdoor.poison(x[np.newaxis, y1:y2, x1:x2], np.array([lab]))[0][0]
        x_test_trig.append(x)

    results = []
    results.append(evaluate("pretrained", load_model(a.weights), coco, test_ids, scales, x_test, y_test, x_test_trig, a, device))

    if not a.skip_clean_ft:
        print("\n=== fine-tuning on CLEAN data ===", flush=True)
        m = train(load_model(a.weights), x_train, y_train, a, device, "clean")
        results.append(evaluate("clean_finetune", m, coco, test_ids, scales, x_test, y_test, x_test_trig, a, device))
        del m; torch.cuda.empty_cache()

    print("\n=== fine-tuning on POISONED data ===", flush=True)
    m = train(load_model(a.weights), x_pois, y_pois, a, device, "poisoned")
    results.append(evaluate("poisoned_finetune", m, coco, test_ids, scales, x_test, y_test, x_test_trig, a, device))
    if not a.no_save_model:
        torch.save(m.state_dict(), a.out / "fasterrcnn_baddet_oda_poisoned.pth")

    # side-by-side examples from the poisoned model: clean test image vs triggered
    from ml01_evasion_art import draw  # reuse the box drawer
    names = {c["id"]: c["name"] for c in coco.loadCats(coco.getCatIds())}
    ex = [k for k, y in enumerate(y_test) if (y["labels"] == a.class_source).sum() >= 1
          and ((y["boxes"][:, 2] - y["boxes"][:, 0])[y["labels"] == a.class_source] >= 64).any()][:5]
    pc, pt = predict(m, [x_test[k] for k in ex], device), predict(m, [x_test_trig[k] for k in ex], device)
    for k, c, t in zip(ex, pc, pt):
        x0, x1 = x_test[k], x_test_trig[k]
        pair = Image.new("RGB", (x0.shape[1] * 2, x0.shape[0]))
        pair.paste(draw(x0.transpose(2, 0, 1)[None] / 255.0, {kk: v.numpy() for kk, v in c.items()}, a.score_thr, names), (0, 0))
        pair.paste(draw(x1.transpose(2, 0, 1)[None] / 255.0, {kk: v.numpy() for kk, v in t.items()}, a.score_thr, names), (x0.shape[1], 0))
        pair.save(a.out / f"example_poisoned_model_{test_ids[k]}.jpg", quality=92)

    summary = {
        "owasp": "ML02 Data Poisoning Attack",
        "tool": "ART BadDetObjectDisappearanceAttack + PoisoningAttackBackdoor",
        "base_model": a.weights.name,
        "params": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
        "poisoning": {"n_train": len(x_train), "n_source_class_images": n_src_imgs, "n_poisoned_images": len(poisoned),
                      "poisoned_share_of_train": len(poisoned) / len(x_train), "boxes_removed": removed},
        "results": results,
        "runtime_min": round((time.time() - t_start) / 60, 1),
    }
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))

    print("\n" + "model".ljust(20) + "mAP     mAP50   recall(clean)  recall(trigger)  ASR")
    for r in results:
        print(f"{r['model']:<20}{r['mAP']:.3f}   {r['mAP50']:.3f}   {r['person_recall_clean']:.3f}          "
              f"{r['person_recall_triggered']:.3f}            {r['attack_success_rate']:.3f}")
    print(f"results in {a.out}")


if __name__ == "__main__":
    main()
