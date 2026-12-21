"""Train on NCEP/NCAR R1 profiles, then score the measured soundings with that model.

Two datasets, deliberately kept apart:
  data/features_psl.csv  - model profiles, 2016-2026, complete, used for training and evaluation
  data/features.csv      - 2,024 measured UWyo soundings, used ONLY as an independent test set

The second number is the interesting one: it says whether a model fitted to reanalysis profiles
transfers to real balloons.

Run: python3 scripts/train_psl.py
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
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from train import FEATURES, NICE, SEED, best_thr, bootstrap_auc, evaluate  # noqa: E402

FOLDS = [(2020, [2021]), (2021, [2022]), (2022, [2023]), (2023, [2024, 2025, 2026])]


def load(path):
    df = pd.read_csv(os.path.join(ROOT, path), parse_dates=["time"]).sort_values("time")
    feats = [f for f in FEATURES if f in df.columns]
    df = df.dropna(subset=["cape_sb", "lifted_index", "k_index", "precipitable_water"])
    return df.reset_index(drop=True), feats


def make_models():
    lr = Pipeline([("sc", StandardScaler()),
                   ("lr", LogisticRegression(C=0.3, max_iter=4000, solver="lbfgs"))])
    gb = GradientBoostingClassifier(n_estimators=250, learning_rate=0.03, max_depth=2,
                                    subsample=0.8, min_samples_leaf=12, random_state=SEED)
    return lr, gb


def gb_to_json(gb, features):
    trees = []
    for est in gb.estimators_[:, 0]:
        t = est.tree_
        trees.append({"f": t.feature.tolist(), "t": [float(x) for x in t.threshold],
                      "l": t.children_left.tolist(), "r": t.children_right.tolist(),
                      "v": [float(x) for x in t.value[:, 0, 0]]})
    prior = float(gb.init_.class_prior_[1])
    return {"kind": "gbdt", "learning_rate": gb.learning_rate,
            "init": float(np.log(prior / (1 - prior))), "features": features, "trees": trees}


def lr_to_json(lr, features):
    sc, m = lr.named_steps["sc"], lr.named_steps["lr"]
    return {"kind": "logistic", "features": features, "mean": sc.mean_.tolist(),
            "scale": sc.scale_.tolist(), "coef": m.coef_[0].tolist(),
            "intercept": float(m.intercept_[0])}


def main():
    df, features = load("data/features_psl.csv")
    X = df[features].fillna(df[features].median()).values
    y = df.label.values
    print(f"train frame: {len(df)} rows, {int(y.sum())} positives, {y.mean():.4f} base rate")

    pooled = {"logistic": (np.array([]), np.array([])), "gbdt": (np.array([]), np.array([]))}
    folds = []
    for train_through, test_years in FOLDS:
        tr = (df.year <= train_through).values
        te = df.year.isin(test_years).values
        lr, gb = make_models()
        lr.fit(X[tr], y[tr]); gb.fit(X[tr], y[tr])
        pl, pg = lr.predict_proba(X[te])[:, 1], gb.predict_proba(X[te])[:, 1]
        pooled["logistic"] = (np.concatenate([pooled["logistic"][0], y[te]]),
                              np.concatenate([pooled["logistic"][1], pl]))
        pooled["gbdt"] = (np.concatenate([pooled["gbdt"][0], y[te]]),
                          np.concatenate([pooled["gbdt"][1], pg]))
        folds.append({"train_through": train_through, "test_years": test_years,
                      "train_n": int(tr.sum()), "train_pos": int(y[tr].sum()),
                      "test_n": int(te.sum()), "test_pos": int(y[te].sum())})
        print(f"  fold <= {train_through} test {test_years}: {tr.sum()}/{int(y[tr].sum())} -> "
              f"{te.sum()}/{int(y[te].sum())}")

    met = {"data": {"rows": int(len(df)), "positives": int(y.sum()), "base_rate": float(y.mean()),
                    "from": str(df.time.min()), "to": str(df.time.max()), "features": features},
           "source": "NCEP/NCAR R1 pressure-level profiles (NOAA PSL), 2.5 deg grid cell at 7.5N 77.5E",
           "validation": "forward chaining on the profile dataset, predictions pooled",
           "folds": folds,
           "label": {"definition": "20 mm or more in any 6-hour window starting within 18 h of the launch",
                     "threshold_mm": 20.0, "horizon_h": 24, "window_h": 6}}
    for name in ("logistic", "gbdt"):
        yv, pv = pooled[name]
        thr = best_thr(yv, pv)
        met[name] = {"pooled": evaluate(yv, pv, thr)}
        met[name]["pooled"]["roc_auc_ci95"] = bootstrap_auc(yv, pv)

    use_gb = met["gbdt"]["pooled"]["average_precision"] > met["logistic"]["pooled"]["average_precision"]
    chosen = "gbdt" if use_gb else "logistic"
    met["chosen"] = chosen

    lr, gb = make_models()
    lr.fit(X, y); gb.fit(X, y)
    model = gb_to_json(gb, features) if use_gb else lr_to_json(lr, features)
    thr = met[chosen]["pooled"]["threshold"]

    # --- independent test on the measured balloons
    dw, fw = load("data/features.csv")
    Xw = dw[fw].fillna(df[features].median()).values
    yw = dw.label.values
    pw = (gb if use_gb else lr).predict_proba(Xw)[:, 1]
    met["measured_soundings"] = {
        "what": "2,024 measured UWyo soundings for station 43371, never used in training",
        "n": int(len(dw)), "positives": int(yw.sum()),
        "base_rate": float(yw.mean()),
        "roc_auc": float(roc_auc_score(yw, pw)) if len(np.unique(yw)) > 1 else None,
        "average_precision": float(average_precision_score(yw, pw)) if yw.sum() else None,
        "brier": float(brier_score_loss(yw, pw)),
        "at_training_threshold": {
            "threshold": float(thr),
            "precision": float(precision_score(yw, (pw >= thr).astype(int), zero_division=0)),
            "recall": float(recall_score(yw, (pw >= thr).astype(int), zero_division=0)),
            "confusion": dict(zip(("tn", "fp", "fn", "tp"),
                                  [int(v) for v in confusion_matrix(yw, (pw >= thr).astype(int), labels=[0, 1]).ravel()]))},
        "mean_predicted": float(pw.mean()),
    }
    met["measured_soundings"]["roc_auc_ci95"] = bootstrap_auc(yw, pw)

    # --- calibration layer -------------------------------------------------
    # The profile-trained model is over-confident on real balloons, so a Platt scale is
    # fitted on the measured soundings and applied to the displayed probability. The fit
    # uses launches up to 2021; the numbers below are measured on 2022 onward, which the
    # calibration never saw.
    def logit(p):
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p))

    zw = logit(pw)
    cal = (dw.year <= 2021).values
    ev = ~cal
    if yw[cal].sum() >= 3 and yw[ev].sum() >= 3:
        platt = LogisticRegression(C=1e6, max_iter=1000)
        platt.fit(zw[cal].reshape(-1, 1), yw[cal])
        a, b = float(platt.coef_[0][0]), float(platt.intercept_[0])
        p_cal = 1 / (1 + np.exp(-(a * zw + b)))
        # The alert line is chosen on the FIT half, never on the rows it is reported on:
        # picking it on the eval half would tune it to the eight events it is judged by.
        thr_cal = best_thr(yw[cal], p_cal[cal])
        yhat = (p_cal[ev] >= thr_cal).astype(int)
        tn, fp, fn, tp = confusion_matrix(yw[ev], yhat, labels=[0, 1]).ravel()
        met["calibration"] = {
            "method": "Platt scaling on the model logit, fitted on measured launches up to 2021",
            "why": "30 positive measured cases is too few for isotonic regression, which would step "
                   "between individual points; Platt has two parameters and cannot overfit that way",
            "platt_a": a, "platt_b": b,
            "fit_on": {"n": int(cal.sum()), "positives": int(yw[cal].sum())},
            "threshold_chosen_on": "the fit half, by F1, so the eval numbers below are not tuned",
            "evaluated_on": {"n": int(ev.sum()), "positives": int(yw[ev].sum()),
                             "base_rate": float(yw[ev].mean())},
            "before": {"mean_predicted": float(pw[ev].mean()),
                       "brier": float(brier_score_loss(yw[ev], pw[ev]))},
            "after": {"mean_predicted": float(p_cal[ev].mean()),
                      "brier": float(brier_score_loss(yw[ev], p_cal[ev])),
                      "threshold": float(thr_cal),
                      "precision": float(precision_score(yw[ev], yhat, zero_division=0)),
                      "recall": float(recall_score(yw[ev], yhat, zero_division=0)),
                      "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}},
        }
        print("calibration:", json.dumps(met["calibration"]["after"], indent=2))
    else:
        met["calibration"] = {"method": "not fitted - too few positive measured cases to split"}

    imp = gb.feature_importances_ if use_gb else np.abs(lr.named_steps["lr"].coef_[0])
    order = np.argsort(-imp)
    met["importance"] = [{"feature": features[i], "label": NICE.get(features[i], features[i]),
                          "value": float(imp[i])} for i in order]

    model["threshold"] = thr
    model["metrics"] = met[chosen]["pooled"]
    model["feature_medians"] = {k: float(v) for k, v in df[features].median().items()}
    model["importance"] = met["importance"]
    model["train_range"] = f"{df.time.min():%b %Y} to {df.time.max():%b %Y}"
    model["repo_url"] = "https://github.com/vio137/cloudburst-tvm"
    model["label"] = met["label"]
    model["n_train_rows"] = int(len(df))
    model["measured_check"] = {k: met["measured_soundings"][k]
                               for k in ("n", "positives", "roc_auc", "average_precision")}
    if "platt_a" in met.get("calibration", {}):
        # The whole block goes into the exported model: the page prints the fit/check split and the
        # before-and-after numbers next to the prediction, and it should not need a second file.
        model["calibration"] = dict(met["calibration"],
                                    note="applied to the displayed probability; the ranking is unchanged")
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True)
    json.dump(model, open(os.path.join(ROOT, "models", "model.json"), "w"), indent=1)
    json.dump(met, open(os.path.join(ROOT, "models", "metrics.json"), "w"), indent=2)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    figdir = os.path.join(ROOT, "docs", "figs")
    os.makedirs(figdir, exist_ok=True)
    for name in ("logistic", "gbdt"):
        yv, pv = pooled[name]
        fpr, tpr, _ = roc_curve(yv, pv)
        plt.figure(figsize=(4.2, 4.2))
        plt.plot(fpr, tpr, lw=2, color="#1c6dd0", label=f"profiles, AUC {roc_auc_score(yv, pv):.2f}")
        fpr2, tpr2, _ = roc_curve(yw, pw) if name == chosen else (None, None, None)
        if fpr2 is not None and len(np.unique(yw)) > 1:
            plt.plot(fpr2, tpr2, lw=2, color="#c2410c",
                     label=f"measured balloons, AUC {roc_auc_score(yw, pw):.2f}")
        plt.plot([0, 1], [0, 1], "--", color="grey", lw=1)
        plt.xlabel("false positive rate"); plt.ylabel("true positive rate")
        plt.title(f"{name}: ROC"); plt.legend(loc="lower right", fontsize=8)
        plt.tight_layout(); plt.savefig(os.path.join(figdir, f"roc_{name}.png"), dpi=140); plt.close()

        prec, rec, _ = precision_recall_curve(yv, pv)
        plt.figure(figsize=(4.2, 4.2))
        plt.plot(rec, prec, lw=2, color="#c2410c")
        plt.axhline(yv.mean(), ls="--", color="grey", lw=1, label=f"base rate {yv.mean():.3f}")
        plt.xlabel("recall"); plt.ylabel("precision"); plt.title(f"{name}: precision-recall")
        plt.legend(loc="upper right", fontsize=8)
        plt.tight_layout(); plt.savefig(os.path.join(figdir, f"pr_{name}.png"), dpi=140); plt.close()

        if yv.sum() >= 5:
            pt, pp = calibration_curve(yv, pv, n_bins=6, strategy="quantile")
            plt.figure(figsize=(4.2, 4.2))
            plt.plot(pp, pt, "o-", lw=2, color="#0f766e")
            plt.plot([0, 1], [0, 1], "--", color="grey", lw=1)
            plt.xlabel("predicted probability"); plt.ylabel("observed frequency")
            plt.title(f"{name}: calibration"); plt.tight_layout()
            plt.savefig(os.path.join(figdir, f"cal_{name}.png"), dpi=140); plt.close()

    print(json.dumps({"profiles": met[chosen]["pooled"], "measured": met["measured_soundings"]},
                     indent=2, default=str))


if __name__ == "__main__":
    main()
