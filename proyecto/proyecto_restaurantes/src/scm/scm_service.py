from __future__ import annotations
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from src.persistence.csv_store import CSVStore

class SCMServiceCSV:
    def __init__(self, store: CSVStore):
        self.store = store

    def apply_sale(self, order_id: int) -> None:
        orders = self.store.read("orders")
        items  = self.store.read("order_items")
        inv    = self.store.read("inventory")
        prod   = self.store.read("products")
        supp   = self.store.read("suppliers")

        order_row = orders.loc[pd.to_numeric(orders["order_id"], errors="coerce") == int(order_id)]
        if order_row.empty:
            raise ValueError("Order not found")
        branch_id = int(order_row["branch_id"].iloc[0])

        order_items = items.loc[pd.to_numeric(items["order_id"], errors="coerce") == int(order_id)]
        if order_items.empty:
            return

        now = datetime.utcnow().isoformat()

        inv["branch_id"] = pd.to_numeric(inv["branch_id"], errors="coerce")
        inv["product_id"] = pd.to_numeric(inv["product_id"], errors="coerce")
        inv["stock_on_hand"] = pd.to_numeric(inv["stock_on_hand"], errors="coerce").fillna(0).astype(int)
        inv["stock_min"] = pd.to_numeric(inv["stock_min"], errors="coerce").fillna(0).astype(int)
        inv["reorder_qty"] = pd.to_numeric(inv["reorder_qty"], errors="coerce").fillna(0).astype(int)

        for _, it in order_items.iterrows():
            product_id = int(it["product_id"])
            qty = int(it["quantity"])

            mask = (inv["branch_id"] == branch_id) & (inv["product_id"] == product_id)
            if not mask.any():
                continue

            inv.loc[mask, "stock_on_hand"] = inv.loc[mask, "stock_on_hand"] - qty

            movement_id = self.store.next_id("stock_movements", "movement_id", start=1)
            self.store.append("stock_movements", pd.DataFrame([{
                "movement_id": movement_id,
                "movement_ts": now,
                "branch_id": branch_id,
                "product_id": product_id,
                "qty_change": -qty,
                "reason": "SALE",
                "ref_order_id": int(order_id),
                "ref_po_id": np.nan
            }]))

            stock_on_hand = int(inv.loc[mask, "stock_on_hand"].iloc[0])
            stock_min = int(inv.loc[mask, "stock_min"].iloc[0])
            reorder_qty = int(inv.loc[mask, "reorder_qty"].iloc[0])

            if stock_on_hand < stock_min:
                prod_row = prod.loc[pd.to_numeric(prod["product_id"], errors="coerce") == product_id].iloc[0]
                supplier_id = int(prod_row["supplier_id"])
                unit_cost = float(prod_row["unit_cost"])

                lead_time = int(supp.loc[pd.to_numeric(supp["supplier_id"], errors="coerce") == supplier_id, "lead_time_days"].iloc[0])
                expected = (datetime.utcnow() + timedelta(days=lead_time)).date().isoformat()

                po_id = self.store.next_id("purchase_orders", "po_id", start=1)
                self.store.append("purchase_orders", pd.DataFrame([{
                    "po_id": po_id,
                    "po_ts": now,
                    "supplier_id": supplier_id,
                    "branch_id": branch_id,
                    "status": "CREATED",
                    "expected_date": expected
                }]))

                po_item_id = self.store.next_id("purchase_order_items", "po_item_id", start=1)
                self.store.append("purchase_order_items", pd.DataFrame([{
                    "po_item_id": po_item_id,
                    "po_id": po_id,
                    "product_id": product_id,
                    "qty_ordered": reorder_qty,
                    "unit_cost_est": unit_cost
                }]))

        self.store.write("inventory", inv)
