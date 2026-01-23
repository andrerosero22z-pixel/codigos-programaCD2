from __future__ import annotations
import pandas as pd
from datetime import datetime
from src.persistence.csv_store import CSVStore

class ERPServiceCSV:
    def __init__(self, store: CSVStore):
        self.store = store

    def record_sale(self, order_id: int) -> None:
        orders = self.store.read("orders")
        items  = self.store.read("order_items")
        prod   = self.store.read("products")

        row = orders.loc[pd.to_numeric(orders["order_id"], errors="coerce") == int(order_id)]
        if row.empty:
            raise ValueError("Order not found")

        total = float(pd.to_numeric(row["total_amount"], errors="coerce").fillna(0.0).iloc[0])
        now = datetime.utcnow().isoformat()

        entry_id = self.store.next_id("ledger_entries", "entry_id", start=1)
        self.store.append("ledger_entries", pd.DataFrame([{
            "entry_id": entry_id,
            "entry_ts": now,
            "order_id": int(order_id),
            "entry_type": "REVENUE",
            "amount": total,
            "note": "Ingreso por venta confirmada"
        }]))

        oi = items.loc[pd.to_numeric(items["order_id"], errors="coerce") == int(order_id)].merge(prod, on="product_id", how="left")
        if oi.empty:
            cogs = 0.0
        else:
            q = pd.to_numeric(oi["quantity"], errors="coerce").fillna(0).astype(int)
            uc = pd.to_numeric(oi["unit_cost"], errors="coerce").fillna(0.0)
            cogs = float((q * uc).sum())

        entry_id2 = self.store.next_id("ledger_entries", "entry_id", start=1)
        self.store.append("ledger_entries", pd.DataFrame([{
            "entry_id": entry_id2,
            "entry_ts": now,
            "order_id": int(order_id),
            "entry_type": "COGS",
            "amount": cogs,
            "note": "Costo de venta estimado (unit_cost simulado)"
        }]))
