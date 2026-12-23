"""Synthetic treasury data for three fund vehicles (seeded, reproducible).

Clearly synthetic: no real fund, bank or client data. Flows are modelled on
how private-markets vehicles move cash: capital calls in, distributions out,
management fees, opex payments, FX conversions and bank charges.

Outputs (data/):
  accounts.csv        - 3 bank accounts (EUR, USD, GBP) with opening balances
  ledger.csv          - what the books say happened (with a 'scheduled' flag:
                        capital calls, distributions and fees are noticed in advance)
  bank_statement.csv  - what the bank says happened, with injected breaks
  injected_breaks.csv - answer key, used only by tests to score the matcher
"""
from pathlib import Path
import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
START, END = pd.Timestamp("2026-07-01"), pd.Timestamp("2026-11-30")

ACCOUNTS = pd.DataFrame([
    {"account_id": "ACC-EUR-01", "entity": "Fund A (EUR)", "ccy": "EUR", "opening": 12_000_000.0, "min_buffer": 2_000_000.0},
    {"account_id": "ACC-USD-01", "entity": "SPV B (USD)", "ccy": "USD", "opening": 6_500_000.0, "min_buffer": 1_000_000.0},
    {"account_id": "ACC-GBP-01", "entity": "ManCo C (GBP)", "ccy": "GBP", "opening": 1_800_000.0, "min_buffer": 400_000.0},
])


def _bdays():
    return pd.bdate_range(START, END)


def build_ledger(rng) -> pd.DataFrame:
    rows, n = [], 0
    def add(d, acc, amt, typ, cpty, sched):
        nonlocal n
        n += 1
        rows.append({"ledger_id": f"L{n:05d}", "value_date": d, "account_id": acc,
                     "amount": round(float(amt), 2), "type": typ,
                     "counterparty": cpty, "reference": f"TRX{n:05d}", "scheduled": sched})
    bdays = _bdays()
    # Capital calls (in) and distributions (out): lumpy, noticed ~10 days ahead
    for d in pd.date_range(START, END, freq="MS"):
        cc = bdays[bdays >= d + pd.Timedelta(days=14)][0]
        add(cc, "ACC-EUR-01", rng.uniform(3e6, 6e6), "CAPITAL_CALL", "LP pool", True)
        add(cc, "ACC-USD-01", rng.uniform(1.5e6, 3e6), "CAPITAL_CALL", "LP pool", True)
        dist = bdays[bdays >= d + pd.Timedelta(days=20)][0]
        add(dist, "ACC-EUR-01", -rng.uniform(2e6, 4.5e6), "DISTRIBUTION", "LP pool", True)
        add(dist, "ACC-USD-01", -rng.uniform(1e6, 2.5e6), "DISTRIBUTION", "LP pool", True)
    # Quarterly management fee: funds pay ManCo (GBP side receives)
    for q in [pd.Timestamp("2026-07-01"), pd.Timestamp("2026-10-01")]:
        fd = bdays[bdays >= q][0]
        add(fd, "ACC-EUR-01", -450_000, "MGMT_FEE", "ManCo C", True)
        add(fd, "ACC-GBP-01", 385_000, "MGMT_FEE", "Fund A", True)
    # Day-to-day opex payments (unscheduled noise)
    vendors = ["Fund admin", "Custodian", "Legal counsel", "Audit firm", "Data vendor", "Payroll"]
    for d in bdays:
        for acc, scale in [("ACC-EUR-01", 40_000), ("ACC-USD-01", 25_000), ("ACC-GBP-01", 12_000)]:
            for _ in range(rng.poisson(1.2)):
                add(d, acc, -rng.gamma(2.0, scale / 2), "PAYMENT", rng.choice(vendors), False)
    return pd.DataFrame(rows)


def build_bank(ledger: pd.DataFrame, rng):
    """Bank = ledger + realistic breaks. Returns (bank_df, answer_key)."""
    bank = ledger.copy()
    bank["bank_id"] = [f"B{i:05d}" for i in range(1, len(bank) + 1)]
    pay = bank.index[bank["type"] == "PAYMENT"].tolist()
    picks = rng.choice(pay, size=26, replace=False)
    timing, amount, missing = picks[:12], picks[12:18], picks[18:26]
    key = []
    for i in timing:   # bank books value date 1-2 business days later
        bank.loc[i, "value_date"] = bank.loc[i, "value_date"] + pd.offsets.BDay(int(rng.integers(1, 3)))
        key.append((bank.loc[i, "ledger_id"], "TIMING"))
    for i in amount:   # amount differs (e.g. wrong invoice amount keyed)
        bank.loc[i, "amount"] = round(bank.loc[i, "amount"] * rng.choice([0.9, 1.1]), 2)
        key.append((bank.loc[i, "ledger_id"], "AMOUNT_MISMATCH"))
    for i in missing:  # in ledger, never hit the bank (payment not released)
        key.append((bank.loc[i, "ledger_id"], "MISSING_IN_BANK"))
    bank = bank.drop(index=missing)
    # Duplicate payment released twice by the bank
    dup = bank[bank["type"] == "PAYMENT"].sample(2, random_state=7).copy()
    dup["bank_id"] = ["BDUP1", "BDUP2"]
    for lid in dup["ledger_id"]:
        key.append((lid, "DUPLICATE_IN_BANK"))
    # Bank-only items: monthly charges and an unidentified receipt
    extra = []
    for k, d in enumerate(pd.date_range(START, END, freq="ME")):
        for acc in ACCOUNTS["account_id"]:
            extra.append({"bank_id": f"BCHG{k}{acc[-6:-3]}", "value_date": pd.offsets.BMonthEnd().rollback(d),
                          "account_id": acc, "amount": -round(float(rng.uniform(80, 400)), 2),
                          "type": "BANK_CHARGE", "counterparty": "Bank", "reference": "CHG"})
    extra.append({"bank_id": "BUNK1", "value_date": pd.Timestamp("2026-10-15"), "account_id": "ACC-USD-01",
                  "amount": 125_000.0, "type": "RECEIPT", "counterparty": "Unknown", "reference": "NO REF"})
    bank = pd.concat([bank, dup, pd.DataFrame(extra)], ignore_index=True)
    bank = bank[["bank_id", "value_date", "account_id", "amount", "reference", "counterparty"]]
    return bank.sort_values(["value_date", "bank_id"]).reset_index(drop=True), \
        pd.DataFrame(key, columns=["ledger_id", "break_type"])


def build_notices(rng, start="2026-12-01", end="2027-02-28") -> pd.DataFrame:
    """Forward schedule of noticed flows (capital calls, distributions, fees).
    In real life these come from LP notices and fee calendars."""
    rows = []
    bdays = pd.bdate_range(start, end)
    for d in pd.date_range(start, end, freq="MS"):
        cc = bdays[bdays >= d + pd.Timedelta(days=14)][0]
        rows += [(cc, "ACC-EUR-01", rng.uniform(3e6, 6e6), "CAPITAL_CALL"),
                 (cc, "ACC-USD-01", rng.uniform(1.5e6, 3e6), "CAPITAL_CALL")]
        dist = bdays[bdays >= d + pd.Timedelta(days=20)][0]
        rows += [(dist, "ACC-EUR-01", -rng.uniform(2e6, 4.5e6), "DISTRIBUTION"),
                 (dist, "ACC-USD-01", -rng.uniform(1e6, 2.5e6), "DISTRIBUTION")]
    fd = bdays[bdays >= pd.Timestamp("2027-01-01")][0]
    rows += [(fd, "ACC-EUR-01", -450_000, "MGMT_FEE"), (fd, "ACC-GBP-01", 385_000, "MGMT_FEE")]
    df = pd.DataFrame(rows, columns=["value_date", "account_id", "amount", "type"])
    df["amount"] = df["amount"].round(2)
    return df


def main(seed: int = 42):
    rng = np.random.default_rng(seed)
    DATA.mkdir(exist_ok=True)
    ledger = build_ledger(rng)
    bank, key = build_bank(ledger, rng)
    ACCOUNTS.to_csv(DATA / "accounts.csv", index=False)
    ledger.to_csv(DATA / "ledger.csv", index=False)
    bank.to_csv(DATA / "bank_statement.csv", index=False)
    key.to_csv(DATA / "injected_breaks.csv", index=False)
    build_notices(np.random.default_rng(seed + 1)).to_csv(DATA / "notices.csv", index=False)
    print(f"ledger {len(ledger)} rows, bank {len(bank)} rows, {len(key)} injected breaks")


if __name__ == "__main__":
    main()
