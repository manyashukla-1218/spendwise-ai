import json
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

P = "data/real/purchase-order-data-2012-2015-.csv"
df = pd.read_csv(P, low_memory=False)
df = df[df["Normalized UNSPSC"].notna()].copy()

df["label"] = df["Normalized UNSPSC"].astype(int).astype(str).str.zfill(8).str[:2]
text = df["Item Name"].fillna("").astype(str) + " " + df["Item Description"].fillna("").astype(str)
df["text"] = text.str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
df = df[df["text"].str.len() > 2]

# remove duplicate texts so the same text never lands in both train and test
before = len(df)
df = df.drop_duplicates(subset="text")
print(f"rows after label filter: {before}, after text dedupe: {len(df)}")

# rare segments -> "other"
counts = df["label"].value_counts()
keep = counts[counts >= 1000].index
df["label"] = df["label"].where(df["label"].isin(keep), "other")
print("classes:", df["label"].nunique())

# sample for speed on a laptop
df = df.sample(n=min(60000, len(df)), random_state=42)

Xtr, Xte, ytr, yte = train_test_split(
    df["text"], df["label"], test_size=0.2, random_state=42, stratify=df["label"]
)

vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=50000, sublinear_tf=True)
A = vec.fit_transform(Xtr)
B = vec.transform(Xte)

clf = LogisticRegression(max_iter=300, C=5.0)
clf.fit(A, ytr)

proba = clf.predict_proba(B)
pred = clf.classes_[proba.argmax(axis=1)]
conf = proba.max(axis=1)
correct = (pred == yte.values)

acc = accuracy_score(yte, pred)
mf1 = f1_score(yte, pred, average="macro")
print(f"\nREAL DATA  accuracy={acc:.3f}  macro_f1={mf1:.3f}  n_train={len(ytr)}  n_test={len(yte)}")

print("\nconfidence threshold -> auto-accepted share and accuracy of those")
rows = []
for t in (0.4, 0.6, 0.8):
    m = conf >= t
    a = correct[m].mean() if m.any() else float("nan")
    print(f"  conf>={t}: auto-accepted {m.mean():.1%}, accuracy on them {a:.3f}")
    rows.append({"threshold": t, "auto_accepted": round(float(m.mean()), 4), "accuracy": round(float(a), 4)})

# expected calibration error, 10 bins
bins = np.linspace(0, 1, 11)
ece = 0.0
for i in range(10):
    m = (conf > bins[i]) & (conf <= bins[i + 1])
    if m.any():
        ece += m.mean() * abs(correct[m].mean() - conf[m].mean())
print(f"\nexpected calibration error (ECE) = {ece:.3f}  (lower is better)")

out = {"dataset": "California Purchase Order Data 2012-2015", "label": "UNSPSC segment (2-digit)",
       "n_train": int(len(ytr)), "n_test": int(len(yte)), "accuracy": round(float(acc), 4),
       "macro_f1": round(float(mf1), 4), "ece": round(float(ece), 4), "thresholds": rows}
with open("docs/ml-real-results.json", "w") as f:
    json.dump(out, f, indent=2)
print("\nsaved docs/ml-real-results.json")