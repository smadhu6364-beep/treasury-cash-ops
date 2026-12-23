import numpy as np
import pandas as pd
import pytest
import generate_data as gd
from fx import daily_rate_table, to_eur
from reconcile import run as reconcile
from cash_position import daily_position
from forecast import forecast_account, backtest


@pytest.fixture(scope="module")
def data():
    rng = np.random.default_rng(42)
    ledger = gd.build_ledger(rng)
    bank, key = gd.build_bank(ledger, rng)
    return ledger, bank, key


@pytest.fixture(scope="module")
def recon(data):
    ledger, bank, _ = data
    return reconcile(ledger, bank)


# ---------- FX ----------
def test_to_eur_divides_by_ecb_quote():
    assert to_eur(108.0, 1.08) == pytest.approx(100.0)


def test_to_eur_rejects_bad_rate():
    with pytest.raises(ValueError):
        to_eur(100, 0)


def test_weekend_carries_friday_rate():
    rates = pd.DataFrame({"date": pd.to_datetime(["2026-12-04"]), "ccy": ["USD"], "rate": [1.05]})
    t = daily_rate_table(rates, "2026-12-04", "2026-12-06")
    usd = t[t.ccy == "USD"]["rate"].tolist()
    assert usd == [1.05, 1.05, 1.05]
    assert (t[t.ccy == "EUR"]["rate"] == 1.0).all()


# ---------- Reconciliation: scored against the answer key ----------
@pytest.mark.parametrize("status", ["TIMING", "AMOUNT_MISMATCH", "MISSING_IN_BANK"])
def test_every_injected_break_is_found(recon, data, status):
    key = data[2]
    expected = set(key.loc[key.break_type == status, "ledger_id"])
    found = set(recon.loc[recon.status == status, "ledger_id"])
    assert expected == found, f"{status}: missed {expected - found}, false {found - expected}"


def test_duplicates_found(recon, data):
    key = data[2]
    expected = set(key.loc[key.break_type == "DUPLICATE_IN_BANK", "ledger_id"])
    found = set(recon.loc[recon.status == "DUPLICATE_IN_BANK", "ledger_id"])
    assert expected == found


def test_no_bank_line_claimed_twice(recon):
    b = recon["bank_id"].dropna()
    assert b.is_unique


def test_every_ledger_item_has_exactly_one_status(recon, data):
    ledger = data[0]
    side = recon[recon.status.isin(["MATCHED", "TIMING", "AMOUNT_MISMATCH", "MISSING_IN_BANK"])]
    assert sorted(side.ledger_id) == sorted(ledger.ledger_id)


def test_bank_charges_are_bank_only(recon):
    chg = recon[recon["reference"] == "CHG"]
    assert len(chg) == 15 and (chg.status == "BANK_ONLY").all()


# ---------- Cash position ----------
def test_position_equals_opening_plus_flows(data):
    _, bank, _ = data
    acc = gd.ACCOUNTS
    rates = pd.DataFrame({"date": pd.to_datetime(["2026-07-01"] * 2), "ccy": ["USD", "GBP"], "rate": [1.1, 0.85]})
    pos = daily_position(bank, acc, rates, "2026-07-01", "2026-11-30")
    last = pos[pos.date == "2026-11-30"].set_index("account_id")
    for _, a in acc.iterrows():
        expect = a.opening + bank.loc[bank.account_id == a.account_id, "amount"].sum()
        assert last.loc[a.account_id, "balance"] == pytest.approx(expect, abs=0.01)
    assert last.loc["ACC-USD-01", "balance_eur"] == pytest.approx(last.loc["ACC-USD-01", "balance"] / 1.1, rel=1e-9)


# ---------- Forecast ----------
def test_forecast_shape_and_running_balance():
    hist = pd.DataFrame({"value_date": pd.date_range("2026-10-05", periods=56, freq="D"), "amount": -1000.0})
    sched = pd.DataFrame({"value_date": [pd.Timestamp("2026-12-10")], "amount": [50_000.0]})
    fc = forecast_account(hist, sched, 100_000.0, "2026-11-29", horizon=13)
    assert len(fc) == 13
    assert fc["baseline"].iloc[0] == pytest.approx(-7000.0)
    assert fc["closing_balance"].iloc[-1] == pytest.approx(100_000 + 50_000 - 7000 * 13)


def test_backtest_uses_only_past_information(data):
    ledger, bank, _ = data
    bt = backtest(ledger, bank, "ACC-EUR-01", "2026-10-04")
    assert bt["weeks"] == 8 and len(bt["detail"]) == 8
    assert bt["detail"]["week_ending"].min() > pd.Timestamp("2026-10-04")
