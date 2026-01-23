from __future__ import annotations
import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
from config import SEED
from src.persistence.csv_store import CSVStore

def generate_synthetic_history(store: CSVStore, df_raw: pd.DataFrame, n_customers: int = 120, n_orders: int = 1200):
    rng = np.random.default_rng(SEED)

    orders = store.read("orders")
    if not orders.empty and "is_synthetic" in orders.columns:
        if (pd.to_numeric(orders["is_synthetic"], errors="coerce").fillna(0).astype(int) == 1).any():
            return (0, 0)

    cust = store.read("customers")
    if cust.empty:
        cust_pool = pd.DataFrame({
            "customer_id": np.arange(1, n_customers+1),
            "customer_name": [f"Cliente_{i:03d}" for i in range(1, n_customers+1)],
            "created_at": datetime.utcnow().isoformat()
        })
        store.write("customers", cust_pool)
        cust = cust_pool

    prod = store.read("products")

    pop = df_raw.groupby(["food_item","category"])["quantity"].sum().reset_index()
    pop = pop.merge(prod, on=["food_item","category"], how="left").dropna(subset=["product_id"])
    w = pop["quantity"].to_numpy().astype(float)
    w = w / w.sum()

    min_ts = pd.to_datetime(df_raw["order_ts"], errors="coerce").min()
    max_ts = pd.to_datetime(df_raw["order_ts"], errors="coerce").max()
    days_span = int((max_ts - min_ts).days + 1) if pd.notna(min_ts) and pd.notna(max_ts) else 30

    ranks = np.arange(1, len(cust)+1)
    cw = 1 / (ranks ** 1.2)
    cw = cw / cw.sum()
    cust_ids = rng.choice(cust["customer_id"].to_numpy(), size=n_orders, replace=True, p=cw)

    df_raw["order_hour"] = pd.to_datetime(df_raw["order_ts"], errors="coerce").dt.hour
    hour_weights = df_raw["order_hour"].value_counts().reindex(range(24), fill_value=1).to_numpy().astype(float)
    hour_weights = hour_weights / hour_weights.sum()

    base = pd.to_datetime(min_ts).normalize() if pd.notna(min_ts) else pd.Timestamp(datetime.utcnow().date())
    days = rng.integers(0, max(days_span,1), size=n_orders)
    hours = rng.choice(np.arange(24), size=n_orders, p=hour_weights)
    minutes = rng.integers(0, 60, size=n_orders)
    seconds = rng.integers(0, 60, size=n_orders)
    ts_list = [(base + pd.Timedelta(days=int(d), hours=int(h), minutes=int(m), seconds=int(s))).isoformat()
               for d,h,m,s in zip(days, hours, minutes, seconds)]

    payments = rng.choice(df_raw["payment_method"].unique(), size=n_orders, replace=True)
    branches = rng.choice([1,2,3], size=n_orders, replace=True)

    order_id_start = store.next_id("orders", "order_id", start=1)
    oi_id_start = store.next_id("order_items", "order_item_id", start=1)

    new_orders, new_items = [], []
    oi_counter = 0

    for i in range(n_orders):
        oid = order_id_start + i
        cid = int(cust_ids[i])
        bid = int(branches[i])
        pay = str(payments[i])
        ts = ts_list[i]

        k = int(rng.integers(1, 5))
        chosen = rng.choice(pop["product_id"].to_numpy().astype(int), size=k, replace=True, p=w)
        qtys = rng.integers(1, 4, size=k)

        total = 0.0
        for pid, qn in zip(chosen, qtys):
            price = float(prod.loc[pd.to_numeric(prod["product_id"], errors="coerce") == pid, "sale_price"].iloc[0])
            lt = price * int(qn)
            total += lt
            new_items.append({
                "order_item_id": oi_id_start + oi_counter,
                "order_id": oid,
                "product_id": pid,
                "quantity": int(qn),
                "unit_price": price,
                "line_total": float(lt),
            })
            oi_counter += 1

        new_orders.append({
            "order_id": oid,
            "customer_id": cid,
            "branch_id": bid,
            "order_ts": ts,
            "status": "PAID",
            "payment_method": pay,
            "total_amount": float(total),
            "is_synthetic": 1,
        })

    store.append("orders", pd.DataFrame(new_orders))
    store.append("order_items", pd.DataFrame(new_items))
    return (len(new_orders), len(new_items))

def compute_rfm(store: CSVStore) -> pd.DataFrame:
    orders = store.read("orders")
    orders["order_ts"] = pd.to_datetime(orders.get("order_ts"), errors="coerce")
    orders["customer_id"] = pd.to_numeric(orders.get("customer_id"), errors="coerce")
    orders["order_id"] = pd.to_numeric(orders.get("order_id"), errors="coerce")
    orders["total_amount"] = pd.to_numeric(orders.get("total_amount"), errors="coerce").fillna(0.0)

    paid = orders[(orders.get("status") == "PAID") & orders["order_ts"].notna() & orders["customer_id"].notna() & orders["order_id"].notna()].copy()
    paid["customer_id"] = paid["customer_id"].astype(int)
    paid["order_id"] = paid["order_id"].astype(int)

    snapshot = paid["order_ts"].max() + pd.Timedelta(days=1)

    rfm = paid.groupby("customer_id").agg(
        Recency=("order_ts", lambda x: int((snapshot - x.max()).days)),
        Frequency=("order_id", "nunique"),
        Monetary=("total_amount", "sum")
    ).reset_index()

    def qscore(s, reverse=False):
        s = pd.to_numeric(s, errors="coerce")
        if reverse:
            s = -s
        try:
            return pd.qcut(s.rank(method="first"), 5, labels=[1,2,3,4,5], duplicates="drop").astype(int)
        except Exception:
            return pd.cut(s.rank(method="first"), 5, labels=[1,2,3,4,5]).astype(int)

    rfm["R_score"] = qscore(rfm["Recency"], reverse=True)
    rfm["F_score"] = qscore(rfm["Frequency"])
    rfm["M_score"] = qscore(rfm["Monetary"])

    def label(row):
        r, f, m = int(row["R_score"]), int(row["F_score"]), int(row["M_score"])
        if r >= 4 and f >= 4 and m >= 4:
            return "VIP"
        if r >= 4 and f >= 3:
            return "Leales"
        if r <= 2 and f >= 3:
            return "En riesgo"
        if r <= 2 and f <= 2:
            return "Recuperables"
        if r >= 4 and f <= 2:
            return "Nuevos"
        return "Regular"

    rfm["Segment"] = rfm.apply(label, axis=1)

    if "is_synthetic" in paid.columns:
        paid["is_synthetic"] = pd.to_numeric(paid["is_synthetic"], errors="coerce").fillna(0).astype(int)
        share = paid.groupby("customer_id")["is_synthetic"].mean().reset_index().rename(columns={"is_synthetic":"SyntheticShare"})
        rfm = rfm.merge(share, on="customer_id", how="left")
    else:
        rfm["SyntheticShare"] = 0.0

    return rfm

def export_rfm_outputs(rfm: pd.DataFrame, fig_dir: str) -> dict:
    os.makedirs(fig_dir, exist_ok=True)

    seg = rfm["Segment"].value_counts().reset_index()
    seg.columns = ["Segment", "Count"]
    seg["Pct"] = (seg["Count"] / seg["Count"].sum() * 100).round(2)
    seg_path = os.path.join(fig_dir, "rfm_segment_distribution.csv")
    seg.to_csv(seg_path, index=False)

    plt.figure()
    rfm["Segment"].value_counts().plot(kind="bar")
    plt.title("Segmentos RFM")
    plt.xlabel("Segmento")
    plt.ylabel("# Clientes")
    plt.xticks(rotation=45)
    fig_path = os.path.join(fig_dir, "rfm_segments.png")
    plt.tight_layout(); plt.savefig(fig_path, dpi=160); plt.close()

    vip = rfm[rfm["Segment"] == "VIP"].sort_values(["Monetary","Frequency"], ascending=False).head(10)
    risk = rfm[rfm["Segment"] == "En riesgo"].sort_values(["Frequency","Monetary"], ascending=False).head(10)
    vip_path = os.path.join(fig_dir, "rfm_top_vip.csv")
    risk_path = os.path.join(fig_dir, "rfm_top_en_riesgo.csv")
    vip.to_csv(vip_path, index=False)
    risk.to_csv(risk_path, index=False)

    return {
        "rfm_segment_distribution": seg_path,
        "rfm_segment_chart": fig_path,
        "rfm_top_vip": vip_path,
        "rfm_top_en_riesgo": risk_path,
    }
