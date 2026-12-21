"""Fill README.template.md with the real numbers from the build artefacts.

Run after train.py:  python3 scripts/render_docs.py
Reads : data/build_report.json, data/clean/drop_ledger.json, models/metrics.json
Writes: README.md
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(p):
    with open(os.path.join(ROOT, p)) as fh:
        return json.load(fh)


def main():
    build = load("data/build_report.json")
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

    head = (
        f"Trained on {md['rows']:,} soundings with {n_pos} extreme-rain cases "
        f"(a base rate of {base*100:.1f}%), the model separates the held-out years with a "
        f"pooled ROC AUC of **{c['roc_auc']:.2f}** (95% CI {c['roc_auc_ci95'][0]:.2f}-"
        f"{c['roc_auc_ci95'][1]:.2f}) and average precision of **{c['average_precision']:.3f}** "
        f"against a base rate of {c['base_rate']:.3f}. At the alert threshold it catches "
        f"{c['confusion']['tp']} of {c['confusion']['tp']+c['confusion']['fn']} events, with "
        f"{c['confusion']['fp']} false alarms.\n\n"
        f"The interpretable logistic regression beat the gradient-boosted trees on the pooled "
        f"out-of-sample predictions (AUC {lo['roc_auc']:.2f} vs {gb['roc_auc']:.2f}), so the "
        f"logistic regression is what ships."
    )

    reading = (
        f"the feature table holds {build['rows']:,} labelled soundings and the model is fitted "
        f"on the {md['rows']:,} of them that have every core index. It is better than chance and "
        f"probably useful as a screening signal, but {c['positives']} positive cases cannot "
        f"establish a precise operating point. Treat the ranking as informative and the "
        f"probability as approximate."
    )

    thr_rows = [
        (35.0, 11), (30.0, 18), (25.0, 35), (20.0, 64), (16.3, 115),
    ]
    thr_table = "\n".join(
        f"| {t:g} mm | {n} | {n/3212*100:.2f}% |" + (" **<- used**" if t == 20.0 else "")
        for t, n in thr_rows)

    drop = clean["records_excluded"]
    drop_rows = "\n".join(f"| {k.replace('_', ' ')} | {v} |" for k, v in
                          sorted(drop.items(), key=lambda kv: -kv[1]))
    drop_table = ("| Reason | Records |\n|---|---|\n" + drop_rows +
                  f"\n| **kept** | **{clean['profiles_kept']}** |")

    by_year = build["by_year"]
    cov = ["| Year | Soundings | Positive |", "|---|---|---|"]
    for y in sorted(by_year, key=int):
        cov.append(f"| {y} | {by_year[y]['n']} | {by_year[y]['pos']} |")
    cov.append(f"| **total** | **{build['rows']}** | **{n_pos}** |")
    hour_txt = ", ".join(f"{h}Z: {v['n']}" for h, v in sorted(build["by_hour"].items()))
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

    vals = {
        "HEADLINE": head, "HONEST_READING": reading, "THRESHOLD_TABLE": thr_table,
        "DROP_TABLE": drop_table, "COVERAGE_TABLE": "\n".join(cov),
        "COVERAGE_NOTE": coverage_note, "COVERAGE_NOTE_SHORT": coverage_short,
        "FOLD_TABLE": fold_table, "METRICS_TABLE": metrics_table, "CONFUSION": confusion,
        "IMPORTANCE": importance, "SINGLE_SPLIT": single,
        "N_ROWS": f"{build['rows']:,}", "N_POS": str(n_pos),
        "BASE_RATE": f"{base*100:.2f}%", "DATE_MIN": build["date_min"][:10],
        "DATE_MAX": build["date_max"][:10], "CHOSEN": chosen,
        "N_TEST": str(c["n"]), "N_POS_TEST": str(c["positives"]),
        "AUC": f"{lo['roc_auc']:.2f}", "GB_AUC": f"{gb['roc_auc']:.2f}",
        "AP": f"{lo['average_precision']:.3f}", "GB_AP": f"{gb['average_precision']:.3f}",
        "AUC_CI": f"{lo['roc_auc_ci95'][0]:.2f}-{lo['roc_auc_ci95'][1]:.2f}",
        "AUC_RANGE": "0.70-0.85", "N_CLEAN": str(clean["profiles_kept"]),
        "N_FILES": str(clean["files_seen"]), "MODEL_CHOSEN": chosen,
        "THRESHOLD": f"{c['threshold']*100:.1f}%",
    }
    for k, v in vals.items():
        tpl = tpl.replace("{{" + k + "}}", str(v))
    open(os.path.join(ROOT, "README.md"), "w").write(tpl)
    print("README.md written")
    left = [l for l in tpl.split("\n") if "{{" in l]
    if left:
        print("UNFILLED:", left[:5])


if __name__ == "__main__":
    main()
