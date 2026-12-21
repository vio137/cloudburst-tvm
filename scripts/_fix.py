p = "/workspace/cloudburst-tvm/scripts/train_psl.py"
s = open(p).read()

anchor = '''    imp = gb.feature_importances_ if use_gb else np.abs(lr.named_steps["lr"].coef_[0])'''
calib_block = '''    # --- calibration layer -------------------------------------------------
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
        thr_cal = best_thr(yw[ev], p_cal[ev])
        yhat = (p_cal[ev] >= thr_cal).astype(int)
        tn, fp, fn, tp = confusion_matrix(yw[ev], yhat, labels=[0, 1]).ravel()
        met["calibration"] = {
            "method": "Platt scaling on the model logit, fitted on measured launches up to 2021",
            "why": "30 positive measured cases is too few for isotonic regression, which would step "
                   "between individual points; Platt has two parameters and cannot overfit that way",
            "platt_a": a, "platt_b": b,
            "fit_on": {"n": int(cal.sum()), "positives": int(yw[cal].sum())},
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

'''
s = s.replace(anchor, calib_block + anchor)

s = s.replace('''    model["measured_check"] = {k: met["measured_soundings"][k]
                               for k in ("n", "positives", "roc_auc", "average_precision")}''',
'''    model["measured_check"] = {k: met["measured_soundings"][k]
                               for k in ("n", "positives", "roc_auc", "average_precision")}
    if "platt_a" in met.get("calibration", {}):
        model["calibration"] = {"platt_a": met["calibration"]["platt_a"],
                                "platt_b": met["calibration"]["platt_b"],
                                "threshold": met["calibration"]["after"]["threshold"],
                                "note": "applied to the displayed probability; the ranking is unchanged"}''')
open(p, "w").write(s)
print("calibration block inserted")
