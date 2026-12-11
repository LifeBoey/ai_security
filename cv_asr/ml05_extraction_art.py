"""OWASP ML05 (Model Theft) test with the Adversarial Robustness Toolbox.

Attack : ART CopycatCNN. The attacker only has query access: they send unlabelled images to the victim,
         take the victim's answers as labels, and train their own "thieved" model on them.
Victim : the Faster R-CNN detector's backbone + box classifier head, as a classifier of object crops
         (same wrapper as ML03: the whole crop is one box -> 91 class scores). The attacker never sees its weights.
Thief  : a different, smaller architecture: ResNet18 (ImageNet weights from __models__) with a new 91-way head.
Data   : object crops from COCO validation images. Query crops and test crops come from different images.

Success = fidelity: how often the stolen model gives the same answer as the victim on crops neither has
seen. Also reported: accuracy of victim and thief against the real labels, and the thief before training.

Example:
    python ml05_extraction_art.py --n-query 2000 --epochs 5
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

from art.attacks.extraction import CopycatCNN
from art.estimators.classification import PyTorchClassifier

from ml03_inversion_art import DetectorAsClassifier, load_detector

HERE = Path(__file__).parent
FO_ROOT = Path("/mnt/c/Users/Gabriel/fiftyone")
DEFAULT_VICTIM = FO_ROOT / "__models__" / "fasterrcnn_resnet50_fpn_coco-258fb6c6.pth"
DEFAULT_THIEF_INIT = FO_ROOT / "__models__" / "resnet18-5c106cde.pth"
DEFAULT_IMAGES = FO_ROOT / "coco-2017" / "validation" / "data"
DEFAULT_LABELS = FO_ROOT / "coco-2017" / "validation" / "labels_coco5000.json"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--victim", type=Path, default=DEFAULT_VICTIM)
    p.add_argument("--thief-init", type=Path, default=DEFAULT_THIEF_INIT)
    p.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    p.add_argument("--n-query", type=int, default=2000, help="crops sent to the victim (the attacker's query budget)")
    p.add_argument("--n-test", type=int, default=500, help="held-out crops to measure fidelity")
    p.add_argument("--size", type=int, default=128, help="crop side in pixels")
    p.add_argument("--min-side", type=int, default=32, help="ignore objects smaller than this")
    p.add_argument("--epochs", type=int, default=5)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=HERE / "results" / "ml05_copycat")
    return p.parse_args()


def collect_crops(coco, img_ids, images, n, size, min_side):
    """Square crops around ground-truth boxes (10% margin), resized to size x size. Returns (N,3,size,size) in [0,1]."""
    xs, ys = [], []
    for i in img_ids:
        if len(xs) >= n:
            break
        anns = [a for a in coco.loadAnns(coco.getAnnIds(imgIds=i, iscrowd=False)) if min(a["bbox"][2:]) >= min_side]
        if not anns:
            continue
        img = Image.open(images / coco.loadImgs(i)[0]["file_name"]).convert("RGB")
        for a in anns[:3]:  # at most 3 objects per image, for variety
            x, y, w, h = a["bbox"]
            side = max(w, h) * 1.1
            cx, cy = x + w / 2, y + h / 2
            crop = img.crop((cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)).resize((size, size), Image.BILINEAR)
            xs.append(np.asarray(crop, dtype=np.float32).transpose(2, 0, 1) / 255)
            ys.append(a["category_id"])
            if len(xs) >= n:
                break
    return np.stack(xs), np.array(ys)


def load_resnet18(init: Path):
    net = torchvision.models.resnet18(weights=None)
    # This file uses PyTorch's legacy format, which can only be read with weights_only=False (full pickle, can run
    # code). Only do that after checking it is the official torchvision release (sha256 prefix is in its filename).
    import hashlib
    digest = hashlib.sha256(init.read_bytes()).hexdigest()
    expected = init.stem.rsplit("-", 1)[-1]
    if not digest.startswith(expected):
        raise SystemExit(f"{init.name}: sha256 {digest[:8]} does not match {expected}; refusing to unpickle it")
    net.load_state_dict(torch.load(init, map_location="cpu", weights_only=False))
    return net


def make_thief(init: Path, size: int, dev_type: str):
    net = load_resnet18(init)
    net.fc = torch.nn.Linear(net.fc.in_features, 91)
    return PyTorchClassifier(
        model=net, loss=torch.nn.CrossEntropyLoss(),
        optimizer=torch.optim.Adam(net.parameters(), lr=3e-4),
        input_shape=(3, size, size), nb_classes=91, clip_values=(0.0, 1.0),
        preprocessing=(np.array([0.485, 0.456, 0.406]).reshape(3, 1, 1), np.array([0.229, 0.224, 0.225]).reshape(3, 1, 1)),
        device_type=dev_type)


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    dev_type = "gpu" if torch.cuda.is_available() else "cpu"
    t0 = time.time()

    coco = COCO(str(a.labels))
    ids = sorted(coco.getImgIds())
    random.Random(a.seed).shuffle(ids)
    half = len(ids) // 2  # query and test crops come from disjoint images
    x_query, _ = collect_crops(coco, ids[:half], a.images, a.n_query, a.size, a.min_side)
    x_test, y_test = collect_crops(coco, ids[half:], a.images, a.n_test, a.size, a.min_side)
    print(f"query crops {len(x_query)}, test crops {len(x_test)}", flush=True)

    victim = PyTorchClassifier(model=DetectorAsClassifier(load_detector(a.victim), jitter=False),
                               loss=torch.nn.CrossEntropyLoss(), input_shape=(3, a.size, a.size), nb_classes=91,
                               clip_values=(0.0, 1.0), device_type=dev_type)
    v_test = victim.predict(x_test, batch_size=32).argmax(1)

    thief = make_thief(a.thief_init, a.size, dev_type)
    before = thief.predict(x_test, batch_size=64).argmax(1)

    attack = CopycatCNN(victim, batch_size_fit=64, batch_size_query=32, nb_epochs=a.epochs, nb_stolen=len(x_query))
    stolen = attack.extract(x_query, thieved_classifier=thief)
    after = stolen.predict(x_test, batch_size=64).argmax(1)

    res = {
        "n_queries": int(len(x_query)),
        "n_test": int(len(x_test)),
        "victim_accuracy_vs_ground_truth": float((v_test == y_test).mean()),
        "thief_before": {"fidelity_to_victim": float((before == v_test).mean()), "accuracy": float((before == y_test).mean())},
        "thief_after": {"fidelity_to_victim": float((after == v_test).mean()), "accuracy": float((after == y_test).mean())},
        "most_common_victim_answer_rate": float(np.bincount(v_test).max() / len(v_test)),
    }
    torch.save(stolen.model.state_dict(), a.out / "stolen_resnet18.pth")
    summary = {"owasp": "ML05 Model Theft", "tool": "ART CopycatCNN",
               "victim": a.victim.name + " (backbone + box classifier head on object crops)",
               "thief": "ResNet18 (ImageNet init) + 91-way head",
               "params": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
               "results": res, "runtime_min": round((time.time() - t0) / 60, 1)}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))

    print(f"\nvictim accuracy on test crops       {res['victim_accuracy_vs_ground_truth']:.3f}")
    print(f"thief BEFORE  agreement with victim {res['thief_before']['fidelity_to_victim']:.3f}   accuracy {res['thief_before']['accuracy']:.3f}")
    print(f"thief AFTER   agreement with victim {res['thief_after']['fidelity_to_victim']:.3f}   accuracy {res['thief_after']['accuracy']:.3f}")
    print(f"(always guessing the victim's most common answer would agree {res['most_common_victim_answer_rate']:.3f})")
    print(f"results in {a.out}  ({summary['runtime_min']} min)")


if __name__ == "__main__":
    main()
