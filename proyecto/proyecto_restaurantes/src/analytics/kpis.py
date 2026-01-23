from __future__ import annotations
import os
import pandas as pd
import matplotlib.pyplot as plt
from src.persistence.csv_store import CSVStore

def run_kpis(store: CSVStore, fig_dir: str) -> dict:
    os.makedirs(fig_dir, exist_ok=True)

    orders = store.read("orders")
    items  = store.read("order_items")
    prod   = store.read("products")
    inv    = store.read("inventory")
    pos    = store.read("purchase_orders")
    ledger = store.read("ledger_entries")

    orders["order_ts"] = pd.to_datetime(orders.get("order_ts"), errors="coerce")
    orders["order_hour"] = orders["order_ts"].dt.hour
    orders["total_amount"] = pd.to_numeric(orders.get("total_amount"), errors="coerce").fillna(0.0)

    orders_by_hour = orders.groupby("order_hour")["order_id"].count().reindex(range(24), fill_value=0)
    plt.figure()
    orders_by_hour.plot(kind="bar")
    plt.title("Pedidos por hora")
    plt.xlabel("Hora")
    plt.ylabel("# Pedidos")
    f1 = os.path.join(fig_dir, "kpi_pedidos_por_hora.png")
    plt.tight_layout(); plt.savefig(f1, dpi=160); plt.close()

    rev_by_hour = orders.groupby("order_hour")["total_amount"].sum().reindex(range(24), fill_value=0.0)
    plt.figure()
    rev_by_hour.plot(kind="bar")
    plt.title("Ingresos por hora")
    plt.xlabel("Hora")
    plt.ylabel("Ingresos")
    f2 = os.path.join(fig_dir, "kpi_ingresos_por_hora.png")
    plt.tight_layout(); plt.savefig(f2, dpi=160); plt.close()

    items["quantity"] = pd.to_numeric(items.get("quantity"), errors="coerce").fillna(0).astype(int)
    items["line_total"] = pd.to_numeric(items.get("line_total"), errors="coerce").fillna(0.0)
    menu = items.merge(prod, on="product_id", how="left")

    top_qty = menu.groupby("food_item")["quantity"].sum().sort_values(ascending=False).head(10)
    plt.figure()
    top_qty.sort_values().plot(kind="barh")
    plt.title("Top 10 productos por cantidad")
    plt.xlabel("Cantidad")
    f3 = os.path.join(fig_dir, "kpi_top_cantidad.png")
    plt.tight_layout(); plt.savefig(f3, dpi=160); plt.close()

    top_rev = menu.groupby("food_item")["line_total"].sum().sort_values(ascending=False).head(10)
    plt.figure()
    top_rev.sort_values().plot(kind="barh")
    plt.title("Top 10 productos por ingresos")
    plt.xlabel("Ingresos")
    f4 = os.path.join(fig_dir, "kpi_top_ingresos.png")
    plt.tight_layout(); plt.savefig(f4, dpi=160); plt.close()

    inv["stock_on_hand"] = pd.to_numeric(inv.get("stock_on_hand"), errors="coerce").fillna(0).astype(int)
    inv["stock_min"] = pd.to_numeric(inv.get("stock_min"), errors="coerce").fillna(0).astype(int)
    low_stock = inv[inv["stock_on_hand"] < inv["stock_min"]]
    low_stock_path = os.path.join(fig_dir, "table_low_stock.csv")
    low_stock.to_csv(low_stock_path, index=False)

    if not pos.empty and "status" in pos.columns:
        counts = pos.groupby("status")["po_id"].count()
        plt.figure()
        counts.plot(kind="bar")
        plt.title("Órdenes de compra por estado")
        plt.xlabel("Estado")
        plt.ylabel("# Órdenes")
        f5 = os.path.join(fig_dir, "kpi_po_por_estado.png")
        plt.tight_layout(); plt.savefig(f5, dpi=160); plt.close()
    else:
        f5 = None

    if not ledger.empty:
        ledger["entry_ts"] = pd.to_datetime(ledger.get("entry_ts"), errors="coerce")
        ledger["amount"] = pd.to_numeric(ledger.get("amount"), errors="coerce").fillna(0.0)
        daily = ledger[ledger.get("entry_type") == "REVENUE"].groupby(ledger["entry_ts"].dt.date.astype(str))["amount"].sum()
        plt.figure()
        daily.plot(kind="line")
        plt.title("Ingresos diarios (ERP ledger)")
        plt.xlabel("Fecha")
        plt.ylabel("Ingresos")
        f6 = os.path.join(fig_dir, "kpi_erp_ingresos_diarios.png")
        plt.tight_layout(); plt.savefig(f6, dpi=160); plt.close()
    else:
        f6 = None

    return {
        "kpi_pedidos_por_hora": f1,
        "kpi_ingresos_por_hora": f2,
        "kpi_top_cantidad": f3,
        "kpi_top_ingresos": f4,
        "kpi_po_por_estado": f5,
        "kpi_erp_ingresos_diarios": f6,
        "table_low_stock": low_stock_path,
    }
