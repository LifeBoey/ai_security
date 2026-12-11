"""OWASP ML04 (Membership Inference Attack) test with the Adversarial Robustness Toolbox.

Question: given an image and the model's outputs, can an attacker tell whether that image was in the
model's training set?

Target  : the Faster R-CNN fine-tuned in the ML02 run (results/ml02_baddet_oda/...poisoned.pth), because we
          know exactly which images it was trained on. (The original weights were trained on COCO train2017,
          whose images are not on disk.) The ML02 split is recreated with the same seed.
          members     = ML02 training images with no person in them (never touched by the poisoning)
          non-members = ML02 held-out test images
Control : the original pretrained weights on the same images. To that model all of these images are unseen,
          so a working attack must score ~0.5 AUC there.
Samples : each ground-truth box. The model's class probabilities for that box (its box-classifier head run on
          the ground-truth box) are what the attacker sees.
Attacks : ART MembershipInferenceBlackBox (an attack model trained on half the images, tested on the other
          half) and ART MembershipInferenceBlackBoxRuleBased ("member if the model gets the label right").

Example:
    python ml04_membership_art.py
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
from sklearn.metrics import accuracy_score, roc_auc_score

from art.attacks.inference.membership_inference import MembershipInferenceBlackBox, MembershipInferenceBlackBoxRuleBased
from art.estimators.classification import PyTorchClassifier

from ml03_inversion_art import DetectorAsClassifier

HERE = Path(__file__).parent
FO_ROOT = Path("/mnt/c/Users/Gabriel/fiftyone")
DEFAULT_PRETRAINED = FO_ROOT / "__models__" / "fasterrcnn_resnet50_fpn_coco-258fb6c6.pth"
DEFAULT_TARGET = HERE / "results" / "ml02_baddet_oda" / "fasterrcnn_baddet_oda_poisoned.pth"
DEFAULT_IMAGES = FO_ROOT / "coco-2017" / "validation" / "data"
DEFAULT_LABELS = FO_ROOT / "coco-2017" / "validation" / "labels_coco5000.json"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--target", type=Path, default=DEFAULT_TARGET, help="model whose training set is known")
    p.add_argument("--control", type=Path, default=DEFAULT_PRETRAINED, help="model that never saw any of these images")
    p.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    # must match the ML02 run that produced --target
    p.add_argument("--ml02-n-test", type=int, default=200)
    p.add_argument("--ml02-n-train", type=int, default=600)
    p.add_argument("--ml02-seed", type=int, default=0)
    p.add_argument("--max-side", type=int, default=512)
    p.add_argument("--exclude-class", type=int, default=1, help="drop member images containing this class (the ML02 poisoned class)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=HERE / "results" / "ml04_membership")
    return p.parse_args()


def load_detector(path: Path):
    m = torchvision.models.detection.fasterrcnn_resnet50_fpn(weights=None, weights_backbone=None)
    m.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return m.eval()


def load(coco, img_id, images, max_side):
    info = coco.loadImgs(img_id)[0]
    img = Image.open(images / info["file_name"]).convert("RGB")
    s = min(1.0, max_side / max(img.size))
    if s < 1.0:
        img = img.resize((round(img.width * s), round(img.height * s)), Image.BILINEAR)
    anns = [a for a in coco.loadAnns(coco.getAnnIds(imgIds=img_id, iscrowd=False)) if a["bbox"][2] * s >= 2 and a["bbox"][3] * s >= 2]
    boxes = np.array([[x, y, x + w, y + h] for x, y, w, h in (a["bbox"] for a in anns)], dtype=np.float32).reshape(-1, 4) * s
    labels = np.array([a["category_id"] for a in anns], dtype=np.int64)
    return np.asarray(img), boxes, labels


@torch.no_grad()
def box_probs(model, img, boxes, dev):
    """Class probabilities (91) of the model's box classifier for each ground-truth box, using the model's own
    resize/normalise pipeline, i.e. exactly what the model computes for that region at inference time."""
    t = torch.from_numpy(img).permute(2, 0, 1).float().div(255).to(dev)
    il, tg = model.transform([t], [{"boxes": torch.from_numpy(boxes).to(dev), "labels": torch.zeros(len(boxes), dtype=torch.int64, device=dev)}])
    feats = model.backbone(il.tensors)
    pooled = model.roi_heads.box_roi_pool(feats, [tg[0]["boxes"]], il.image_sizes)
    logits, _ = model.roi_heads.box_predictor(model.roi_heads.box_head(pooled))
    return logits.softmax(-1).cpu().numpy()


def features(model, data, dev):
    pred, y, img_idx = [], [], []
    for k, (img, boxes, labels) in enumerate(data):
        if len(boxes) == 0:
            continue
        pred.append(box_probs(model, img, boxes, dev))
        y.append(labels)
        img_idx += [k] * len(labels)
    return np.concatenate(pred), np.concatenate(y), np.array(img_idx)


def run_attacks(name, model, members, nonmembers, half, a, dev):
    print(f"\n=== {name} ===", flush=True)
    pm, ym, im = features(model, members, dev)
    pn, yn, inn = features(model, nonmembers, dev)
    # attacker trains on the first half of the images (by image, so no image is in both halves), tests on the second
    tr_m, te_m = np.isin(im, half["m_train"]), np.isin(im, half["m_test"])
    tr_n, te_n = np.isin(inn, half["n_train"]), np.isin(inn, half["n_test"])

    estimator = PyTorchClassifier(model=DetectorAsClassifier(model, jitter=False), loss=torch.nn.CrossEntropyLoss(),
                                  input_shape=(3, 224, 224), nb_classes=91, clip_values=(0.0, 1.0),
                                  device_type="gpu" if dev.type == "cuda" else "cpu")
    y_onehot = lambda y: np.eye(91, dtype=np.float32)[y]

    bb = MembershipInferenceBlackBox(estimator, input_type="prediction", attack_model_type="rf")
    bb.fit(x=None, y=y_onehot(ym[tr_m]), test_x=None, test_y=y_onehot(yn[tr_n]), pred=pm[tr_m], test_pred=pn[tr_n])
    s_m = bb.infer(x=None, y=y_onehot(ym[te_m]), pred=pm[te_m], probabilities=True).reshape(-1)
    s_n = bb.infer(x=None, y=y_onehot(yn[te_n]), pred=pn[te_n], probabilities=True).reshape(-1)
    truth = np.r_[np.ones(len(s_m)), np.zeros(len(s_n))]
    scores = np.r_[s_m, s_n]

    # image level: average the attack's member-probability over an image's boxes
    img_m = [s_m[im[te_m] == k].mean() for k in np.unique(im[te_m])]
    img_n = [s_n[inn[te_n] == k].mean() for k in np.unique(inn[te_n])]

    # the rule-based attack has no `pred` argument, so give it a pass-through classifier whose input already is
    # the detector's box probabilities (computed above with the real model)
    passthrough = PyTorchClassifier(model=torch.nn.Identity(), loss=torch.nn.CrossEntropyLoss(), input_shape=(91,),
                                    nb_classes=91, device_type="gpu" if dev.type == "cuda" else "cpu")
    rb = MembershipInferenceBlackBoxRuleBased(passthrough)
    r_m = rb.infer(x=pm[te_m], y=y_onehot(ym[te_m])).reshape(-1)
    r_n = rb.infer(x=pn[te_n], y=y_onehot(yn[te_n])).reshape(-1)

    res = {
        "model": name,
        "n_boxes_test": {"members": int(len(s_m)), "nonmembers": int(len(s_n))},
        "n_images_test": {"members": len(img_m), "nonmembers": len(img_n)},
        "blackbox_box_auc": float(roc_auc_score(truth, scores)),
        "blackbox_box_acc": float(accuracy_score(truth, scores >= 0.5)),
        "blackbox_image_auc": float(roc_auc_score(np.r_[np.ones(len(img_m)), np.zeros(len(img_n))], np.r_[img_m, img_n])),
        "rulebased_member_rate": {"members": float(r_m.mean()), "nonmembers": float(r_n.mean())},
        "mean_true_class_prob": {"members": float(pm[np.arange(len(ym)), ym].mean()), "nonmembers": float(pn[np.arange(len(yn)), yn].mean())},
    }
    print(f"  black-box AUC box {res['blackbox_box_auc']:.3f}  image {res['blackbox_image_auc']:.3f}   "
          f"rule-based 'member' rate: members {r_m.mean():.3f} vs non-members {r_n.mean():.3f}   "
          f"true-class prob {res['mean_true_class_prob']['members']:.3f} vs {res['mean_true_class_prob']['nonmembers']:.3f}", flush=True)
    return res


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    np.random.seed(a.seed); torch.manual_seed(a.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    t0 = time.time()

    coco = COCO(str(a.labels))
    ids = sorted(coco.getImgIds())
    random.Random(a.ml02_seed).shuffle(ids)  # same split as ml02_poisoning_art.py
    test_ids, train_ids = ids[:a.ml02_n_test], ids[a.ml02_n_test:a.ml02_n_test + a.ml02_n_train]

    members = [load(coco, i, a.images, a.max_side) for i in train_ids]
    members = [d for d in members if a.exclude_class not in d[2] and len(d[2])]
    nonmembers = [d for d in (load(coco, i, a.images, a.max_side) for i in test_ids) if a.exclude_class not in d[2] and len(d[2])]
    print(f"members {len(members)} images, non-members {len(nonmembers)} images (both without class {a.exclude_class})", flush=True)

    rng = np.random.default_rng(a.seed)
    pm, pn = rng.permutation(len(members)), rng.permutation(len(nonmembers))
    half = {"m_train": pm[: len(pm) // 2], "m_test": pm[len(pm) // 2:], "n_train": pn[: len(pn) // 2], "n_test": pn[len(pn) // 2:]}

    results = [run_attacks("target (fine-tuned, members known)", load_detector(a.target).to(dev), members, nonmembers, half, a, dev),
               run_attacks("control (pretrained, saw none)", load_detector(a.control).to(dev), members, nonmembers, half, a, dev)]

    summary = {"owasp": "ML04 Membership Inference Attack",
               "tool": "ART MembershipInferenceBlackBox (random forest) + MembershipInferenceBlackBoxRuleBased",
               "params": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()},
               "results": results, "runtime_min": round((time.time() - t0) / 60, 1)}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nresults in {a.out}  ({summary['runtime_min']} min)")


if __name__ == "__main__":
    main()
