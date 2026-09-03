# Baseline capture

**Taken 2026-09-02.**
Harness: `tools/baseline/capture.py`. Captures: `tools/baseline/captures/`.

Blueprint §13 asked for this **before Foundation began**. It did not happen, and
it is being taken now with all 29 modules built. That order matters and is
recorded rather than smoothed over: the later a baseline is taken, the more of
the legacy system's drift is already inside it.

The legacy system has **no test suite**. This is the only comparison set that
will ever exist, so migration and parity testing are checked against it. Per
§13, figures known to be wrong are captured too, so a later divergence is
*explained* rather than discovered.

---

## ★ The SQL dumps are not the production database

The capture began against `DB CLEANED/mp (2).sql`, the fullest of five dumps in
the repository. Starting MariaDB to attempt the second half of the capture
revealed a live database — **`melsoftzimco_mksec`, "MK GROUP OF SCHOOLS
SENIOR"**, last sign-in 2026-08-08 — holding materially different data.

| | Live DB | `mp (2).sql` |
|---|---:|---:|
| Tables | **177** | 175 |
| Rows | **3,767** | 2,455 |
| **Students** | **98** | 6 |
| Staff | **11** | 1 |
| Users | **196** | 12 |
| Fee invoices | **95** | 17 |
| **Fee payments** | **127** | 4 |
| **Exam results** | **1,085** | **0** |
| Uniform stock rows | 16 | 126 |
| `unif_stock_mgnt` | **0** | 35 |
| `journal` / `cashbook` | **0 / 0** | 6 / 58 |

They are **not snapshots of one system**. The live database is a school running
academics and fee collection with no uniforms, ledger or supplier data; the dump
is a system with uniforms and finance data and **no exam results at all**. Each
holds what the other lacks.

**`melsoftzimco_mksec` is the migration source.** The dump-based captures are
kept for comparison but are not the baseline.

---

## ★ The general ledger is empty after real use

This is the strongest single result of the capture.

| | Rows |
|---|---:|
| `glledger_account` — the chart of accounts | **50** |
| `student_fees_deposite` — payments actually taken | **127** |
| **`journal` — the general ledger** | **0** |
| **`cashbook`** | **0** |

A school has taken 127 real payments against a chart of 50 configured accounts,
and **nothing has ever been posted to the ledger**.

Module 9 recorded "legacy has no double entry and never posts to the ledger" as
an inference from reading the code. It is now a measurement from production.

---

## What the live database actually contains

**177 tables, 86 populated, 3,767 rows.**

| Module area | Rows | Largest tables |
|---|---:|---|
| 28 Administration | 1,335 | `roles_permissions` 696, `permission_category` 275, `users` 196, `userlog` 160 |
| **6 Examinations** | **1,203** | `exam_results` **1,085**, `exam_schedules` 116 |
| 7 Billing | 317 | `student_fees_deposite` 127, `student_fees_master` 95 |
| 2 Learners | 200 | `students` 98, `student_session` 98 |
| 1 Academics | 157 | `teacher_subjects` 112, `subjects` 25 |
| 9 Finance | 98 | `glledger_account` 50, `glsub_account` 24 — **chart only, no entries** |
| 3 Staff / HR | 52 | `staff_designation` 19, `staff` 11 |
| 12 Fleet / 18 Transport | 36 | `transport_route` 25 |
| 16 Uniforms | 32 | `uniformitem` 16, `unif_stock_level` 16 |
| 8 Currency | 20 | `currency` 7 |
| 25 Messages | 12 | `read_notification` 5, `messages` 1 |
| 29 Website | 7 | `front_cms_pages` 4 |
| 20 Sport | 5 | `teams` 2 |
| 13 Payroll | 5 | `leave_types` 5 — **lookup only, 0 payslips** |
| 19 Medical | 4 | `allergies` 2 |
| 21 Discipline | 4 | `incident_types` 2, `incident_categories` 2 — **0 incidents** |
| 4 Attendance | 3 | `student_attendences` 3 |
| 24 Downloads | 3 | `contents` 3 |
| 22 Certificates | 2 | 1 each |
| 5 Homework | 1 | `homework` 1 |

**Six module areas hold nothing at all:** Fixed Assets, Partners
(customers/suppliers), Library, Inventory, Dormitory, Help Desk.

### What that means for migration

The real work is narrow and clear:

1. **Examinations** — 1,085 results and 116 schedules. The largest body of
   business data in the system, and the one with the most to lose.
2. **Learners and academics** — 98 students, 98 enrolments, 112 subject
   allocations, the class/section/subject structure.
3. **Billing** — 95 invoices and 127 payments.
4. **Administration** — 196 users and the permission catalogue, which must be
   mapped onto the rebuilt role model rather than copied.
5. **Reference data** — currencies, fee groups, transport routes, departments.

Everything else is a lookup table, a token row, or nothing. **No ledger entries,
no payslips, no library loans, no assets, no stock movements** need to move,
because none exist.

---

## ★ Corrections this capture forced

Three classes of error, all caught by measuring rather than reading.

### 1. Data-emptiness claims researched against the wrong source

Modules 19-25 recorded a recurring "the tables are empty in production" note,
building to "six consecutive modules with empty tables". **That was measured
against the SQL dumps.** Against the live database:

| Module | Recorded | Live database | Verdict |
|---|---|---|---|
| 19 Medical | "all three tables empty in production" | `medical` 1, `medical_details` 1, `allergies` 2 | ❌ corrected |
| 20 Sport | "`sport`, `teams`, `student_sport` empty" | `sport` 0, **`teams` 2, `student_sport` 1** | ❌ corrected |
| 21 Discipline | ★ "**all three tables are absent from the database**" | tables **exist**; `incident_types` 2, `incident_categories` 2, `incident_reports` 0 | ❌ **corrected — this was a ★ headline** |
| 24 Downloads | "`contents` empty" | **`contents` 3** | ❌ corrected |
| 25 Messages | "`messages` empty (0 rows)" | `messages` 1, `send_notification` 2 | ❌ corrected |
| 22 Certificates | "vendor sample row only" | 1 each | ✅ stands |
| 29 Website | "four pages" | `front_cms_pages` 4 | ✅ stands |

All are corrected inline in `PROGRESS.md` and `MASTER_BLUEPRINT.md`, marked as
corrections rather than silently rewritten.

**Module 21's permission finding is unaffected and still stands**: the three
`incident*` codes remain absent from `permission_category`, so all twelve checks
still deny everyone but Super Admin. What changed is only the claim that the
*tables* were missing — they exist, and the module was configured and never
used.

### 2. The capture's own parser lost rows

Found by `apps/legacy/tests/test_parser_agreement.py`, which exists to hold the
two copies of the dump parser together — the migration's, and this capture's.

`capture.py` ended each `INSERT` at the first `;` it found. Legacy descriptions
and `amount_detail` JSON contain semicolons, so the statement was truncated
there and every later row in it was **silently lost** — the table simply
reported fewer rows, or zero, with no error.

| Figure | Was | Is |
|---|---:|---:|
| Live total rows | 3,766 | **3,767** |
| Live `messages` | 0 | **1** |
| `mp (2).sql` total rows | 2,402 | **2,455** |
| `mp (2).sql` `cashbook` | 5 | **58** |

Both parsers now scan for the statement terminator with quote awareness, and
the test fails if they ever disagree about the same file again.

**The module 9 finding is unaffected and still exact**: live `journal` = 0,
`cashbook` = 0, against 50 accounts and 127 deposits. Those were already zero
and cannot be undercounted.

### 3. A misattributed measurement

Module 16 recorded *"19 rows of the live `unif_stock_level` are negative, down to
`-85`, with `unif_stock_mgnt` carrying the matching negative `total_cost_price`
and `profit_loss`."*

| Claim | Verified |
|---|---|
| Negative stock exists | ✅ Yes — in the dumps |
| Reaches `-85` | ✅ Exactly |
| Matching negative `total_cost_price` / `profit_loss` | ✅ 10 rows, `profit_loss` to `-340` |
| In `unif_stock_level` | ❌ No — 126 dump rows and 16 live rows, **all non-negative** |
| 19 rows | ❌ No — **10 of `unif_stock_mgnt`'s 35 rows** |

The table name and count were wrong; the substance and the figure `-85` are
exact. The live database's `unif_stock_mgnt` is **empty**, so this data exists
only in the dumps.

### What is *not* affected

Every finding read from **source code** — missing permission checks, borrowed
permission codes, copy-pasted controllers, `max($debit, $credit)`,
`$accounts_receivable = $total_revenue`, the nine BI views that are the balance
sheet, the unguarded uploads — is unchanged. Those were measured by reading the
application, not the data. The corrections above are confined to claims about
**how much data a table held**.

---

## Known-wrong figures, captured deliberately

Per §13, so that a divergence after migration is explained rather than
discovered. Carried in the harness as `KNOWN_WRONG`, so the register travels
with the capture.

| Table / column | What to expect | Why |
|---|---|---|
| `journal`, `cashbook` | **empty despite 127 payments** | m9: no double entry; nothing ever posts |
| `unif_stock_mgnt.qnty_on_hand` | 10 rows negative, to `-85` *(dumps only)* | m16: `$leftquantity` written back with no guard |
| `unif_stock_mvmnt` | every outbound movement written twice | m16: the pair differs only in `balance varchar(255)` formatting |
| `staff_payslip.net_salary` | whatever was POSTed, not computed | m13: the server never computes or checks it |
| `book_issues.return_date` | due date until return, then return date | m14: one column, two meanings |
| `item_issue.is_returned` | inverted — every issue born "returned" | m15: inverted at both ends |
| `front_cms_pages.publish_date` | `'0000-00-00'` on the Home row | m29: `date NOT NULL`, no default |

---

## What was done to the live database: nothing

- MariaDB was started; it was already installed and configured.
- Every statement against `melsoftzimco_mksec` was a `SELECT` or a
  `mysqldump --single-transaction`.
- **No database was created, altered or dropped.** The scratch database
  discussed earlier proved unnecessary once the live data could be read
  read-only.
- The `mysqldump` output contained real student data. It was used to produce the
  aggregate capture and then **deleted**; it is not in the repository and must
  not be committed.
- The committed captures hold **table names and numeric aggregates only** — no
  names, no addresses, no marks. Verified before committing.

---

## Still outstanding: the rendered-output baseline

Fee statements, the trial balance and receipts as the legacy **screens** render
them are computed by PHP inside view files — modules 26 and 27 measured 40 and
38 raw queries in templates. They cannot be derived from SQL.

Capturing them means running the legacy application. That needs Apache, a login,
and a copy of the app pointed at a database — and the standing constraint is
that `mks/` is read-only, so it would have to be a **copy** of the app, not the
original.

Two things make this worth less than it first appeared:

1. The live ledger is **empty**, so a legacy trial balance renders nothing to
   compare against.
2. Modules 26 and 27 established that **thirteen report screens render the
   balance sheet regardless of their title**, and three more fatal-error on
   submission. Capturing those outputs preserves a bug, not a baseline.

What remains genuinely worth capturing is the **fee statement and receipt for a
handful of the 127 real payments** — the documents a school will compare by eye
on day one. That is a small, bounded job, and it is the one piece of the
baseline still open.

---

## Reproducing this

```
# from a dump
python tools/baseline/capture.py --dump "…/mp (2).sql" --out captures/mp__2_.json

# from the live database (read-only)
mysqldump -uroot --single-transaction --skip-lock-tables --complete-insert \
    melsoftzimco_mksec > live.sql
python tools/baseline/capture.py --dump live.sql --out captures/live.json
rm live.sql          # it contains real student data

# compare any two captures
python tools/baseline/capture.py --compare captures/a.json captures/b.json
```

`--complete-insert` is required: the parser reads the column list from each
`INSERT`. The capture records the source's SHA-256 and byte length, so a later
run can prove it read the same data.
