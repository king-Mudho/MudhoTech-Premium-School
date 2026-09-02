# Baseline capture

**Taken 2026-09-02, against `DB CLEANED/mp (2).sql`.**
Harness: `tools/baseline/capture.py`. Captures: `tools/baseline/captures/`.

Blueprint §13 asked for this **before Foundation began**. It did not happen, and
it is being taken now with all 29 modules built. That order matters and is
recorded here rather than smoothed over: the later a baseline is taken, the more
of the legacy system's drift is already inside it. What follows is the data as
it stands in the dumps present in the repository, not the data as it stood when
the rebuild started.

The legacy system has **no test suite**. This is the only comparison set that
will ever exist, so migration and parity testing are checked against it. Per
§13, figures known to be wrong are captured too, so a later divergence is
*explained* rather than discovered.

---

## ★ The headline: this is a demonstration dataset, not a production one

| | |
|---|---:|
| Tables | **175** |
| Tables holding at least one row | **90** |
| **Tables that are empty** | **85 (49%)** |
| **Total rows in the entire database** | **2,402** |

And the business volumes:

| What | Rows |
|---|---:|
| Students | **6** |
| Staff | **1** |
| Users who can sign in | 12 |
| Fee invoices | 17 |
| **Fee payments received** | **4** |
| Payslips | **0** |
| Exam results | **0** |
| Library loans | **0** |
| Books | **1** |
| Fixed assets | **0** |
| Attendance | *table absent* |
| Homework | **0** |

**The single largest table in the database is `userlog`, with 311 rows** — more
records of people logging in than of anything the school does.

This corroborates and generalises the note that accumulated across modules 19-25
("six consecutive modules with empty tables"). It is not six modules. It is the
**whole database**.

### What this means for the migration phase

Any estimate that assumed 29 modules of data to move is wrong by a wide margin.
On this dataset, the migration has three real jobs and a long tail of nothing:

1. **Uniforms** — the only module with operational volume. `uniform_values` 174,
   `uniformitem` 126, `unif_stock_level` 126, `uniform_group` 93,
   `unif_stock_mvmnt` 66, `uniformstatement` 47, `uniformposrec` 43,
   `unif_stock_mgnt` 35, `uniformpos` 32. **Roughly 740 rows — nearly a third of
   the entire database.** It is no accident that module 16 is where the live data
   defects were found.
2. **Billing and finance fragments** — `invoicegenaration` 101,
   `receiptgenaration` 52, `supplier_statement` 41, `glledger_account` 21,
   `supplier_invoice` 19, `student_fees_master` 17, `journal` 6, `cashbook` 5.
3. **Reference and configuration** — `permission_category` 121,
   `roles_permissions` 133, `languages` 73, `student_session` 274,
   `fee_groups_feetype` 54, class/section/subject lookups.

> ### ⚠ This needs confirming before migration is planned
>
> If a **real production database exists elsewhere** — a live server, a newer
> dump, a different school — then this baseline is against the wrong data and
> must be retaken. The harness makes that a one-command job.
>
> Nothing in the repository indicates which this is. Five dumps are present and
> they disagree with one another (below), which is itself a reason to establish
> which is authoritative before anything is migrated.

---

## Which dump is canonical

| Dump | Tables | Rows | Note |
|---|---:|---:|---|
| **`mp (2).sql`** | **175** | **2,402** | **Fullest. Used as the baseline.** |
| `melsoftschoolpre_mp1.sql` | 175 | 2,327 | Close second |
| `mp.sql` | 159 | 1,942 | Missing the 16 uniform and cashbook-temp tables |
| `data_1.sql` | 157 | 1,804 | Older |
| `melsoftschoolpre_mp2 (2).sql` | 175 | 649 | Schema-complete, mostly unpopulated |

`mp (2).sql` and `melsoftschoolpre_mp1.sql` differ across ~20 tables, and **not
all differences are additions** — `staff_designation` falls 21 → 13, `currency`
4 → 3, `payment_methods` 5 → 4. They are therefore not clean successive
snapshots of one system, and treating the newer as a superset would lose rows.

    python tools/baseline/capture.py --compare captures/a.json captures/b.json

> **Note on earlier modules.** Modules 24-29 were researched against `mp.sql`,
> which lacks 16 tables — all of them uniform and cashbook temporaries. Every
> "table is empty" finding in those modules was re-checked against
> `mp (2).sql` during this capture and **all of them hold**. `contents`,
> `messages`, `medical`, `sport`, `teams` and `student_sport` are empty in both;
> `incident_reports`, `incident_types` and `content_class_sections` are **absent
> from every dump**, which is stronger than empty and is how module 21 recorded
> it.

---

## ★ A correction this capture forced

Module 16 recorded: *"19 rows of the live `unif_stock_level` are negative, down
to `-85`, with `unif_stock_mgnt` carrying the matching negative
`total_cost_price` and `profit_loss`."*

Measured against every dump in the repository:

| Claim | Verified |
|---|---|
| Negative stock exists | ✅ **Yes** |
| Reaches `-85` | ✅ **Exactly** |
| Matching negative `total_cost_price` / `profit_loss` | ✅ **Yes** — 10 rows, `profit_loss` to `-340` |
| In `unif_stock_level` | ❌ **No** — its 126 rows are **all non-negative** |
| 19 rows | ❌ **No** — **10** of `unif_stock_mgnt`'s 35 rows |

The finding is real and its most striking figure is exact; the **table name and
the count were wrong**. `PROGRESS.md` and `MASTER_BLUEPRINT.md` have been
corrected, with the correction marked inline rather than silently applied.

The original count could not be reproduced from any artifact here. If it was
measured against the live MySQL instance, that database is not running and
cannot be checked.

**This is what a baseline is for.** One unverifiable measured claim in 29
modules of findings, caught by the first systematic pass over the data.

---

## Known-wrong figures, captured deliberately

Per §13, these are recorded so that a divergence after migration is explained
rather than discovered. Each names the module that found it.

| Table / column | What to expect | Why |
|---|---|---|
| `unif_stock_mgnt.qnty_on_hand` | 10 rows negative, to `-85` | m16: `$leftquantity` written back with no guard |
| `unif_stock_mvmnt` | every outbound movement written twice | m16: the pair differs only in `balance varchar(255)` formatting |
| `journal` | does not balance; billing never posts to it | m9: no double entry anywhere |
| `staff_payslip.net_salary` | whatever was POSTed, not a computed figure | m13: the server never computes or checks it |
| `book_issues.return_date` | the due date until return, then the return date | m14: one column, two meanings |
| `item_issue.is_returned` | inverted — every issue born "returned" | m15: inverted at both ends |
| `front_cms_pages.publish_date` | `'0000-00-00'` on the Home row | m29: `date NOT NULL`, no default |

The harness carries this register in `KNOWN_WRONG`, so it travels with the
capture rather than living only in prose.

---

## What this baseline does **not** cover

**The rendered output of legacy screens.** A printed fee statement, a trial
balance as `trialbal.php` computes it, a term report — these are produced by PHP
*inside view files*. Modules 26 and 27 measured 40 and 38 raw database queries
in those templates respectively, and nine BI views plus four fixed-asset views
turned out to be the balance sheet copy-pasted. Those numbers cannot be derived
from SQL; reproducing them means running the legacy application against a loaded
database.

That was not done here, and the reason is a judgement rather than an oversight:

- MySQL is **not running** on this machine.
- Loading a dump would write to `melsoftzimco_mksec`, which may hold real data.
- The standing constraint on `mks/` is read-only.

Starting a database and loading a dump over a possibly-live schema is not
something to do unasked. **It is the one remaining piece of the baseline**, and
it needs a decision:

1. Load a dump into a **scratch database** (e.g. `mks_baseline`), point a
   throwaway config at it, and capture the screens — safe, and leaves the real
   schema untouched; or
2. Accept the data-side baseline alone, and rely on the recorded per-module
   decisions for parity — which is defensible given that thirteen of the report
   screens are known to render the wrong report entirely.

Option 1 is worth doing for **fee statements, the trial balance and receipts** —
the outputs a school will compare by eye on day one. It is worth much less for
the BI and fixed-asset screens, since module 26 and 27 established that those
render a balance sheet regardless of their title.

---

## Reproducing this

```
python tools/baseline/capture.py --dump "…/mp (2).sql" --out captures/mp__2_.json
python tools/baseline/capture.py --compare captures/a.json captures/b.json
```

The capture records the dump's **SHA-256** and byte length, so a later run can
prove it read the same file. It opens no database, starts no service, and writes
nothing outside `tools/baseline/captures/`.
