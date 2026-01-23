from __future__ import annotations
import os
import pandas as pd

class CSVStore:
    """Persistencia en CSV (tablas planas) con utilidades tipo 'mini DB'."""

    def __init__(self, table_dir: str):
        self.table_dir = table_dir
        os.makedirs(self.table_dir, exist_ok=True)

    def path(self, name: str) -> str:
        return os.path.join(self.table_dir, f"{name}.csv")

    def read(self, name: str) -> pd.DataFrame:
        p = self.path(name)
        if os.path.exists(p):
            return pd.read_csv(p)
        return pd.DataFrame()

    def write(self, name: str, df: pd.DataFrame) -> None:
        df.to_csv(self.path(name), index=False)

    def append(self, name: str, df_new: pd.DataFrame) -> None:
        df_old = self.read(name)
        if df_old.empty:
            self.write(name, df_new)
        else:
            self.write(name, pd.concat([df_old, df_new], ignore_index=True))

    def ensure_table(self, name: str, columns: list[str]) -> None:
        p = self.path(name)
        if not os.path.exists(p):
            self.write(name, pd.DataFrame(columns=columns))

    def next_id(self, name: str, id_col: str, start: int = 1) -> int:
        df = self.read(name)
        if df.empty or id_col not in df.columns:
            return start
        mx = pd.to_numeric(df[id_col], errors="coerce").max()
        if pd.isna(mx):
            return start
        return int(mx) + 1
