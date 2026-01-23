from __future__ import annotations
import pandas as pd
from datetime import datetime
from src.persistence.csv_store import CSVStore
from src.erp.erp_service import ERPServiceCSV
from src.scm.scm_service import SCMServiceCSV

class TPSServiceCSV:
    def __init__(self, store: CSVStore, erp: ERPServiceCSV, scm: SCMServiceCSV):
        self.store = store
        self.erp = erp
        self.scm = scm

    def ensure_customer(self, customer_name: str) -> int:
        cust = self.store.read("customers")
        if not cust.empty:
            row = cust.loc[cust["customer_name"] == customer_name]
            if not row.empty:
                return int(row["customer_id"].iloc[0])

        cid = self.store.next_id("customers", "customer_id", start=1)
        self.store.append("customers", pd.DataFrame([{
            "customer_id": cid,
            "customer_name": customer_name,
            "created_at": datetime.utcnow().isoformat()
        }]))
        return cid

    def create_order(self, customer_name: str, branch_id: int, payment_method: str, order_ts: str | None = None) -> int:
        cid = self.ensure_customer(customer_name)
        oid = self.store.next_id("orders", "order_id", start=1)
        ts = order_ts or datetime.utcnow().isoformat()

        self.store.append("orders", pd.DataFrame([{
            "order_id": oid,
            "customer_id": cid,
            "branch_id": int(branch_id),
            "order_ts": ts,
            "status": "OPEN",
            "payment_method": payment_method,
            "total_amount": 0.0,
            "is_synthetic": 0
        }]))
        return oid

    def add_item(self, order_id: int, product_id: int, quantity: int) -> None:
        prod = self.store.read("products")
        orders = self.store.read("orders")

        price_row = prod.loc[pd.to_numeric(prod["product_id"], errors="coerce") == int(product_id)]
        if price_row.empty:
            raise ValueError("Product not found")
        unit_price = float(price_row["sale_price"].iloc[0])

        order_item_id = self.store.next_id("order_items", "order_item_id", start=1)
        line_total = unit_price * int(quantity)

        self.store.append("order_items", pd.DataFrame([{
            "order_item_id": order_item_id,
            "order_id": int(order_id),
            "product_id": int(product_id),
            "quantity": int(quantity),
            "unit_price": unit_price,
            "line_total": float(line_total)
        }]))

        items = self.store.read("order_items")
        total = float(items.loc[pd.to_numeric(items["order_id"], errors="coerce") == int(order_id), "line_total"].sum())

        orders["order_id"] = pd.to_numeric(orders["order_id"], errors="coerce")
        mask = orders["order_id"] == int(order_id)
        orders.loc[mask, "total_amount"] = total
        self.store.write("orders", orders)

    def checkout(self, order_id: int) -> dict:
        orders = self.store.read("orders")
        orders["order_id"] = pd.to_numeric(orders["order_id"], errors="coerce")
        mask = orders["order_id"] == int(order_id)
        if not mask.any():
            raise ValueError("Order not found")

        orders.loc[mask, "status"] = "PAID"
        self.store.write("orders", orders)

        # Integración automática TPS -> ERP + SCM
        self.erp.record_sale(int(order_id))
        self.scm.apply_sale(int(order_id))

        orders = self.store.read("orders")
        row = orders.loc[pd.to_numeric(orders["order_id"], errors="coerce") == int(order_id)].iloc[0]
        return row.to_dict()
