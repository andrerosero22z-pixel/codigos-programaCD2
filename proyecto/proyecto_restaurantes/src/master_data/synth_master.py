from __future__ import annotations
import os
import pandas as pd
import numpy as np
from datetime import datetime

from config import SEED, RAW_DATASET_NAME
from src.persistence.csv_store import CSVStore

def load_raw(raw_dir: str) -> pd.DataFrame:
    raw_path = os.path.join(raw_dir, RAW_DATASET_NAME)
    if not os.path.exists(raw_path):
        raise FileNotFoundError(f"No se encontró {raw_path}. Coloca el CSV en data/raw/")
    df = pd.read_csv(raw_path)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    df["order_ts"] = pd.to_datetime(df["order_time"], errors="coerce")
    df["order_date"] = df["order_ts"].dt.date.astype(str)
    df["order_hour"] = df["order_ts"].dt.hour
    df["day_of_week"] = df["order_ts"].dt.day_name()
    df["line_total"] = df["quantity"] * df["price"]
    return df

def generate_master_data(df_raw: pd.DataFrame):
    rng = np.random.default_rng(SEED)

    branches = pd.DataFrame([
        {"branch_id": 1, "branch_name": "Sucursal Centro", "city": "Quito"},
        {"branch_id": 2, "branch_name": "Sucursal Norte",  "city": "Quito"},
        {"branch_id": 3, "branch_name": "Sucursal Valle",  "city": "Cumbayá"},
    ])

    categories = sorted(df_raw["category"].dropna().unique().tolist())
    suppliers = []
    for i, cat in enumerate(categories, start=1):
        suppliers.append({
            "supplier_id": i,
            "supplier_name": f"Proveedor {cat}",
            "lead_time_days": int(rng.integers(1, 5)),
            "contact_email": f"compras_{str(cat).lower()}@proveedor.ec"
        })
    suppliers = pd.DataFrame(suppliers)

    prod_keys = df_raw[["food_item", "category", "price"]].drop_duplicates().copy()
    prod_keys = prod_keys.sort_values(["category", "food_item"]).reset_index(drop=True)
    prod_keys["product_id"] = np.arange(1001, 1001 + len(prod_keys))

    margins = rng.uniform(0.35, 0.60, size=len(prod_keys))
    prod_keys["unit_cost"] = (prod_keys["price"] * (1 - margins)).round(2)
    prod_keys = prod_keys.rename(columns={"price": "sale_price"})

    cat_to_supplier_id = {cat: int(suppliers.loc[suppliers["supplier_name"] == f"Proveedor {cat}", "supplier_id"].iloc[0])
                          for cat in categories}
    prod_keys["supplier_id"] = prod_keys["category"].map(cat_to_supplier_id)

    products = prod_keys[["product_id", "food_item", "category", "sale_price", "unit_cost", "supplier_id"]].copy()

    item_demand = df_raw.groupby(["food_item", "category"])["quantity"].sum().reset_index()
    item_demand = item_demand.merge(products, on=["food_item", "category"], how="left")

    inv_rows = []
    qmin, qmax = item_demand["quantity"].min(), item_demand["quantity"].max()
    for _, row in item_demand.iterrows():
        base = 20 + int(80 * ((row["quantity"] - qmin) / (qmax - qmin + 1e-9)))
        stock_min = int(max(10, base * 0.25))
        reorder_qty = int(max(20, base * 0.60))
        for b in branches["branch_id"]:
            factor = float(rng.uniform(0.8, 1.2))
            inv_rows.append({
                "branch_id": int(b),
                "product_id": int(row["product_id"]),
                "stock_on_hand": int(base * factor),
                "stock_min": int(stock_min),
                "reorder_qty": int(reorder_qty),
            })
    inventory = pd.DataFrame(inv_rows)

    return branches, suppliers, products, inventory

def init_tables(store: CSVStore, df_raw: pd.DataFrame, overwrite_master: bool = True) -> None:
    branches, suppliers, products, inventory = generate_master_data(df_raw)

    if overwrite_master:
        store.write("branches", branches)
        store.write("suppliers", suppliers)
        store.write("products", products)
        store.write("inventory", inventory)

    store.ensure_table("customers", ["customer_id","customer_name","created_at"])
    store.ensure_table("orders", ["order_id","customer_id","branch_id","order_ts","status","payment_method","total_amount","is_synthetic"])
    store.ensure_table("order_items", ["order_item_id","order_id","product_id","quantity","unit_price","line_total"])
    store.ensure_table("ledger_entries", ["entry_id","entry_ts","order_id","entry_type","amount","note"])
    store.ensure_table("stock_movements", ["movement_id","movement_ts","branch_id","product_id","qty_change","reason","ref_order_id","ref_po_id"])
    store.ensure_table("purchase_orders", ["po_id","po_ts","supplier_id","branch_id","status","expected_date"])
    store.ensure_table("purchase_order_items", ["po_item_id","po_id","product_id","qty_ordered","unit_cost_est"])

def import_real_transactions(store: CSVStore, df_raw: pd.DataFrame) -> int:
    products = store.read("products")
    branches = [1,2,3]

    customers = store.read("customers")
    cust_map = {r["customer_name"]: int(r["customer_id"]) for _, r in customers.iterrows()} if not customers.empty else {}

    order_id_start = store.next_id("orders", "order_id", start=1)
    oi_id_start = store.next_id("order_items", "order_item_id", start=1)

    new_orders, new_items = [], []
    imported = 0

    for i, row in df_raw.reset_index(drop=True).iterrows():
        cname = str(row.get("customer_name", "")).strip() or "Cliente_Anon"
        if cname not in cust_map:
            cid = store.next_id("customers", "customer_id", start=1)
            cust_map[cname] = cid
            store.append("customers", pd.DataFrame([{
                "customer_id": cid,
                "customer_name": cname,
                "created_at": datetime.utcnow().isoformat()
            }]))

        cid = int(cust_map[cname])
        oid = order_id_start + i
        ts = pd.to_datetime(row.get("order_ts"), errors="coerce")
        ts_iso = ts.isoformat() if pd.notna(ts) else datetime.utcnow().isoformat()
        branch_id = branches[i % len(branches)]
        payment = str(row.get("payment_method", "Cash"))
        total = float(row.get("line_total", 0.0))

        p = products[(products["food_item"] == row.get("food_item")) & (products["category"] == row.get("category"))]
        if p.empty:
            continue
        pid = int(p["product_id"].iloc[0])

        new_orders.append({
            "order_id": oid,
            "customer_id": cid,
            "branch_id": int(branch_id),
            "order_ts": ts_iso,
            "status": "PAID",
            "payment_method": payment,
            "total_amount": total,
            "is_synthetic": 0
        })

        new_items.append({
            "order_item_id": oi_id_start + i,
            "order_id": oid,
            "product_id": pid,
            "quantity": int(row.get("quantity", 1)),
            "unit_price": float(row.get("price", 0.0)),
            "line_total": total
        })
        imported += 1

    if new_orders:
        store.append("orders", pd.DataFrame(new_orders))
    if new_items:
        store.append("order_items", pd.DataFrame(new_items))

    return imported
