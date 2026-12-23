-- Bank-to-ledger reconciliation (DuckDB).
-- Inputs: ledger, bank. Output: one row per item with a match status.
-- Pass order matters: strongest evidence first, so a row is never claimed twice.

CREATE OR REPLACE TABLE bank_ranked AS
SELECT *,
       -- the same reference posted twice on one account = duplicate release
       ROW_NUMBER() OVER (PARTITION BY account_id, reference, amount ORDER BY value_date, bank_id) AS dup_rank
FROM bank;

-- Pass 1: exact match on account + reference + amount + value date
CREATE OR REPLACE TABLE m_exact AS
SELECT l.ledger_id, b.bank_id, 'MATCHED' AS status, 0.0 AS amount_diff, 0 AS day_diff
FROM ledger l JOIN bank_ranked b
  ON l.account_id = b.account_id AND l.reference = b.reference
 AND l.amount = b.amount AND l.value_date = b.value_date AND b.dup_rank = 1;

-- Pass 2: timing difference, same reference + amount, value date within 5 calendar days (2 business days + weekend)
CREATE OR REPLACE TABLE m_timing AS
SELECT l.ledger_id, b.bank_id, 'TIMING' AS status, 0.0 AS amount_diff,
       date_diff('day', l.value_date, b.value_date) AS day_diff
FROM ledger l JOIN bank_ranked b
  ON l.account_id = b.account_id AND l.reference = b.reference AND l.amount = b.amount
 AND abs(date_diff('day', l.value_date, b.value_date)) BETWEEN 1 AND 5 AND b.dup_rank = 1
WHERE l.ledger_id NOT IN (SELECT ledger_id FROM m_exact);

-- Pass 3: same reference, different amount
CREATE OR REPLACE TABLE m_amount AS
SELECT l.ledger_id, b.bank_id, 'AMOUNT_MISMATCH' AS status,
       round(b.amount - l.amount, 2) AS amount_diff,
       date_diff('day', l.value_date, b.value_date) AS day_diff
FROM ledger l JOIN bank_ranked b
  ON l.account_id = b.account_id AND l.reference = b.reference AND l.amount <> b.amount
 AND b.dup_rank = 1
WHERE l.ledger_id NOT IN (SELECT ledger_id FROM m_exact UNION SELECT ledger_id FROM m_timing);

CREATE OR REPLACE TABLE matches AS
SELECT * FROM m_exact UNION ALL SELECT * FROM m_timing UNION ALL SELECT * FROM m_amount;

-- Final result: ledger side, then bank-only side.
-- Row order is set by the caller (src/reconcile.py RECON_ORDER) with full tie-breakers.
CREATE OR REPLACE TABLE recon AS
SELECT l.ledger_id, m.bank_id, l.account_id, l.value_date, l.amount, l.reference,
       COALESCE(m.status, 'MISSING_IN_BANK') AS status, m.amount_diff, m.day_diff
FROM ledger l LEFT JOIN matches m USING (ledger_id)
UNION ALL
SELECT l.ledger_id, b.bank_id, b.account_id, b.value_date, b.amount, b.reference,
       CASE WHEN b.dup_rank > 1 THEN 'DUPLICATE_IN_BANK' ELSE 'BANK_ONLY' END AS status,
       NULL AS amount_diff, NULL AS day_diff
FROM bank_ranked b
LEFT JOIN ledger l ON b.dup_rank > 1 AND l.account_id = b.account_id AND l.reference = b.reference
WHERE b.bank_id NOT IN (SELECT bank_id FROM matches);
