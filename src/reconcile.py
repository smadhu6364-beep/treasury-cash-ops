"""Run the SQL reconciliation and summarise breaks."""
from pathlib import Path
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


# Full ORDER BY with tie-breakers so the output CSV is byte-identical on every run
# (value_date + account_id alone left ties in arbitrary order).
RECON_ORDER = """
SELECT * FROM recon
ORDER BY value_date, account_id, reference, status,
         ledger_id NULLS LAST, bank_id NULLS LAST, amount
"""


def run(ledger: pd.DataFrame, bank: pd.DataFrame) -> pd.DataFrame:
    con = duckdb.connect()
    con.register("ledger_df", ledger)
    con.register("bank_df", bank)
    con.execute("CREATE TABLE ledger AS SELECT * FROM ledger_df")
    con.execute("CREATE TABLE bank AS SELECT * FROM bank_df")
    con.execute((ROOT / "sql" / "reconcile.sql").read_text())
    return con.execute(RECON_ORDER).df()


def load():
    led = pd.read_csv(ROOT / "data" / "ledger.csv", parse_dates=["value_date"])
    bank = pd.read_csv(ROOT / "data" / "bank_statement.csv", parse_dates=["value_date"])
    return led, bank


if __name__ == "__main__":
    r = run(*load())
    print(r["status"].value_counts())
