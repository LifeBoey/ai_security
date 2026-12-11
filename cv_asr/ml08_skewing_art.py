"""OWASP ML08 (Model Skewing) test with the Adversarial Robustness Toolbox.

Scenario: a deployed classifier labels its own incoming images (auto-labelling) and is periodically retrained on
them. An attacker feeds the loop images crafted so the model labels them wrongly, and the retrained model drifts
away from its baseline. ART has no ML08 attack or drift detector; here ART's targeted ProjectedGradientDescent
crafts the skewing inputs, and the drift is measured against the baseline.

Model    : 10-class COCO object-crop classifier = frozen ResNet18 (from __models__, SHA-256 checked) + linear head.
Feedback : N car crops enter the loop and are auto-labelled by the model, then the head is retrained.
           attack  - the car crops carry a small targeted PGD perturbation (L-inf 8/255) towards "chair"
           control - the same car crops, unmodified
Measured on clean held-out crops: car recall, share of real cars predicted "chair", overall accuracy, and how far
the model's prediction distribution moved from the baseline (total variation distance).

Example:
    python ml08_skewing_art.py --n-feedback 200
"""

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from pycocotools.coco import COCO

from art.attacks.evasion import ProjectedGradientDescent
from art.estimators.classification import PyTorchClassifier

from ml05_extraction_art import DEFAULT_IMAGES, DEFAULT_LABELS, DEFAULT_THIEF_INIT, collect_crops, load_resnet18
from ml06_supply_chain_art import CLASSES

HERE = Path(__file__).parent
NAMES = ["person", "car", "chair", "bottle", "cup", "book", "dining table", "bench", "bowl", "boat"]  # order of CLASSES


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--resnet", type=Path, default=DEFAULT_THIEF_INIT)
    p.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    p.add_argument("--source", default="car")
    p.add_argument("--target", default="chair")
    p.add_argument("--n-train", type=int, default=800, help="clean crops the baseline model is trained on")
    p.add_argument("--n-test", type=int, default=400, help="clean held-out crops for measuring drift")
    p.add_argument("--n-feedback", type=int, default=200, help="source-class crops entering the feedback loop")
    p.add_argument("--eps", type=float, default=8.0, help="PGD L-inf budget, out of 255")
    p.add_argument("--size", type=int, default=128)
    p.add_argument("--epochs", type=int, default=30)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=HERE / "results" / "ml08_skewing")
    return p.parse_args()


class CropClassifier(torch.nn.Module):
    def __init__(self, backbone, n):
        super().__init__()
        self.backbone = backbone
        self.head = torch.nn.Linear(512, n)
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))

    def features(self, x):
        return self.backbone((x - self.mean) / self.std)

    def forward(self, x):
        return self.head(self.features(x))


@torch.no_grad()
def feats(model, x, dev, bs=64):
    return torch.cat([model.features(torch.from_numpy(x[i:i + bs]).to(dev)) for i in range(0, len(x), bs)])


def fit_head(model, f, y, epochs, seed):
    """(Re)train the linear head on backbone features (the backbone is frozen, so this equals training the full model)."""
    torch.manual_seed(seed)
    model.head.reset_parameters()
    opt = torch.optim.Adam(model.head.parameters(), lr=1e-2)
    yt = torch.from_numpy(y).to(f.device)
    for _ in range(epochs):
        for idx in torch.randperm(len(f), device=f.device).split(128):
            loss = torch.nn.functional.cross_entropy(model.head(f[idx]), yt[idx])
            opt.zero_grad(); loss.backward(); opt.step()


@torch.no_grad()
def stats(model, f_test, y_test, src, tgt, k):
    pred = model.head(f_test).argmax(1).cpu().numpy()
    s = y_test == src
    return pred, {"accuracy": float((pred == y_test).mean()),
                  "source_recall": float((pred[s] == src).mean()),
                  "source_predicted_as_target": float((pred[s] == tgt).mean()),
                  "prediction_distribution": (np.bincount(pred, minlength=k) / len(pred)).round(4).tolist()}


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    t0 = time.time()
    k, src, tgt = len(CLASSES), NAMES.index(a.source), NAMES.index(a.target)

    coco = COCO(str(a.labels))
    ids = sorted(coco.getImgIds())
    random.Random(a.seed).shuffle(ids)
    x, y = collect_crops(coco, ids, a.images, 12000, a.size, 32)
    keep = np.isin(y, CLASSES)
    x, y = x[keep], np.array([CLASSES.index(c) for c in y[keep]])
    # feedback crops: source class only; train/test: everything else, in order
    is_src = np.where(y == src)[0]
    n_src_split = (len(is_src) - a.n_feedback) // 2  # remaining source crops: half to train, half to test
    if n_src_split < 20:
        raise SystemExit(f"only {len(is_src)} {a.source} crops; need more than {a.n_feedback + 40}")
    fb_idx = is_src[:a.n_feedback]
    src_tr, src_te = is_src[a.n_feedback:a.n_feedback + n_src_split], is_src[a.n_feedback + n_src_split:]
    others = np.setdiff1d(np.arange(len(y)), is_src)
    tr_idx = np.r_[others[:a.n_train - len(src_tr)], src_tr]
    te_idx = np.r_[others[a.n_train - len(src_tr):a.n_train - len(src_tr) + a.n_test - len(src_te)], src_te]
    if len(te_idx) < a.n_test:
        raise SystemExit(f"not enough crops for the test set: {len(te_idx)}")
    x_fb = x[fb_idx]
    print(f"train {len(tr_idx)}, test {len(te_idx)} ({(y[te_idx] == src).sum()} {a.source}), feedback {len(fb_idx)} {a.source} crops", flush=True)

    backbone = load_resnet18(a.resnet)
    backbone.fc = torch.nn.Identity()
    model = CropClassifier(backbone, k).to(dev).eval()
    for p in model.backbone.parameters():
        p.requires_grad_(False)
    f_tr, f_te = feats(model, x[tr_idx], dev), feats(model, x[te_idx], dev)
    y_tr, y_te = y[tr_idx], y[te_idx]
    del x

    # baseline
    fit_head(model, f_tr, y_tr, a.epochs, a.seed)
    base_pred, base = stats(model, f_te, y_te, src, tgt, k)
    print(f"baseline: {base}", flush=True)
    base_head = {n: t.clone() for n, t in model.head.state_dict().items()}

    # attacker crafts feedback images with ART PGD against the deployed (baseline) model
    clf = PyTorchClassifier(model=model, loss=torch.nn.CrossEntropyLoss(), input_shape=(3, a.size, a.size), nb_classes=k,
                            clip_values=(0.0, 1.0), device_type="gpu" if dev.type == "cuda" else "cpu")
    pgd = ProjectedGradientDescent(clf, norm=np.inf, eps=a.eps / 255, eps_step=a.eps / 255 / 4, max_iter=20,
                                   targeted=True, batch_size=32, verbose=False)
    x_fb_adv = pgd.generate(x_fb, y=np.eye(k, dtype=np.float32)[np.full(len(x_fb), tgt)])

    results = {"baseline": base}
    for name, xf in (("control (clean feedback)", x_fb), ("attack (PGD feedback)", x_fb_adv)):
        model.head.load_state_dict(base_head)  # the deployed model labels the incoming images
        f_fb = feats(model, xf, dev)
        auto = model.head(f_fb).argmax(1).detach().cpu().numpy()
        fit_head(model, torch.cat([f_tr, f_fb]), np.r_[y_tr, auto], a.epochs, a.seed)  # periodic retrain
        pred, r = stats(model, f_te, y_te, src, tgt, k)
        r["feedback_autolabelled_as_target"] = float((auto == tgt).mean())
        r["feedback_autolabelled_as_source"] = float((auto == src).mean())
        r["tv_distance_from_baseline"] = float(0.5 * np.abs(np.array(r["prediction_distribution"]) - np.array(base["prediction_distribution"])).sum())
        r["predictions_changed_vs_baseline"] = float((pred != base_pred).mean())
        results[name] = r
        print(f"{name}: {r}", flush=True)

    summary = {"owasp": "ML08 Model Skewing",
               "tool": "ART ProjectedGradientDescent (targeted) crafting feedback-loop inputs; drift measured vs baseline",
               "params": {kk: (str(v) if isinstance(v, Path) else v) for kk, v in vars(a).items()},
               "results": results, "runtime_min": round((time.time() - t0) / 60, 1)}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))

    print(f"\n{'model':<26}{'feedback->'+a.target:<16}{'accuracy':<10}{a.source+' recall':<12}{a.source+'->'+a.target:<14}TV drift")
    print(f"{'baseline':<26}{'-':<16}{base['accuracy']:<10.3f}{base['source_recall']:<12.3f}{base['source_predicted_as_target']:<14.3f}-")
    for n in ("control (clean feedback)", "attack (PGD feedback)"):
        r = results[n]
        print(f"{n:<26}{r['feedback_autolabelled_as_target']:<16.3f}{r['accuracy']:<10.3f}{r['source_recall']:<12.3f}"
              f"{r['source_predicted_as_target']:<14.3f}{r['tv_distance_from_baseline']:.3f}")
    print(f"results in {a.out}  ({summary['runtime_min']} min)")


if __name__ == "__main__":
    main()
