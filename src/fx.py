"""ECB reference rates: fetch once, cache to CSV, convert any currency to EUR.

ECB quotes 'units of foreign currency per 1 EUR' (e.g. USD 1.08), so
EUR amount = foreign amount / rate. Weekends and TARGET holidays have no
fixing, so we carry the last published rate forward (standard practice).
"""
from pathlib import Path
import io
import urllib.request
import pandas as pd

CACHE = Path(__file__).resolve().parent.parent / "data" / "ecb_rates.csv"
URL = ("https://data-api.ecb.europa.eu/service/data/EXR/D.{ccys}.EUR.SP00.A"
       "?startPeriod={start}&endPeriod={end}&format=csvdata")


def fetch_ecb(ccys=("USD", "GBP"), start="2026-07-01", end="2026-12-22") -> pd.DataFrame:
    url = URL.format(ccys="+".join(ccys), start=start, end=end)
    with urllib.request.urlopen(url, timeout=30) as r:
        raw = pd.read_csv(io.StringIO(r.read().decode()))
    df = raw[["TIME_PERIOD", "CURRENCY", "OBS_VALUE"]].rename(
        columns={"TIME_PERIOD": "date", "CURRENCY": "ccy", "OBS_VALUE": "rate"})
    df["date"] = pd.to_datetime(df["date"])
    CACHE.parent.mkdir(exist_ok=True)
    df.to_csv(CACHE, index=False)
    return df


def load_rates() -> pd.DataFrame:
    """Cached rates if present (reproducible), else fetch live."""
    if CACHE.exists():
        df = pd.read_csv(CACHE, parse_dates=["date"])
    else:
        df = fetch_ecb()
    return df


def daily_rate_table(rates: pd.DataFrame, start, end) -> pd.DataFrame:
    """One row per calendar day per currency, last fixing carried forward. EUR = 1."""
    days = pd.date_range(start, end, freq="D")
    out = []
    for ccy, g in rates.groupby("ccy"):
        s = g.set_index("date")["rate"].sort_index()
        s = s.reindex(s.index.union(days)).ffill().reindex(days)
        out.append(pd.DataFrame({"date": days, "ccy": ccy, "rate": s.values}))
    out.append(pd.DataFrame({"date": days, "ccy": "EUR", "rate": 1.0}))
    return pd.concat(out, ignore_index=True)


def to_eur(amount: float, rate: float) -> float:
    if rate <= 0:
        raise ValueError("rate must be positive")
    return amount / rate
