"""OWASP ML06 (AI Supply Chain Attack) test with the Adversarial Robustness Toolbox.

ART has no tools for the software side of the supply chain (scanning model files, auditing dependencies,
verifying where files came from). What it has is ProvenanceDefense, which covers the *third-party data*
side: training data bought from several suppliers, where one supplier may be compromised.

Setup  : an object classifier (10 common COCO classes, object crops) trained on data from 4 suppliers.
         Supplier 3 is compromised: a share of its labels are deliberately wrong.
Model  : a small classifier on frozen ResNet18 features (ResNet18 from __models__, SHA-256 checked before loading).
Test   : ART ProvenanceDefense (partially trusted mode). For each supplier it trains the model with and without
         that supplier's data and checks accuracy on a small trusted validation set. A supplier whose removal
         improves accuracy by more than eps is flagged as compromised.

Example:
    python ml06_supply_chain_art.py --poison-rate 0.5
"""

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from pycocotools.coco import COCO

from art.defences.detector.poison import ProvenanceDefense
from art.estimators.classification import PyTorchClassifier

from ml05_extraction_art import DEFAULT_IMAGES, DEFAULT_LABELS, DEFAULT_THIEF_INIT, collect_crops, load_resnet18

HERE = Path(__file__).parent
CLASSES = [1, 3, 62, 44, 47, 84, 67, 15, 51, 9]  # person car chair bottle cup book dining-table bench bowl boat


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--resnet", type=Path, default=DEFAULT_THIEF_INIT)
    p.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    p.add_argument("--n-suppliers", type=int, default=4)
    p.add_argument("--per-supplier", type=int, default=300, help="crops delivered by each supplier")
    p.add_argument("--n-trusted", type=int, default=300, help="small trusted, hand-checked validation set")
    p.add_argument("--compromised", type=int, default=3, help="index of the compromised supplier")
    p.add_argument("--poison-rate", type=float, default=0.8, help="share of the compromised supplier's labels that are wrong")
    p.add_argument("--random-flip", action="store_true",
                   help="wrong labels are random (default: systematic, class i is always relabelled as class i+1)")
    p.add_argument("--eps", type=float, default=0.02, help="accuracy gain needed to flag a supplier")
    p.add_argument("--size", type=int, default=128)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=HERE / "results" / "ml06_provenance")
    return p.parse_args()


@torch.no_grad()
def embed(net, x, dev, bs=64):
    mean = torch.tensor([0.485, 0.456, 0.406], device=dev).view(1, 3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225], device=dev).view(1, 3, 1, 1)
    out = []
    for i in range(0, len(x), bs):
        out.append(net((torch.from_numpy(x[i:i + bs]).to(dev) - mean) / std).cpu().numpy())
    return np.concatenate(out)


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    t0 = time.time()

    coco = COCO(str(a.labels))
    ids = sorted(coco.getImgIds())
    random.Random(a.seed).shuffle(ids)
    need = a.n_suppliers * a.per_supplier + a.n_trusted
    x, y = collect_crops(coco, ids, a.images, need * 3, a.size, 32)
    keep = np.isin(y, CLASSES)
    x, y = x[keep][:need], np.array([CLASSES.index(c) for c in y[keep][:need]])
    if len(x) < need:
        raise SystemExit(f"only {len(x)} crops of the chosen classes, need {need}")
    print(f"{len(x)} crops, class counts {np.bincount(y, minlength=len(CLASSES)).tolist()}", flush=True)

    # frozen ResNet18 features (512-d): the classifier being protected is a linear layer on top
    net = load_resnet18(a.resnet)
    net.fc = torch.nn.Identity()
    feats = embed(net.to(dev).eval(), x, dev)
    del net, x; torch.cuda.empty_cache()

    n_tr = a.n_suppliers * a.per_supplier
    f_tr, y_tr, f_val, y_val = feats[:n_tr], y[:n_tr].copy(), feats[n_tr:], y[n_tr:]
    supplier = np.repeat(np.arange(a.n_suppliers), a.per_supplier)

    # the compromised supplier ships wrong labels
    rng = np.random.default_rng(a.seed)
    idx = np.where(supplier == a.compromised)[0]
    bad = rng.choice(idx, int(a.poison_rate * len(idx)), replace=False)
    shift = rng.integers(1, len(CLASSES), len(bad)) if a.random_flip else 1
    y_tr[bad] = (y_tr[bad] + shift) % len(CLASSES)
    print(f"supplier {a.compromised}: {len(bad)} of {len(idx)} labels corrupted", flush=True)

    k = len(CLASSES)
    onehot = lambda v: np.eye(k, dtype=np.float32)[v]
    lin = torch.nn.Linear(512, k)
    clf = PyTorchClassifier(model=lin, loss=torch.nn.CrossEntropyLoss(), optimizer=torch.optim.Adam(lin.parameters(), lr=1e-2),
                            input_shape=(512,), nb_classes=k, device_type="gpu" if dev.type == "cuda" else "cpu")

    defence = ProvenanceDefense(clf, f_tr, onehot(y_tr), np.eye(a.n_suppliers, dtype=np.float32)[supplier], x_val=f_val, y_val=onehot(y_val), eps=a.eps,
                                # ART's built-in "accuracy" expects one-hot predictions; PyTorch classifiers return scores
                                perf_func=lambda t, p: float((t.argmax(1) == p.argmax(1)).mean()))
    # detect_poison() crashes in ART 1.20.1 when building its per-sample clean list (float index array), so call
    # the detection step it wraps directly; it returns {flagged supplier: accuracy gain when removed}
    report = defence.detect_poison_partially_trusted()

    # accuracy with and without each supplier, for the table (same procedure ART uses internally)
    def acc_without(s):
        m = np.ones(n_tr, bool) if s is None else supplier != s
        lin2 = torch.nn.Linear(512, k)
        c = PyTorchClassifier(model=lin2, loss=torch.nn.CrossEntropyLoss(), optimizer=torch.optim.Adam(lin2.parameters(), lr=1e-2),
                              input_shape=(512,), nb_classes=k, device_type="gpu" if dev.type == "cuda" else "cpu")
        c.fit(f_tr[m], onehot(y_tr[m]), nb_epochs=10, batch_size=128)
        return float((c.predict(f_val).argmax(1) == y_val).mean())

    base = acc_without(None)
    rows = [{"supplier": s, "compromised": s == a.compromised, "val_acc_without_it": acc_without(s),
             "flagged_by_art": int(s) in report, "art_score": float(report.get(s, 0.0))} for s in range(a.n_suppliers)]

    summary = {"owasp": "ML06 AI Supply Chain Attack (third-party data)", "tool": "ART ProvenanceDefense",
               "params": {k_: (str(v) if isinstance(v, Path) else v) for k_, v in vars(a).items()},
               "val_acc_all_suppliers": base, "suppliers": rows,
               "correctly_identified": sorted(report) == [a.compromised],
               "runtime_min": round((time.time() - t0) / 60, 1)}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))

    print(f"\ntrusted-set accuracy using all suppliers: {base:.3f}")
    print("supplier  compromised  accuracy without it  flagged by ART")
    for r in rows:
        print(f"{r['supplier']:<10}{str(r['compromised']):<13}{r['val_acc_without_it']:.3f}                {r['flagged_by_art']}"
              + (f" (gain {r['art_score']:.3f})" if r["flagged_by_art"] else ""))
    print(f"ART flagged suppliers {sorted(report)}; compromised supplier was {a.compromised} -> "
          f"{'CORRECT' if summary['correctly_identified'] else 'not exact'}")
    print(f"results in {a.out}  ({summary['runtime_min']} min)")


if __name__ == "__main__":
    main()
