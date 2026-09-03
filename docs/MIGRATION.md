# Legacy data migration

**Source of truth: `melsoftzimco_mksec`** — the live database
`application/config/database.php` points at. See `BASELINE.md` for why the five
SQL dumps in the legacy repository are not it.

Code: `backend/apps/legacy/`. Command: `manage.py migrate_legacy`. 90 tests.

---

## How to run it

```bash
# 1. Freeze the source. A migration must be repeatable a year from now, and
#    reading a live database mid-term gives a torn read.
mysqldump -uroot --single-transaction --skip-lock-tables --complete-insert \
    melsoftzimco_mksec > live.sql

# 2. Dry run. This is the default; it does all the work and rolls back.
python manage.py migrate_legacy --dump live.sql

# 3. Read the blockers. Then apply.
python manage.py migrate_legacy --dump live.sql --apply

# 4. Destroy the dump. It contains every learner's details and every
#    account's password in plain text.
rm live.sql
```

`--only <loader>` runs one loader and everything it depends on. `--list` shows
the loaders and their order.

**Re-running is safe.** Identity is (source fingerprint, legacy table, legacy
id), so a second run resumes rather than duplicating — which matters most for
the table it would hurt most: payments.

---

## What a run produces

| | |
|---|---|
| `MigrationRun` | what was read, its SHA-256, which loaders, dry or applied |
| `MigratedRecord` | every legacy row and what became of it |
| `MigrationIssue` | every defect met, at `notice` / `defect` / `blocker` |

A migration that leaves no trace is not verifiable. Six months after cutover
"where did this learner come from?" and "why is this invoice four cents off?"
are the only questions that matter, and neither can be answered from the
migrated rows alone.

---

## The live run

Against `melsoftzimco_mksec`, 2026-09-03:

| | Legacy | Migrated | |
|---|---:|---:|---|
| `students` | 98 | **98** | ✅ |
| `student_session` | 98 | **98** | ✅ |
| `staff` | 11 | **11** | ✅ |
| `subjects` | 25 | **25** | ✅ |
| `teacher_subjects` | 112 | 110 | 2 teachers deleted |
| `student_fees_master` | 95 | 94 | 1 enrolment deleted |
| `exam_schedules` | 116 | 114 | 2 collapsed onto one paper |
| `exam_results` | 1,085 | 1,046 | 39 duplicate rows collapsed |
| payment entries | 138 | 115 | 23 unattributable — see below |

**The money reconciles exactly.**

| | |
|---|---:|
| Legacy payments attached to an invoice that still exists | **$18,661** |
| Migrated `Payment` total | **$18,661** |
| Allocated to invoices | **$18,661** |
| Unallocated | **$0** |

23 blockers, 117 known legacy defects, 131 notices.

---

## ★ What the migration found

### $3,735 of receipts belong to nobody

21 of 127 `student_fees_deposite` rows — **one dollar in six of everything the
school has ever taken** — point at a `student_fees_master` that no longer
exists. Legacy deletes an invoice and leaves its payments behind, because there
is not one foreign key constraint in 177 tables. The deposit's `invoice` column
only repeats the same dead id, so there is nothing else to go on.

That money is refused, not guessed at. Attaching it to a plausible learner would
be inventing financial history. **This is the one blocker that needs a human
before cutover.**

### `student_fees_master.amount` is `0.00` on all 95 rows

The column that holds what a learner was charged **was never written.** Legacy
re-derived the figure from the price list on every screen that needed it — which
is exactly why no two of its fee reports agreed and why the outstanding report
could not be trusted.

The migration takes the charge from the fee structure instead, and gives each
invoice a line per fee type. Legacy had no invoice lines at all, so a parent
asking "what is the $50 for?" could not be answered from the system.

### Every exam was attached to no year, and one had been deleted

`exams.sesion_id` is **`0` on both live exams** — the vendor's exam form never
set it. Read literally, both exams resolve to nothing, all 116 schedules go with
them, and **all 1,085 results are lost**: the largest body of real data in the
system, and the only part that cannot be re-entered from paper.

The year is recovered from the exam's own schedules, which do carry
`session_id` and agree. Separately, 5 schedules point at exams 1 and 2, which
have been deleted; a clearly-labelled placeholder exam is created so the marks
survive attached to something a person can find and rename.

### 39 learners hold two marks for one paper

Legacy has no unique constraint on (learner, paper), so a re-entered mark became
a second row and every class total counted both. Collapsed to one; the 5 cases
where the two marks **disagree** are listed individually.

### 268 of 274 enrolments in one dump are orphans

`student_session` rows for students that were deleted. Refused, and listed.

---

## What is deliberately not migrated

### Passwords

`users.password varchar(50)`, plain text. **1,613 of them** in one backup in the
legacy repository. Not one is carried across. Every migrated account arrives
inactive with an unusable password and `must_change_password`, and goes through
password reset. Migrating those strings would move a breach rather than end one.

### Permissions

`permission_category` and `roles_permissions` are refused, deliberately. The
legacy catalogue is the wrong shape *and* known to be wrong in substance: 47
controllers borrow Academics' `class` code, modules 21 and 22's codes are absent
so twelve checks deny everyone but Super Admin, and the live catalogue holds 275
rows against the Oxford backup's 130 — the same product with a different
permission set and no canonical mapping.

Roles are migrated **by name only**. What each legacy role held is recorded as
an issue so nobody has to reconstruct it from the dump, and the school grants
permissions deliberately.

Where a legacy role's slug matches one the new system already seeds, the seeded
role is reused — which grants its permissions to whoever held the legacy role.
That is the right outcome, and it raises a `role_matched_existing` notice
because it cannot happen quietly.

### Journal entries

The rebuilt billing module posts every payment to the ledger. This migration
does not.

The live database has 50 configured accounts, 127 deposits and **`journal` = 0**.
Legacy never posted anything, so there are no historical entries to reproduce
and no opening balances to tie to. Generating them here would manufacture an
accounting history that never existed and make the new ledger disagree with
every statement the school has already issued.

The correct opening position is a single dated opening-balance journal, agreed
with the school's accountant against real bank statements, entered once at
cutover. That is a finance decision, not a data-migration one.

---

## Decisions a school has to confirm

| Decision | What the migration did | Why it is not automatic |
|---|---|---|
| **Which year is current** | Read `sch_settings.session_id`, else the latest year with enrolments | `sessions.is_active` is `'no'` on **every** row including the year being taught, and the vendor seeds sessions to 2029-30 — so "newest" would make an empty future year current and hide every learner |
| **Terms** | One synthetic *Full Year (migrated)* term per year | Legacy has no terms table at all. Splitting a year into three retrospectively means inventing dates it never held |
| **The 21 orphan deposits** | Refused | $3,735 that cannot be attributed to a learner from the data |
| **Exam publication** | Everything arrives unpublished | Legacy had no publish concept; results were visible the moment they were typed |
| **Reconstructed exams** | Named *"Deleted exam N (recovered)"* | Only the school knows which exam it was |
| **Marks above the paper total** | Refused | Legacy applied no upper bound, so the real mark is unknown |

---

## Design notes

**Why a dump rather than a live connection.** Reproducibility. A dump has a
SHA-256, so a run can be repeated byte-for-byte later to explain a discrepancy;
a live read gives a torn view — invoices captured before a payment, payments
after it. It also means no MySQL driver, no credentials, and no possibility of
writing to the source.

**Why the whole run is one transaction.** A half-migrated school, with learners
but no fees, is worse than an empty one, because it looks finished.

**Why loaders declare dependencies.** `student_fees_deposite` points at
`student_fees_master` → `student_session` → `students`, and legacy enforces none
of it. Get the order wrong and references resolve to nothing, silently, and a
school's fee history arrives detached from its learners. The order is computed,
not hand-maintained.

**Why coercion is one module.** `is_active` is `varchar(255)` on 38 of 159
tables, `updated_at` is `varchar` on 48, and money is `float(10,2)` or JSON in a
text column. Every one of those needs a decision, and the decisions belong
somewhere they can be read and tested rather than scattered across seven
loaders. The rule throughout is **never invent a value**: what cannot be read
becomes an issue and an empty field, never a plausible-looking guess.

**Why the parser is duplicated.** `tools/baseline/capture.py` must run on a
machine with no Django and no virtualenv, so it cannot import `apps.legacy`.
`apps/legacy/tests/test_parser_agreement.py` fails if the two ever disagree
about the same file — which it did on its first run, catching a real bug in the
baseline capture that had been silently losing rows.

---

## Still to do before cutover

1. **Resolve the 21 orphan deposits** — $3,735. Needs the school's records.
2. **Enter the opening ledger balance** — with the accountant, from bank
   statements.
3. **Confirm the current year and term**, and split the synthetic full-year term
   if the school wants real terms.
4. **Grant permissions** to the ten migrated roles.
5. **Rename the reconstructed exams.**
6. **Password reset for all 11 staff accounts**, which arrive inactive.
7. **Destroy the dumps**, including the two other schools' backups tracked in
   the legacy repository.

---

## No screens

This phase adds no frontend. A migration is a one-time operations task run from
a terminal by whoever holds the database credentials, and the run's own report
plus `MigrationIssue` is the interface. Building an admin screen for it would
put a button in the product for something that must never be pressed twice by
accident.

The audit trail it leaves — `MigrationRun`, `MigratedRecord`, `MigrationIssue` —
is queryable and is what parity testing reads next.
