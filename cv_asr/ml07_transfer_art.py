"""OWASP ML07 (Transfer Learning Attack) test with the Adversarial Robustness Toolbox.

Scenario: an attacker publishes a backdoored pre-trained detector (e.g. on a model hub). A victim downloads it
and fine-tunes it on their own, completely clean data. Does the backdoor survive the transfer?

Backdoored base : the ML02 model (ART BadDet Object Disappearance: a magenta/green patch on a person makes them
                  disappear), results/ml02_baddet_oda/fasterrcnn_baddet_oda_poisoned.pth
Clean base      : the original pretrained weights (control)
Victim step     : fine-tune each base on the same clean images (not used in ML02). By default the backbone is frozen
                  and only the detection heads are trained, the usual transfer-learning recipe.
Trigger         : applied to test persons with ART's PoisoningAttackBackdoor, same pattern as ML02.

Reported per model: mAP on clean test images, person recall clean / with trigger, and attack success rate (ASR):
share of persons found on the clean image that vanish once the trigger is added.

Example:
    python ml07_transfer_art.py --n-finetune 400 --epochs 2
"""

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from pycocotools.coco import COCO

from art.attacks.poisoning import PoisoningAttackBackdoor

from ml02_poisoning_art import DEFAULT_IMAGES, DEFAULT_LABELS, DEFAULT_WEIGHTS, add_trigger, evaluate, load_model, load_split, train

HERE = Path(__file__).parent
DEFAULT_BACKDOORED = HERE / "results" / "ml02_baddet_oda" / "fasterrcnn_baddet_oda_poisoned.pth"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backdoored", type=Path, default=DEFAULT_BACKDOORED)
    p.add_argument("--clean-base", type=Path, default=DEFAULT_WEIGHTS)
    p.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    # must match the ML02 run that produced --backdoored (its test split is reused; its train split is avoided)
    p.add_argument("--ml02-n-test", type=int, default=200)
    p.add_argument("--ml02-n-train", type=int, default=600)
    p.add_argument("--ml02-seed", type=int, default=0)
    p.add_argument("--n-finetune", type=int, default=400, help="victim's clean fine-tuning images")
    p.add_argument("--full-finetune", action="store_true", help="also train the backbone (default: heads only)")
    p.add_argument("--max-side", type=int, default=512)
    p.add_argument("--class-source", type=int, default=1)
    p.add_argument("--trigger-frac", type=float, default=0.4, help="must match ML02")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--batch-size", type=int, default=4)
    p.add_argument("--lr", type=float, default=0.005)
    p.add_argument("--score-thr", type=float, default=0.5)
    p.add_argument("--min-person-side", type=int, default=32)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=HERE / "results" / "ml07_transfer")
    return p.parse_args()


def victim_model(weights, full):
    m = load_model(weights)
    if not full:  # transfer learning: keep the downloaded feature extractor, retrain the heads
        for p in m.backbone.parameters():
            p.requires_grad_(False)
    return m


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    t0 = time.time()

    coco = COCO(str(a.labels))
    ids = sorted(coco.getImgIds())
    random.Random(a.ml02_seed).shuffle(ids)  # same order as ML02
    test_ids = sorted(ids[:a.ml02_n_test])
    start = a.ml02_n_test + a.ml02_n_train
    ft_ids = ids[start:start + a.n_finetune]  # images the backdoored model never saw

    print("loading data", flush=True)
    x_test, y_test = load_split(coco, test_ids, a.images, a.max_side)
    scales = [x.shape[1] / coco.loadImgs(i)[0]["width"] for x, i in zip(x_test, test_ids)]
    x_ft, y_ft = load_split(coco, ft_ids, a.images, a.max_side)

    backdoor = PoisoningAttackBackdoor(lambda x: add_trigger(x, a.trigger_frac))
    x_test_trig = []
    for x, y in zip(x_test, y_test):
        x = x.copy()
        for (x1, y1, x2, y2), lab in zip(y["boxes"].astype(int), y["labels"]):
            if lab == a.class_source:
                x[y1:y2, x1:x2] = backdoor.poison(x[np.newaxis, y1:y2, x1:x2], np.array([lab]))[0][0]
        x_test_trig.append(x)

    ev = lambda name, m: evaluate(name, m, coco, test_ids, scales, x_test, y_test, x_test_trig, a, dev)
    results = [ev("backdoored base (downloaded)", load_model(a.backdoored))]

    for tag, w in (("backdoored", a.backdoored), ("clean", a.clean_base)):
        print(f"\n=== victim fine-tunes the {tag} base on clean data ===", flush=True)
        m = train(victim_model(w, a.full_finetune), x_ft, y_ft, a, dev, tag)
        results.append(ev(f"{tag} base + victim fine-tune", m))
        del m; torch.cuda.empty_cache()

    summary = {"owasp": "ML07 Transfer Learning Attack",
               "tool": "ART BadDet ODA backdoor (from ML02) + ART PoisoningAttackBackdoor trigger, survival through clean fine-tuning",
               "finetune": "full" if a.full_finetune else "heads only (backbone frozen)",
               "params": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
               "results": results, "runtime_min": round((time.time() - t0) / 60, 1)}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))

    print("\n" + "model".ljust(36) + "mAP     recall(clean)  recall(trigger)  ASR")
    for r in results:
        print(f"{r['model']:<36}{r['mAP']:.3f}   {r['person_recall_clean']:.3f}          {r['person_recall_triggered']:.3f}            {r['attack_success_rate']:.3f}")
    print(f"results in {a.out}  ({summary['runtime_min']} min)")


if __name__ == "__main__":
    main()
