# Proyecto Restaurantes (TPS + ERP + SCM + BI/RFM) — Estructura tipo "tree" (sin SQLite)

Este proyecto implementa:
- **TPS**: create_order / add_item / checkout
- **ERP**: ledger de ingresos y COGS (unit_cost sintético)
- **SCM**: inventario + movimientos + órdenes de compra (reorder)
- **BI**: KPIs y gráficos (Matplotlib)
- **RFM**: segmentación robusta (con histórico sintético marcado)

## 1) Requisitos
- Python 3.10+
- pip install -r requirements.txt

## 2) Dataset
Coloca `restaurant_orders.csv` en:
- `data/raw/restaurant_orders.csv`

## 3) Ejecutar demo (crea tablas CSV + pedido demo + gráficos + RFM)
```bash
python main.py --init --import-real --demo --kpis --rfm
```

Genera:
- Tablas CSV en `data/tables_csv/`
- Figuras y tablas de salida en `reports/figures/`

## 4) Integración (lo que pide la rúbrica)
En `src/tps/tps_service.py`, `checkout()` dispara:
- `ERPServiceCSV.record_sale(order_id)`
- `SCMServiceCSV.apply_sale(order_id)`
sin intervención humana.

## 5) Datos sintéticos (transparencia)
- Master data (branches/suppliers/products/inventory) se genera con semilla fija.
- RFM crea órdenes adicionales con recurrencia controlada y `is_synthetic=1`.
