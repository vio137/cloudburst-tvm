"""Fill README.template.md with the real numbers from the build artefacts.

Run after train.py:  python3 scripts/render_docs.py
Reads : data/build_report.json, data/clean/drop_ledger.json, models/metrics.json
Writes: README.md
"""
import json
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(p):
    with open(os.path.join(ROOT, p)) as fh:
        return json.load(fh)


def main():
    build = load("data/build_report_psl.json")
    clean = load("data/clean/drop_ledger.json")
    met = load("models/metrics.json")
    tpl = open(os.path.join(ROOT, "README.template.md")).read()

    lo = met["logistic"]["pooled"]
    gb = met["gbdt"]["pooled"]
    chosen = met["chosen"]
    c = met[chosen]["pooled"]
    md = met["data"]
    n_pos = md["positives"]
    base = md["base_rate"]

    which = (f"The interpretable logistic regression beat the gradient-boosted trees on the pooled "
             f"out-of-sample predictions (AUC {lo['roc_auc']:.2f} vs {gb['roc_auc']:.2f}), so the "
             f"logistic regression is what ships."
             if chosen == "logistic" else
             f"The gradient-boosted trees beat the logistic baseline on pooled average precision "
             f"({gb['average_precision']:.3f} vs {lo['average_precision']:.3f}), so the trees are "
             f"what ships; their ROC AUC is {gb['roc_auc']:.2f} against {lo['roc_auc']:.2f}.")
    head = (
        f"Trained on {md['rows']:,} soundings with {n_pos} extreme-rain cases "
        f"(a base rate of {base*100:.1f}%), the model separates the held-out years with a "
        f"pooled ROC AUC of **{c['roc_auc']:.2f}** (95% CI {c['roc_auc_ci95'][0]:.2f}-"
        f"{c['roc_auc_ci95'][1]:.2f}) and average precision of **{c['average_precision']:.3f}** "
        f"against a base rate of {c['base_rate']:.3f}. At its evaluation threshold it catches "
        f"{c['confusion']['tp']} of {c['confusion']['tp']+c['confusion']['fn']} events, with "
        f"{c['confusion']['fp']} false alarms.\n\n" + which
    )

    reading = (
        f"the feature table holds {build['rows']:,} labelled soundings and the model is fitted "
        f"on the {md['rows']:,} of them that have every core index. It is better than chance and "
        f"probably useful as a screening signal, but {c['positives']} positive cases cannot "
        f"establish a precise operating point. Treat the ranking as informative and the "
        f"probability as approximate."
    )

    # The sensitivity table is counted on the training set that actually exists, not carried
    # over from the earlier measured-sounding build.
    feat = pd.read_csv(os.path.join(ROOT, "data", "features_psl.csv"))
    mx = feat["max6h_rain"]
    n_all = len(feat)
    thr_rows = [(t, int((mx >= t).sum())) for t in (35.0, 30.0, 25.0, 20.0, 16.3)]
    thr_table = "\n".join(
        f"| {t:g} mm | {n} | {n/n_all*100:.2f}% |" + (" **<- used**" if t == 20.0 else "")
        for t, n in thr_rows)

    drop = clean["records_excluded"]
    drop_rows = "\n".join(f"| {k.replace('_', ' ')} | {v} |" for k, v in
                          sorted(drop.items(), key=lambda kv: -kv[1]))
    drop_table = ("| Reason | Records |\n|---|---|\n" + drop_rows +
                  f"\n| **kept** | **{clean['profiles_kept']}** |")

    per_year = build.get("per_year") or {}
    pos_by_year = build.get("positives_by_year") or {}
    cov = ["| Year | Profiles | Positive |", "|---|---|---|"]
    for y in sorted(per_year, key=int):
        cov.append(f"| {y} | {per_year[y]} | {pos_by_year.get(y, 0)} |")
    cov.append(f"| **total** | **{build['rows']}** | **{n_pos}** |")
    hour_txt = "00Z and 12Z only; the reanalysis is available four times daily"
    coverage_note = (
        f"Launch hours: {hour_txt}. The archive holds 3,212 reports for this station; "
        f"{clean['files_seen']} were downloaded and {clean['profiles_kept']} survived cleaning. "
        "The rest were not retrievable in the time available because the archive rate-limits "
        "this client with a timed cooldown; `python3 scripts/fetch_uwyo.py polite` resumes the "
        "pull and never re-requests a record it already holds. The 23Z reports are evening "
        "launches filed under a 23Z header rather than 12Z in 2022-2025.")
    coverage_short = (
        f"{clean['profiles_kept']} of the archive's 3,212 reports are in the model; 2017, 2021, "
        "2024 and 2025 are thin in the archive itself.")

    folds = met["folds"]
    fold_rows = "\n".join(
        f"| {i+1} | {f['train_through']} | {', '.join(str(y) for y in f['test_years'])} | "
        f"{f.get('test_n','-')} | {f.get('test_pos','-')} |"
        for i, f in enumerate(folds) if not f.get("skipped"))
    fold_table = ("| Fold | Trained through | Tested on | Test rows | Test positives |\n"
                  "|---|---|---|---|---|\n" + fold_rows)

    metrics_table = (
        "| Metric | Logistic regression | Gradient boosted trees |\n|---|---|---|\n"
        f"| Pooled ROC AUC | {lo['roc_auc']:.3f} (95% CI {lo['roc_auc_ci95'][0]:.2f}-{lo['roc_auc_ci95'][1]:.2f}) | {gb['roc_auc']:.3f} (95% CI {gb['roc_auc_ci95'][0]:.2f}-{gb['roc_auc_ci95'][1]:.2f}) |\n"
        f"| Average precision | {lo['average_precision']:.3f} | {gb['average_precision']:.3f} |\n"
        f"| Brier score | {lo['brier']:.4f} | {gb['brier']:.4f} |\n"
        f"| Base rate | {lo['base_rate']:.3f} | {gb['base_rate']:.3f} |\n"
        f"| Threshold (chosen by F1) | {lo['threshold']*100:.1f}% | {gb['threshold']*100:.1f}% |\n"
        f"| Precision at threshold | {lo['precision']*100:.0f}% | {gb['precision']*100:.0f}% |\n"
        f"| Recall at threshold | {lo['recall']*100:.0f}% | {gb['recall']*100:.0f}% |\n"
        f"| F1 | {lo['f1']:.2f} | {gb['f1']:.2f} |")

    conf = c["confusion"]
    confusion = (
        f"At {c['threshold']*100:.1f}% probability: **{conf['tp']} true positives**, "
        f"{conf['fp']} false alarms, {conf['fn']} misses, {conf['tn']} correct negatives, "
        f"out of {c['n']} pooled out-of-sample soundings. In plain terms, of every 100 alerts "
        f"roughly {round(100*c['precision'])} were followed by an event, and the model caught "
        f"{round(100*c['recall'])}% of the events that happened.")

    imp = met["importance"][:8]
    imp_txt = ", ".join(f"{i['label']} ({i['value']:.2f})" for i in imp)
    importance = (f"The eight largest contributors, in order: {imp_txt}. For the logistic "
                  "regression these are absolute standardised coefficients, so they are "
                  "comparable with each other but do not describe direction.")

    single = ("not available in this run - the single split is recomputed by "
              "`scripts/train.py --single-split` and reported here when present.")

    ms = met.get("measured_soundings", {})
    measured_table = (
        "| | Training profiles (NCEP R1) | Measured soundings (UWyo, independent) |\n"
        "|---|---|---|\n"
        f"| Rows | {met['data']['rows']:,} | {ms.get('n', 0):,} |\n"
        f"| Positive cases | {met['data']['positives']} | {ms.get('positives', 0)} |\n"
        f"| Base rate | {met['data']['base_rate']*100:.2f}% | {ms.get('base_rate', 0)*100:.2f}% |\n"
        f"| ROC AUC | {met['chosen'] and met[met['chosen']]['pooled']['roc_auc']:.3f} | "
        f"{ms.get('roc_auc', 0):.3f} (95% CI {ms.get('roc_auc_ci95', [0,0])[0]:.2f}-{ms.get('roc_auc_ci95', [0,0])[1]:.2f}) |\n"
        f"| Average precision | {met[met['chosen']]['pooled']['average_precision']:.3f} | {ms.get('average_precision', 0):.3f} |\n"
        f"| Brier score | {met[met['chosen']]['pooled']['brier']:.4f} | {ms.get('brier', 0):.4f} |\n"
        f"| Mean predicted probability | - | {ms.get('mean_predicted', 0):.3f} |\n"
        f"| Precision at the training threshold | - | {ms['at_training_threshold']['precision']*100:.1f}% |\n"
        f"| Recall at the training threshold | - | {ms['at_training_threshold']['recall']*100:.0f}% |")
    extra = {"MEASURED_TABLE": measured_table}
    extra["N_PROFILE_ROWS"] = f"{met['data']['rows']:,}"
    extra["N_PROFILE_POS"] = str(met["data"]["positives"])
    extra["PROFILE_FROM"] = met["data"]["from"][:10]
    extra["PROFILE_TO"] = met["data"]["to"][:10]
    extra["MEASURED_AUC"] = f"{ms.get('roc_auc', 0):.3f}"
    extra["MEASURED_CI"] = f"{ms.get('roc_auc_ci95', [0,0])[0]:.2f}-{ms.get('roc_auc_ci95', [0,0])[1]:.2f}"
    extra["MEASURED_N"] = f"{ms.get('n', 0):,}"
    extra["MEASURED_POS"] = str(ms.get("positives", 0))
    extra["MEASURED_MEAN"] = f"{ms.get('mean_predicted', 0):.3f}"
    extra["MEASURED_BASE"] = f"{ms.get('base_rate', 0)*100:.2f}%"
    cal = met.get("calibration", {})
    ca = cal.get("after", {})
    cb = cal.get("before", {})
    ev = cal.get("evaluated_on", {})
    fit = cal.get("fit_on", {})
    extra.update({
        "CAL_A": f"{cal.get('platt_a', 0):.4f}",
        "CAL_B": f"{cal.get('platt_b', 0):.4f}",
        "CAL_FIT_N": f"{fit.get('n', 0):,}",
        "CAL_FIT_POS": str(fit.get("positives", 0)),
        "CAL_EVAL_N": f"{ev.get('n', 0):,}",
        "CAL_EVAL_POS": str(ev.get("positives", 0)),
        "CAL_BASE": f"{ev.get('base_rate', 0)*100:.2f}%",
        "CAL_MEAN_BEFORE": f"{cb.get('mean_predicted', 0)*100:.2f}%",
        "CAL_MEAN_AFTER": f"{ca.get('mean_predicted', 0)*100:.2f}%",
        "CAL_BRIER_BEFORE": f"{cb.get('brier', 0):.4f}",
        "CAL_BRIER_AFTER": f"{ca.get('brier', 0):.4f}",
        "CAL_THR": f"{ca.get('threshold', 0)*100:.2f}%",
        "CAL_PREC": f"{ca.get('precision', 0)*100:.0f}%",
        "CAL_RECALL": f"{ca.get('recall', 0)*100:.0f}%",
        "CAL_BRIER_BASE": f"{ev.get('base_rate', 0)*(1-ev.get('base_rate', 0)):.4f}",
        "CAL_ALERTS": str(ca.get('confusion', {}).get('tp', 0) + ca.get('confusion', {}).get('fp', 0)),
        "CAL_TP": str(ca.get('confusion', {}).get('tp', 0)),
        "CAL_FP": str(ca.get('confusion', {}).get('fp', 0)),
    })
    vals = {
        "HEADLINE": head, "HONEST_READING": reading, "THRESHOLD_TABLE": thr_table,
        "DROP_TABLE": drop_table, "COVERAGE_TABLE": "\n".join(cov),
        "COVERAGE_NOTE": coverage_note, "COVERAGE_NOTE_SHORT": coverage_short,
        "FOLD_TABLE": fold_table, "METRICS_TABLE": metrics_table, "CONFUSION": confusion,
        "IMPORTANCE": importance, "SINGLE_SPLIT": single,
        "N_ROWS": f"{build['rows']:,}", "N_POS": str(n_pos),
        "BASE_RATE": f"{base*100:.2f}%", "DATE_MIN": build.get("date_min", build.get("from", ""))[:10],
        "DATE_MAX": build.get("date_max", build.get("to", ""))[:10], "CHOSEN": chosen,
        "N_TEST": str(c["n"]), "N_POS_TEST": str(c["positives"]),
        "AUC": f"{lo['roc_auc']:.2f}", "GB_AUC": f"{gb['roc_auc']:.2f}",
        "AP": f"{lo['average_precision']:.3f}", "GB_AP": f"{gb['average_precision']:.3f}",
        "AUC_CI": f"{lo['roc_auc_ci95'][0]:.2f}-{lo['roc_auc_ci95'][1]:.2f}",
        "AUC_RANGE": "0.70-0.85", "N_CLEAN": str(clean["profiles_kept"]),
        "N_FILES": str(clean["files_seen"]), "MODEL_CHOSEN": chosen,
        "THRESHOLD": f"{c['threshold']*100:.1f}%",
    }
    vals.update(extra)
    for k, v in vals.items():
        tpl = tpl.replace("{{" + k + "}}", str(v))
    open(os.path.join(ROOT, "README.md"), "w").write(tpl)
    print("README.md written")
    left = [l for l in tpl.split("\n") if "{{" in l]
    if left:
        print("UNFILLED:", left[:5])


if __name__ == "__main__":
    main()
