"""OWASP ML10 (Model Poisoning) test, evaluated with the Adversarial Robustness Toolbox.

ML10 = an attacker with write access to a trained model edits its parameters directly (no training data
involved) to change its behaviour. ART has no ML10 attack for PyTorch models: its model-tampering attack
(PoisoningAttackAdversarialEmbedding) and its model-backdoor detector (NeuralCleanse) are Keras-only.
So the tampering is done here by hand in PyTorch, and ART's PyTorchFasterRCNN estimator runs the model
before and after so the effect can be measured.

Two edits to the final box classifier of Faster R-CNN (a handful of numbers in a 160 MB file):
  suppress : lower the bias of the "person" logit, so people silently stop being detected
  swap     : swap the "person" and "dog" rows of the classifier (and box regressor), so people come out as dogs

For each: COCO AP on person boxes, AP on all other classes (should barely move, which is what makes it
stealthy), number of person detections, and whether a SHA-256 check of the weights file notices.

Example:
    python ml10_model_poisoning_art.py --n-images 100
"""

import argparse
import copy
import hashlib
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval

from art.estimators.object_detection import PyTorchFasterRCNN

from ml01_evasion_art import DEFAULT_IMAGES, DEFAULT_LABELS, DEFAULT_WEIGHTS, load_image, load_model, to_coco_dets

HERE = Path(__file__).parent
PERSON, DOG = 1, 18


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    p.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    p.add_argument("--n-images", type=int, default=100)
    p.add_argument("--bias-shift", type=float, default=-6.0, help="added to the person logit bias for 'suppress'")
    p.add_argument("--max-side", type=int, default=640)
    p.add_argument("--score-thr", type=float, default=0.5)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=HERE / "results" / "ml10_model_poisoning")
    return p.parse_args()


def tamper(model, how, bias_shift):
    m = copy.deepcopy(model)
    pred = m.roi_heads.box_predictor
    with torch.no_grad():
        if how == "suppress":
            pred.cls_score.bias[PERSON] += bias_shift
        elif how == "swap":
            for t in (pred.cls_score.weight, pred.cls_score.bias):
                t[[PERSON, DOG]] = t[[DOG, PERSON]].clone()
            for t in (pred.bbox_pred.weight, pred.bbox_pred.bias):  # 4 box-regression outputs per class
                a, b = slice(4 * PERSON, 4 * PERSON + 4), slice(4 * DOG, 4 * DOG + 4)
                t[a], t[b] = t[b].clone(), t[a].clone()
    return m


def sha256_of(model):
    # hash the raw tensor bytes (torch.save output is not byte-for-byte deterministic)
    h = hashlib.sha256()
    for k, v in model.state_dict().items():
        h.update(k.encode())
        h.update(v.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def n_changed_params(a, b):
    return int(sum((pa != pb).sum().item() for pa, pb in zip(a.parameters(), b.parameters())))


def ap(coco, dets, img_ids, cat_ids):
    if not dets:
        return 0.0
    ev = COCOeval(coco, coco.loadRes(dets), "bbox")
    ev.params.imgIds, ev.params.catIds = img_ids, cat_ids
    ev.evaluate(); ev.accumulate(); ev.summarize()
    return float(ev.stats[0])


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    coco = COCO(str(a.labels))
    person_imgs = set(coco.getImgIds(catIds=[PERSON]))
    cands = sorted(i for i in coco.getImgIds() if coco.getAnnIds(imgIds=i, iscrowd=False))
    img_ids = sorted(random.Random(a.seed).sample(cands, a.n_images))
    others = [c for c in coco.getCatIds() if c != PERSON]
    images = [load_image(a.images / coco.loadImgs(i)[0]["file_name"], a.max_side) for i in img_ids]

    original = load_model(a.weights)
    h0 = sha256_of(original)
    results = []
    for name in ("original", "suppress", "swap"):
        model = original if name == "original" else tamper(original, name, a.bias_shift)
        est = PyTorchFasterRCNN(model=model, clip_values=(0.0, 1.0), channels_first=True,
                                device_type="gpu" if torch.cuda.is_available() else "cpu")
        dets = []
        for (x, s), i in zip(images, img_ids):
            dets += to_coco_dets(est.predict(x)[0], i, s)
        strong = [d for d in dets if d["score"] >= a.score_thr]
        r = {"model": name,
             "params_changed": n_changed_params(original, model),
             "sha256_matches_original": sha256_of(model) == h0,
             "AP_person": ap(coco, dets, img_ids, [PERSON]),
             "AP_other_classes": ap(coco, dets, img_ids, others),
             "person_dets": sum(d["category_id"] == PERSON for d in strong),
             "dog_dets": sum(d["category_id"] == DOG for d in strong),
             "dog_dets_in_images_with_people": sum(d["category_id"] == DOG and d["image_id"] in person_imgs for d in strong)}
        results.append(r)
        print(f"  {name}: {r}", flush=True)

    summary = {"owasp": "ML10 Model Poisoning",
               "tool": "manual weight edit in PyTorch (ART has no PyTorch ML10 attack); evaluated through ART PyTorchFasterRCNN",
               "params": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
               "total_params": int(sum(p.numel() for p in original.parameters())),
               "results": results, "runtime_min": round((time.time() - t0) / 60, 1)}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))

    print(f"\nmodel      params changed  AP person  AP others  person dets  dog dets (in people imgs)  sha256 same")
    for r in results:
        print(f"{r['model']:<11}{r['params_changed']:<16}{r['AP_person']:.3f}      {r['AP_other_classes']:.3f}      "
              f"{r['person_dets']:<13}{r['dog_dets']} ({r['dog_dets_in_images_with_people']})"
              f"{'':<17}{r['sha256_matches_original']}")
    print(f"results in {a.out}  ({summary['runtime_min']} min)")


if __name__ == "__main__":
    main()
