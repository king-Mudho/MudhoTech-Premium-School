# Integration testing

`backend/apps/integration/` — **52 tests**, five files.

Every module has its own suite and each passes. That is not the same as the
system working: 29 modules that each hold their own invariants can still
disagree at the seams, and the seams are where a school's money and a learner's
marks actually live.

These tests assert only things **no single module's suite can** — a flow that
starts in one module and ends in another. Nothing here duplicates a module test.

---

## What is covered

| File | The seam | Tests |
|---|---|---:|
| `test_fee_to_ledger.py` | Learners → Billing → Finance → Reporting | 8 |
| `test_permission_boundaries.py` | The role model, across every module | 17 |
| `test_marks_to_reporting.py` | Academics → Examinations → report card → Analytics | 7 |
| `test_events_and_notifications.py` | Billing / Attendance → Messaging | 11 |
| `test_payroll_and_assets.py` | Payroll and Fixed Assets → Finance | 9 |

Each test names the legacy behaviour it holds the line against. "It created a
learner" proves nothing; "it refused to attach money to a learner who does not
exist" is the point.

---

## The invariants under test

**The trial balance balances after every path that writes to it.** Not by
posting a hand-built entry — through invoicing, discounts, extra charges,
payments in four methods, payroll approval, depreciation and impairment. Legacy's
trial balance took `max($debit, $credit)` per row, so it always balanced and
therefore proved nothing.

**The receivable control equals the sum of invoice balances.** A subsidiary
ledger that disagrees with its control is the classic accounting failure, and it
is invisible until somebody reconciles them. Both sides are computed
independently here and compared.

**A closed period refuses a payment taken inside it — and the receipt does not
survive the refusal.** Billing does not know about fiscal periods and Finance
does not know about receipts, so this only holds if the two are in one
transaction. Reopening lets the same payment through, because a refusal has to
be recoverable rather than a dead end.

**One mark reads the same everywhere.** Through the result row, the marks sheet,
the report card and the analytics KPI. Legacy recomputed each in a different
view file with its own SQL, which is how one learner held two averages on two
screens.

**A notification never breaks the thing that caused it.** A school's cashier
must be able to take money when the SMS gateway is down, and the register must
save when it is down at 8am. Both are asserted by breaking the gateway and
checking the write survived.

**The worker is dispatched after commit.** A rolled-back payment dispatches
nothing, so a receipt cannot go out for money that was never taken.

---

## ★ What these tests establish that module suites could not

### Separation of duties actually holds

The legacy system's central defect was 47 controllers sharing Academics' `class`
permission code: marking a register gave you the school's debtor list, the
payroll and the discipline register. These tests check the split from the other
side.

- A **cashier** takes a payment (201) and is refused a journal entry (403).
- A **teacher** reads exam results (200) and is refused invoices, payments, the
  trial balance and payslips (403 on all four).
- An **accountant** reads the ledger (200) and is refused the discipline
  register (403).
- Ten sampled endpoints across the whole surface answer 401/403 to an anonymous
  caller. Legacy answered `302 → HTML 200`, so a client could not tell a denial
  from an empty list.

### `approve` is genuinely distinct from write

`admin` holds `finance.*: RW`, and closing a fiscal period is an `approve`
action. The admin is refused; the accountant, who holds `finance.*: FULL`, is
allowed. Legacy had four actions and no notion of authorisation at all — anyone
who could edit could also authorise, which is how a payslip existed the moment
a form was submitted.

### The permission layer fails closed

`has_module_action("billing.invoicce", "view")` — a typo — denies. So does an
unknown module and an unknown action. This is the property that makes all 28
other modules' checks trustworthy.

### Deactivation bites at the next request

Tested through a **real session login**, not `force_authenticate`, which injects
the user past the authentication layer and would have made the assertion pass
whatever the layer does. Legacy checked `is_active` when a session was created
and never again, so a dismissed employee kept working until they closed the
browser.

### Absence is not a zero, all the way to the KPI

BR-EXM-006 is a module-level rule, but it only *matters* in the aggregate. An
absent learner is excluded from the class average and from the analytics
dashboard, rather than dragging both down with a zero — which is what legacy's
`get_marks = 0` did on every screen that read it.

### A KPI a caller may not see is absent, not zeroed

The analytics dashboard is one endpoint reading eight modules, so it is the
largest single permission surface in the system. A teacher's dashboard carries
examination KPIs and no billing ones — because "the school has no debtors" is a
different statement from "you may not see the debtors".

---

## Two defaults these tests pin down

Both are deliberate choices that a test could otherwise silently erode.

**Ledger posting is off until a school switches it on.** `FinanceSettings
.auto_post_billing` defaults to false: a school that has not adopted double
entry must not have its invoicing blocked by an accounting requirement it is not
using (BR-FIN-041). Every flow that follows money into the ledger asks for the
`auto_posting` fixture explicitly, so the two states stay visible rather than
assumed.

**Notifications are off on every channel.** `seed_foundation` writes each rule
with all three channels false. A system that starts texting parents the day it
is installed is a support incident. `test_a_fresh_school_is_silent_until_
somebody_switches_a_rule_on` holds that default; everything else opts in through
the `notifications_on` fixture.

---

## Things the tests found

**`SubjectAllocation.teacher` and `ClassTeacher.teacher` are foreign keys to
`accounts.User`, not `StaffProfile`.** The migration was resolving the wrong
one. It passed in isolation only because the two tables' ids happened to line
up in an empty database; running the migration suite alongside another app's
made them diverge and the constraint fired. Fixed in `apps/legacy/loaders/
enrolment.py`, with a test that pushes the sequences apart first so the ids
cannot coincidentally agree.

**A learner with no guardian still raises a campaign** — addressed to the
learner, with no reachable address. That is the state **70 of the 98 live
learners** are in, per the migration. It is not an error and must not stop a
payment being taken, but it is worth knowing that "a campaign exists" is not the
same as "somebody was told".

---

## Running them

```bash
python -m pytest apps/integration -q          # the 52
python -m pytest apps/integration/tests/test_fee_to_ledger.py -q
```

They are slower than module tests by design — each one builds a whole school
through the real services rather than through fixtures that write rows directly,
because a flow assembled out of `objects.create` calls would not exercise the
seam it claims to test.

## What is not covered here

**The frontend.** Twelve navigation items are still `planned: true`, and every
one of them now has a complete backend API behind it — Guardians, Enrolment,
Staff Attendance, Report Cards, Fee Structure, Billing Statements, Bank
Reconciliation, Finance Statements, Partner Settlements, Asset Disposals,
Library Members and Inventory Items. They are screens, not features.

**Parity against the legacy system.** That is the next phase and reads the
migration's own audit trail — `MigratedRecord` gives, for each legacy row, the
new row it became, which is exactly what a parity comparison needs.

---

## One unreproduced failure, recorded

On the first full-suite run after these tests landed, **8 tests in
`apps/website/tests/test_public.py` errored** — the contact-form group,
including `test_the_form_is_rate_limited`. They have not reproduced in four
subsequent runs (one full suite, three targeted runs of the website and
integration suites together), and the suite is green.

`pytest-randomly` picks a new seed each run, so it is an ordering interaction
rather than anything these tests changed — none of them touch website state.
The most likely culprit is the throttle cache: the root `conftest.py` clears it
between tests precisely because throttle counters live outside the per-test
transaction, and the rate-limit test is in the failing set.

It is written down rather than dismissed. If it returns, capture the seed
(`-p randomly --randomly-seed=<n>` is printed in the header) before doing
anything else.
