import pandas as pd

p = "data/real/purchase-order-data-2012-2015-.csv"
df = pd.read_csv(p, low_memory=False)

print("rows:", len(df))
lab = df["Normalized UNSPSC"].notna()
print("rows with UNSPSC label:", int(lab.sum()), f"({lab.mean():.1%})")

l = df[lab].copy()
l["seg"] = l["Normalized UNSPSC"].astype(int).astype(str).str.zfill(8).str[:2]
print("\nunique segments:", l["seg"].nunique())
print(l["seg"].value_counts().head(15))

d = l["Item Description"].fillna("").astype(str)
print("\nmedian description length:", int(d.str.len().median()))
print("unique descriptions:", d.nunique())
print("\nsample rows:")
print(l[["Item Name", "Item Description", "seg"]].sample(8, random_state=1).to_string())

print("\nunique suppliers:", df["Supplier Name"].nunique())
print("\nUnit Price sample:", df["Unit Price"].head(5).tolist())