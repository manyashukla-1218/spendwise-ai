import json
import mlflow

mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.set_experiment("spendwise-real-data-classification")

with open("docs/ml-real-results.json") as f:
    full = json.load(f)
with open("docs/ml-real-embeddings.json") as f:
    emb = json.load(f)

DATASET = "California PO 2012-2015"

# Run 1: TF-IDF on the 60,000-row sample (from eval_real.py)
with mlflow.start_run(run_name="tfidf_60k_sample"):
    mlflow.log_params(
        {
            "dataset": DATASET,
            "label": "UNSPSC segment (2-digit)",
            "model": "tfidf+logreg",
            "sample_rows": full["n_train"] + full["n_test"],
            "n_train": full["n_train"],
            "n_test": full["n_test"],
        }
    )
    mlflow.log_metrics(
        {
            "accuracy": full["accuracy"],
            "macro_f1": full["macro_f1"],
            "ece": full["ece"],
        }
    )
    for t in full["thresholds"]:
        k = int(round(t["threshold"] * 100))
        mlflow.log_metric(f"auto_accepted_at_{k}", t["auto_accepted"])
        mlflow.log_metric(f"accuracy_on_auto_accepted_at_{k}", t["accuracy"])
    mlflow.log_artifact("docs/ml-real-results.json")

# Runs 2-4: 20,000-row comparison (from eval_real_embeddings.py)
for r in emb["results"]:
    with mlflow.start_run(run_name=f"{r['model']}_20k_sample"):
        mlflow.log_params(
            {
                "dataset": DATASET,
                "label": "UNSPSC segment (2-digit)",
                "model": r["model"],
                "sample_rows": emb["sample_rows"],
                "n_train": emb["n_train"],
                "n_test": emb["n_test"],
            }
        )
        mlflow.log_metrics(
            {
                "accuracy": r["accuracy"],
                "macro_f1": r["macro_f1"],
                "ece": r["ece"],
                "auto_accepted_at_60": r["auto_accepted_at_0.6"],
                "accuracy_on_auto_accepted_at_60": r["accuracy_on_auto_accepted"],
            }
        )
        mlflow.log_artifact("docs/ml-real-embeddings.json")

print("logged 4 runs to mlflow.db")
