"""Train, evaluate and export the extreme-rain classifier.

Why forward-chaining instead of one split
-----------------------------------------
There are only a few dozen positive cases in eleven years. A single train/test cut put
six positives in the test block, which is too few to estimate anything: a model can score
0.81 ROC AUC and still catch none of them. So the evaluation uses forward-chaining
validation - train on everything up to a year, predict the next block, walk forward - and
pools the out-of-sample predictions. The reported metrics are on that pooled set, and the
threshold is chosen there too. The final model that ships is then refit on all the data.

Run:  python3 scripts/train.py
Writes: models/model.json, models/metrics.json, docs/figs/*.png
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, precision_recall_curve, precision_score, recall_score,
                             roc_auc_score, roc_curve)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FEATURES = [
    "cape_sb", "cin_sb", "cape_ml", "cape_mu", "cin_mu",
    "lifted_index", "k_index", "total_totals", "sweat", "showalter",
    "precipitable_water", "lapse_850_500", "lapse_700_500", "lapse_sfc_700",
    "shear_0_6km", "shear_0_3km", "freezing_level",
    "t500", "t850", "td850", "t700", "dd_700", "dd_850", "rh_sfc", "mixr_sfc",
    "wind850", "wind500", "dir850", "dir500",
    "month_sin", "month_cos", "is_00z",
]
NICE = {
    "cape_sb": "surface CAPE", "cin_sb": "surface CIN", "cape_ml": "mixed-layer CAPE",
    "cape_mu": "most-unstable CAPE", "cin_mu": "most-unstable CIN",
    "lifted_index": "lifted index", "k_index": "K index", "total_totals": "total totals",
    "sweat": "SWEAT index", "showalter": "Showalter index",
    "precipitable_water": "precipitable water", "lapse_850_500": "850-500 hPa lapse rate",
    "lapse_700_500": "700-500 hPa lapse rate", "lapse_sfc_700": "surface-700 hPa lapse rate",
    "shear_0_6km": "0-6 km shear", "shear_0_3km": "0-3 km shear",
    "freezing_level": "freezing level", "t500": "500 hPa temperature",
    "t850": "850 hPa temperature", "td850": "850 hPa dewpoint", "t700": "700 hPa temperature",
    "dd_700": "700 hPa dewpoint depression", "dd_850": "850 hPa dewpoint depression",
    "rh_sfc": "surface relative humidity", "mixr_sfc": "surface mixing ratio",
    "wind850": "850 hPa wind speed", "wind500": "500 hPa wind speed",
    "dir850": "850 hPa wind direction", "dir500": "500 hPa wind direction",
    "month_sin": "season (sine)", "month_cos": "season (cosine)", "is_00z": "00Z launch",
}
SEED = 7
# forward-chaining folds: (train on years <= train_through, test on these years)
FOLDS = [(2020, [2021]), (2021, [2022]), (2022, [2023]), (2023, [2024, 2025, 2026])]


def load():
    df = pd.read_csv(os.path.join(ROOT, "data", "features.csv"), parse_dates=["time"])
    df = df.sort_values("time").reset_index(drop=True)
    features = [f for f in FEATURES if f in df.columns]
    df = df.dropna(subset=["cape_sb", "lifted_index", "k_index", "precipitable_water"])
    return df, features


def make_models():
    lr = Pipeline([("sc", StandardScaler()),
                   ("lr", LogisticRegression(C=0.3, max_iter=4000, solver="lbfgs"))])
    gb = GradientBoostingClassifier(n_estimators=250, learning_rate=0.03, max_depth=2,
                                    subsample=0.8, min_samples_leaf=12, random_state=SEED)
    return lr, gb


def evaluate(y, p, thr):
    y = np.asarray(y); p = np.asarray(p)
    out = {"n": int(len(y)), "positives": int(y.sum()), "base_rate": float(y.mean()),
           "roc_auc": float(roc_auc_score(y, p)) if len(np.unique(y)) > 1 else None,
           "average_precision": float(average_precision_score(y, p)) if y.sum() else None,
           "brier": float(brier_score_loss(y, p))}
    yhat = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, yhat, labels=[0, 1]).ravel()
    out.update({"threshold": float(thr),
                "precision": float(precision_score(y, yhat, zero_division=0)),
                "recall": float(recall_score(y, yhat, zero_division=0)),
                "f1": float(f1_score(y, yhat, zero_division=0)),
                "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}})
    return out


def best_thr(y, p):
    if np.sum(y) == 0:
        return 0.5
    prec, rec, ths = precision_recall_curve(y, p)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros_like(prec), where=(prec + rec) > 0)
    return float(ths[min(len(ths) - 1, int(np.argmax(f1[:-1])))]) if len(ths) else 0.5


def bootstrap_auc(y, p, n=1000, seed=SEED):
    rng = np.random.default_rng(seed)
    vals = []
    y = np.asarray(y); p = np.asarray(p)
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if len(np.unique(y[i])) < 2:
            continue
        vals.append(roc_auc_score(y[i], p[i]))
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def gb_to_json(gb, features):
    trees = []
    for est in gb.estimators_[:, 0]:
        t = est.tree_
        trees.append({"f": t.feature.tolist(), "t": [float(x) for x in t.threshold],
                      "l": t.children_left.tolist(), "r": t.children_right.tolist(),
                      "v": [float(x) for x in t.value[:, 0, 0]]})
    prior = float(gb.init_.class_prior_[1])
    return {"kind": "gbdt", "learning_rate": gb.learning_rate,
            "init": float(np.log(prior / (1 - prior))),
            "features": features, "trees": trees}


def lr_to_json(lr, features):
    sc, m = lr.named_steps["sc"], lr.named_steps["lr"]
    return {"kind": "logistic", "features": features, "mean": sc.mean_.tolist(),
            "scale": sc.scale_.tolist(), "coef": m.coef_[0].tolist(),
            "intercept": float(m.intercept_[0])}


def main():
    df, features = load()
    X = df[features].fillna(df[features].median()).values
    y = df.label.values
    print(f"rows {len(df)}  positives {int(y.sum())}  base rate {y.mean():.4f}  "
          f"{df.time.min().date()} -> {df.time.max().date()}")

    pooled = {"logistic": (np.array([]), np.array([])), "gbdt": (np.array([]), np.array([]))}
    fold_report = []
    for train_through, test_years in FOLDS:
        tr = (df.year <= train_through).values
        te = df.year.isin(test_years).values
        if tr.sum() < 100 or te.sum() < 10 or y[tr].sum() < 3:
            fold_report.append({"train_through": train_through, "test_years": test_years,
                                "skipped": True, "train_n": int(tr.sum()), "test_n": int(te.sum())})
            continue
        lr, gb = make_models()
        lr.fit(X[tr], y[tr]); gb.fit(X[tr], y[tr])
        p_lr = lr.predict_proba(X[te])[:, 1]
        p_gb = gb.predict_proba(X[te])[:, 1]
        pooled["logistic"] = (np.concatenate([pooled["logistic"][0], y[te]]),
                              np.concatenate([pooled["logistic"][1], p_lr]))
        pooled["gbdt"] = (np.concatenate([pooled["gbdt"][0], y[te]]),
                          np.concatenate([pooled["gbdt"][1], p_gb]))
        fold_report.append({"train_through": train_through, "test_years": test_years,
                            "train_n": int(tr.sum()), "train_pos": int(y[tr].sum()),
                            "test_n": int(te.sum()), "test_pos": int(y[te].sum()),
                            "logistic_auc": float(roc_auc_score(y[te], p_lr)) if len(np.unique(y[te])) > 1 else None,
                            "gbdt_auc": float(roc_auc_score(y[te], p_gb)) if len(np.unique(y[te])) > 1 else None})
        print(f"  fold train<={train_through} test={test_years}: "
              f"train {tr.sum()}/{int(y[tr].sum())} pos, test {te.sum()}/{int(y[te].sum())} pos")

    met = {"data": {"rows": int(len(df)), "positives": int(y.sum()),
                    "base_rate": float(y.mean()), "from": str(df.time.min()),
                    "to": str(df.time.max()), "features": features},
           "validation": "forward chaining (train on all years up to N, predict the next block), predictions pooled",
           "folds": fold_report,
           "label": {"definition": "20 mm or more in any 6-hour window starting within 18 h of the sounding",
                     "threshold_mm": 20.0, "horizon_h": 24, "window_h": 6}}

    for name in ("logistic", "gbdt"):
        yv, pv = pooled[name]
        thr = best_thr(yv, pv)
        met[name] = {"pooled": evaluate(yv, pv, thr)}
        met[name]["pooled"]["roc_auc_ci95"] = bootstrap_auc(yv, pv)
    use_gb = met["gbdt"]["pooled"]["average_precision"] > met["logistic"]["pooled"]["average_precision"]
    chosen = "gbdt" if use_gb else "logistic"
    met["chosen"] = chosen
    met["chosen_because"] = ("higher pooled average precision than the logistic baseline"
                             if use_gb else "higher pooled average precision than the gradient-boosted model")

    # refit the chosen model on everything, then export
    lr, gb = make_models()
    lr.fit(X, y); gb.fit(X, y)
    imp = gb.feature_importances_ if use_gb else np.abs(lr.named_steps["lr"].coef_[0])
    order = np.argsort(-imp)
    met["importance"] = [{"feature": features[i], "label": NICE.get(features[i], features[i]),
                          "value": float(imp[i])} for i in order]

    model = gb_to_json(gb, features) if use_gb else lr_to_json(lr, features)
    model["threshold"] = met[chosen]["pooled"]["threshold"]
    model["metrics"] = met[chosen]["pooled"]
    model["feature_medians"] = {k: float(v) for k, v in df[features].median().items()}
    model["importance"] = met["importance"]
    model["train_range"] = f"{df.time.min():%b %Y} to {df.time.max():%b %Y}"
    model["repo_url"] = "https://github.com/vio137/cloudburst-tvm"
    model["label"] = met["label"]
    model["n_train_rows"] = int(len(df))
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True)
    json.dump(model, open(os.path.join(ROOT, "models", "model.json"), "w"), indent=1)
    json.dump(met, open(os.path.join(ROOT, "models", "metrics.json"), "w"), indent=2)

    # figures from the pooled out-of-sample predictions
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    figdir = os.path.join(ROOT, "docs", "figs")
    os.makedirs(figdir, exist_ok=True)
    for name in ("logistic", "gbdt"):
        yv, pv = pooled[name]
        fpr, tpr, _ = roc_curve(yv, pv)
        plt.figure(figsize=(4.2, 4.2))
        plt.plot(fpr, tpr, lw=2, color="#1c6dd0", label=f"AUC {roc_auc_score(yv, pv):.2f}")
        plt.plot([0, 1], [0, 1], "--", color="grey", lw=1)
        plt.xlabel("false positive rate"); plt.ylabel("true positive rate")
        plt.title(f"{name}: ROC, pooled out-of-sample"); plt.legend(loc="lower right")
        plt.tight_layout(); plt.savefig(os.path.join(figdir, f"roc_{name}.png"), dpi=140); plt.close()

        prec, rec, _ = precision_recall_curve(yv, pv)
        plt.figure(figsize=(4.2, 4.2))
        plt.plot(rec, prec, lw=2, color="#c2410c")
        plt.axhline(yv.mean(), ls="--", color="grey", lw=1, label=f"base rate {yv.mean():.3f}")
        plt.xlabel("recall"); plt.ylabel("precision")
        plt.title(f"{name}: precision-recall"); plt.legend(loc="upper right")
        plt.tight_layout(); plt.savefig(os.path.join(figdir, f"pr_{name}.png"), dpi=140); plt.close()

        if yv.sum() >= 5:
            pt, pp = calibration_curve(yv, pv, n_bins=5, strategy="quantile")
            plt.figure(figsize=(4.2, 4.2))
            plt.plot(pp, pt, "o-", lw=2, color="#0f766e")
            plt.plot([0, 1], [0, 1], "--", color="grey", lw=1)
            plt.xlabel("predicted probability"); plt.ylabel("observed frequency")
            plt.title(f"{name}: calibration"); plt.tight_layout()
            plt.savefig(os.path.join(figdir, f"cal_{name}.png"), dpi=140); plt.close()

    print(json.dumps({k: met[k]["pooled"] for k in ("logistic", "gbdt")}, indent=2))
    print("chosen:", chosen)


if __name__ == "__main__":
    main()
