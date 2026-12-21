p = "/workspace/cloudburst-tvm/scripts/render_docs.py"
s = open(p).read()

start = s.index('    head = (')
end = s.index('    reading = (')
new_head = '''    which = (f"The interpretable logistic regression beat the gradient-boosted trees on the pooled "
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
        f"against a base rate of {c['base_rate']:.3f}. At the alert threshold it catches "
        f"{c['confusion']['tp']} of {c['confusion']['tp']+c['confusion']['fn']} events, with "
        f"{c['confusion']['fp']} false alarms.\\n\\n" + which
    )

'''
s = s[:start] + new_head + s[end:]
open(p, "w").write(s)
print("head rebuilt")
