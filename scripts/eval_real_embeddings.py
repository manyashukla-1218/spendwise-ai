import json
import time
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

N = 20000  # same sample for both models, so the comparison is fair
P = "data/real/purchase-order-data-2012-2015-.csv"

df = pd.read_csv(P, low_memory=False)
df = df[df["Normalized UNSPSC"].notna()].copy()
df["label"] = df["Normalized UNSPSC"].astype(int).astype(str).str.zfill(8).str[:2]
text = (
    df["Item Name"].fillna("").astype(str)
    + " "
    + df["Item Description"].fillna("").astype(str)
)
df["text"] = text.str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
df = df[df["text"].str.len() > 2].drop_duplicates(subset="text")

counts = df["label"].value_counts()
df["label"] = df["label"].where(df["label"].isin(counts[counts >= 1000].index), "other")
df = df.sample(n=min(N, len(df)), random_state=42)
print("rows:", len(df), "classes:", df["label"].nunique())

Xtr, Xte, ytr, yte = train_test_split(
    df["text"], df["label"], test_size=0.2, random_state=42, stratify=df["label"]
)


def evaluate(name, A, B):
    t = time.time()
    clf = LogisticRegression(max_iter=300, C=5.0)
    clf.fit(A, ytr)
    proba = clf.predict_proba(B)
    pred = clf.classes_[proba.argmax(axis=1)]
    conf = proba.max(axis=1)
    ok = pred == yte.values
    acc = accuracy_score(yte, pred)
    mf1 = f1_score(yte, pred, average="macro")
    bins = np.linspace(0, 1, 11)
    ece = 0.0
    for i in range(10):
        m = (conf > bins[i]) & (conf <= bins[i + 1])
        if m.any():
            ece += m.mean() * abs(ok[m].mean() - conf[m].mean())
    m6 = conf >= 0.6
    res = {
        "model": name,
        "accuracy": round(float(acc), 4),
        "macro_f1": round(float(mf1), 4),
        "ece": round(float(ece), 4),
        "auto_accepted_at_0.6": round(float(m6.mean()), 4),
        "accuracy_on_auto_accepted": (
            round(float(ok[m6].mean()), 4) if m6.any() else None
        ),
    }
    print(f"{name}: {res}  ({time.time() - t:.0f}s)")
    return res


results = []

# 1) TF-IDF baseline (same settings as eval_real.py)
vec = TfidfVectorizer(
    ngram_range=(1, 2), min_df=2, max_features=50000, sublinear_tf=True
)
results.append(evaluate("tfidf", vec.fit_transform(Xtr), vec.transform(Xte)))

# 2) Sentence embeddings
from sentence_transformers import SentenceTransformer

enc = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
t = time.time()
Etr = enc.encode(
    Xtr.tolist(), batch_size=64, show_progress_bar=True, normalize_embeddings=True
)
Ete = enc.encode(
    Xte.tolist(), batch_size=64, show_progress_bar=True, normalize_embeddings=True
)
print(f"embedding time: {time.time() - t:.0f}s")
results.append(evaluate("minilm_embeddings", Etr, Ete))

# 3) TF-IDF + embeddings together
from scipy.sparse import hstack, csr_matrix

results.append(
    evaluate(
        "tfidf+embeddings",
        hstack([vec.transform(Xtr), csr_matrix(Etr)]).tocsr(),
        hstack([vec.transform(Xte), csr_matrix(Ete)]).tocsr(),
    )
)

out = {
    "dataset": "California PO 2012-2015",
    "sample_rows": int(len(df)),
    "n_train": int(len(ytr)),
    "n_test": int(len(yte)),
    "results": results,
}
with open("docs/ml-real-embeddings.json", "w") as f:
    json.dump(out, f, indent=2)
print("saved docs/ml-real-embeddings.json")
