# Data parity

`backend/apps/legacy/parity/`. Command: `manage.py parity_report`. **13 tests.**

Not the same thing as the 28 `apps/*/tests/test_parity.py` suites. Those are
**capability** parity — the rebuilt module can do what the legacy module did.
This is **data** parity: given the school's actual rows, do the two systems put
the same number in front of the bursar?

---

## What parity means here

Often the two systems disagree, and they should. Legacy's arithmetic is wrong in
several documented, specific ways, so "match legacy exactly" would be a
requirement to reproduce its bugs. The standard is narrower and much more
useful:

> **Every difference is either zero or named.**

A named difference — with the legacy line of code that causes it and the rule
that supersedes it — is a decision the school signed off. An unnamed one is a
migration defect.

Every comparison lands in one of three verdicts:

| | |
|---|---|
| **match** | the two agree |
| **explained** | they differ, and `register.py` names why |
| **unexplained** | they differ and nothing accounts for it |

A run passes when `unexplained == 0`. Nothing else.

---

## The live result

Against `melsoftzimco_mksec`, 2026-09-08:

```
match          94
explained      16
unexplained     0
```

| Figure | Legacy | Rebuilt | |
|---|---:|---:|---|
| Learners | 98 | **98** | match |
| Enrolments | 98 | **98** | match |
| **Attributable receipts** | **$18,661** | **$18,661** | **match** |
| Unattributable receipts | $3,735 | $0 | explained |
| Exam papers | 116 | 114 | explained |
| Exam results | 1,085 | 1,046 | explained |
| Average mark | 35.7548 | 35.7199 | explained |
| Ledger entries | 0 | 0 | explained |

Explained by:

| Count | Divergence | Rule |
|---:|---|---|
| 10 | `receipt_numbers_deduplicated` | BR-BIL-002 |
| 1 | `two_outstanding_reports_disagree` | BR-BIL-004 |
| 1 | `unattributable_receipts_refused` | migration blocker |
| 1 | `one_paper_scheduled_twice` | BR-EXM-002 |
| 1 | `duplicate_results_collapsed` | BR-EXM-002 |
| 1 | `absent_learners_excluded_from_averages` | BR-EXM-006 |
| 1 | `ledger_has_no_history_to_reproduce` | BR-FIN-041 |

---

## ★ What the comparison found

### Legacy holds two debtor lists, and they disagree

`Studentfeemaster_model` contains **two implementations of outstanding fees**,
in one file:

* `get_outstanding_fees()`, line 80 —
  `isset($amount_detail['amount']) ? floatval(...) : 0`. Payments are nested
  under `"1"`, `"2"`, … so `isset()` is **never true**, `$paid_amount` is
  **always zero**, and every learner appears to owe the whole fee.
* `outstandingFees()`, line 527 — walks the numbered keys with
  `JSON_EXTRACT(..., CONCAT('$."', numbers.n, '"'))` and reads them correctly.

Across the live data the first reports **$0 received** and the second **$22,396**.
Which number a bursar saw depended on which menu item they clicked. This is the
single largest discrepancy in the whole exercise, and it is between two legacy
screens — before the rebuilt system is consulted at all.

The broken one has a second defect: it joins `student_session.id` to
`fee_groups_feetype.session_id`. Those are different things — the second is an
academic year id — so the learner name and class printed on every row of that
report belong to whichever enrolment happens to share the number.

### Even the correct reader stops at ten payments

`SELECT '0' UNION … UNION SELECT '9'` is the whole key space. An eleventh
payment on a deposit row is silently dropped by legacy's *good* implementation.

### Two papers were each scheduled twice

`teacher_subjects` allows two allocations for one class and subject — a subject
with two teachers — and the exam timetable follows the allocation rather than
the paper. So `(exam 3, class 1, subject 27)` and `(exam 3, class 3, subject 20)`
each have **two `exam_schedules` rows**, and 39 of the 1,085 results are a
learner's second mark for a subject they sat once. Legacy counted both in every
average.

This is what the 116 → 114 and 1,085 → 1,046 numbers are. It was found *by the
parity run*: the harness first keyed duplicates on `(student, exam_schedule)`,
found none, and reported 39 results going missing as **unexplained**. Keying on
the grain the rebuilt `ExamPaper` is actually unique on — `(exam, class,
subject)` — showed what had really happened.

### $3,735 is on nobody's report, in either system

21 deposit rows point at a `student_fees_master` that no longer exists. The
migration refuses them. So does legacy — its joins are INNER, so its own reports
omit them too. The money is in the bank and on no statement either system can
produce.

---

## Running it

```bash
# migrate first, then compare against what the migration produced
python manage.py migrate_legacy --dump live.sql --apply
python manage.py parity_report --dump live.sql --json parity.json
```

`--run <id>` checks a specific `MigrationRun`; the default is the latest applied
run for that source. The command is read-only and exits non-zero if anything is
unexplained.

Learner-level figures are matched through `MigratedRecord`, so each comparison
is between the **same child** on both sides rather than between two rows that
happen to sort into the same position. The fingerprint scopes the id map, so two
schools migrated into one database cannot be compared against each other's rows.

---

## The register

`parity/register.py` holds the eleven agreed divergences. Each carries the legacy
code path, the rule that replaces it, and **what a bursar will notice on the
day** — because an entry a school cannot read and agree to is an assertion, not
a decision. A test enforces that every entry has all three.

Adding one is a decision, not a convenience. The harness has to be able to fail:
`test_a_learner_who_owes_money_and_was_not_migrated_is_unexplained` and
`test_marks_that_vanish_without_a_reason_are_unexplained` exist to prove it
still does.

---

## What this does not cover

**Rendered screens.** A printed fee statement is computed by PHP inside a view
file — modules 26 and 27 measured 40 and 38 raw queries in templates — so it
cannot be derived from SQL. Its *inputs* are compared here; its layout is not.
See `BASELINE.md` for why this is worth less than it first appears (the live
ledger is empty, and thirteen report screens render the balance sheet regardless
of their title).

**Modules with no live data.** Fixed Assets, Partners, Library, Inventory,
Dormitory and Help Desk hold nothing in the live database, so there is nothing to
compare. Their capability parity is covered by their own `test_parity.py`.
