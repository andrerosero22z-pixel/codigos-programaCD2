from __future__ import annotations
import argparse
import os

from config import get_paths
from src.persistence.csv_store import CSVStore
from src.master_data.synth_master import load_raw, init_tables, import_real_transactions
from src.erp.erp_service import ERPServiceCSV
from src.scm.scm_service import SCMServiceCSV
from src.tps.tps_service import TPSServiceCSV
from src.analytics.kpis import run_kpis
from src.analytics.rfm import generate_synthetic_history, compute_rfm, export_rfm_outputs

def main():
    paths = get_paths()
    os.makedirs(paths.RAW_DIR, exist_ok=True)
    os.makedirs(paths.TABLE_DIR, exist_ok=True)
    os.makedirs(paths.FIG_DIR, exist_ok=True)

    parser = argparse.ArgumentParser(description="Proyecto Restaurantes (persistencia CSV)")
    parser.add_argument("--init", action="store_true")
    parser.add_argument("--import-real", action="store_true")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--kpis", action="store_true")
    parser.add_argument("--rfm", action="store_true")
    args = parser.parse_args()

    store = CSVStore(paths.TABLE_DIR)
    df_raw = load_raw(paths.RAW_DIR)

    if args.init:
        init_tables(store, df_raw, overwrite_master=True)
        print("[OK] Tablas inicializadas en", paths.TABLE_DIR)

    if args.import_real:
        n = import_real_transactions(store, df_raw)
        print(f"[OK] Órdenes reales importadas: {n}")

    erp = ERPServiceCSV(store)
    scm = SCMServiceCSV(store)
    tps = TPSServiceCSV(store, erp, scm)

    if args.demo:
        products = store.read("products")
        sample = products.sample(3, random_state=42)["product_id"].tolist()
        oid = tps.create_order("Cliente Demo", branch_id=1, payment_method="Cash")
        tps.add_item(oid, int(sample[0]), 2)
        tps.add_item(oid, int(sample[1]), 1)
        tps.add_item(oid, int(sample[2]), 3)
        out = tps.checkout(oid)
        print("[DEMO] Checkout completado:", out)

        print("\n[DEMO] Últimos asientos ERP (ledger_entries):")
        print(store.read("ledger_entries").tail(5))

        print("\n[DEMO] Últimas órdenes de compra SCM (purchase_orders):")
        print(store.read("purchase_orders").tail(5))

    if args.kpis:
        outputs = run_kpis(store, paths.FIG_DIR)
        print("[OK] KPIs generados:")
        for k, v in outputs.items():
            print(" -", k, ":", v)

    if args.rfm:
        o, it = generate_synthetic_history(store, df_raw, n_customers=120, n_orders=1200)
        if o > 0:
            print(f"[OK] Histórico sintético insertado: {o} orders, {it} items")
        else:
            print("[OK] Histórico sintético ya existía. No se regeneró.")

        rfm = compute_rfm(store)
        print("\n[RFM] Resumen de segmentos:")
        print(rfm["Segment"].value_counts())

        out = export_rfm_outputs(rfm, paths.FIG_DIR)
        print("[OK] Salidas RFM:")
        for k, v in out.items():
            print(" -", k, ":", v)

if __name__ == "__main__":
    main()
