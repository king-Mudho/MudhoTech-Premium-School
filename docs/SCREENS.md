# The deferred screens

Eleven screens built, one nav item repointed. **Nothing is marked `planned` any
more** — every navigation item resolves to a real screen over a real endpoint.

Frontend: 84 → **95 routes**. `tsc`, `eslint` and `next build` all clean.

---

## What was deferred, and where it landed

| Screen | Route | Reads |
|---|---|---|
| Guardians | `/learners/guardians` | `/learners/guardians/` |
| Enrolment | `/learners/enrolment` | `/learners/enrolments/` |
| Staff Attendance | `/attendance/staff` | `/attendance/staff-marks/`, `/attendance/staff/mark/` |
| Report Cards | `/examinations/report-cards` | `/examinations/report-card/` |
| Fee Structure | `/billing/fee-structure` | `/billing/fee-structures/` |
| Billing Statements | `/billing/statements` | `/billing/statement/` |
| Bank Reconciliation | `/finance/bank-reconciliation` | `/finance/reconciliations/` |
| Receipts & Payments | `/partners/settlements` | `/partners/settlements/` |
| Disposals | `/fixed-assets/disposals` | `/fixed-assets/disposals/` |
| Library Members | `/library/members` | `/library/members/` |
| Inventory Items | `/inventory/items` | `/inventory/items/` |
| ~~Finance Statements~~ | → `/reports/statements` | repointed, see below |

Every backend was already complete. These were screens, not features.

---

## ★ One screen deliberately not built

**Finance → Statements** now points at `/reports/statements`, the statement pack
module 26 already built, rather than at a second screen rendering the same
figures.

Two screens for one number is precisely the failure this project keeps finding
in the legacy system. `Studentfeemaster_model` holds **two implementations of
outstanding fees**, reporting `$0` and `$22,396` for the same data, and which
one a bursar saw depended on which menu item they clicked. Building a second
income statement would have been the same mistake with better formatting.

The `planned` flag mechanism is kept in `navigation.ts` — the next deferred
screen will want it — but nothing uses it, and the comment says so.

---

## What each screen is actually for

Every one carries the legacy defect it answers, in its own docstring. The ones
worth naming here:

**Guardians.** A guardian is a person, not thirty columns on a learner row.
Legacy kept `father_name`, `mother_name`, `guardian_name` and their phones,
occupations and photos **on `students`**, so a family with three children held
the same parent three times with three spellings. `learner_count` is the column
that makes the difference visible.

**Enrolment.** The hinge of the schema — fees, marks and attendance all attach
here rather than to the learner. Legacy's `student_session` did the same job
with no foreign keys behind it: **268 of 274 rows in one dump point at a deleted
learner**, carrying that learner's fees and marks with them.

**Staff Attendance.** Not a rebuild of anything — legacy's `staff_attendance`
table exists and holds nothing. It is the register payroll needs to be honest,
since unpaid leave is a deduction and a deduction has to be evidenced. Marking
is an upsert on (staff, date), so re-saving a day corrects it rather than
writing a second row.

**Report Cards.** Two things new rather than rebuilt: an exam must be *released*
before a card can be produced (legacy showed marks the moment a teacher typed
them, half-entered papers included), and an absent learner is not scored out of
the full mark, so absence does not read as nought per cent.

**Fee Structure.** The price list, and the screen legacy did not really have.
`student_fees_master.amount` is `0.00` on **all 95 live rows** — never written —
so every legacy screen re-derived the charge at read time and a price change
retrospectively altered last term's invoices. Here the structure is a price
list and the invoice is a copy of it.

**Billing Statements.** BR-BIL-004, the most consequential screen in the
rebuild. `paid` is a SUM over real allocation rows, and there is one of it.

**Bank Reconciliation.** Legacy's table is empty in every source, which follows:
reconciling needs a ledger to reconcile *to*, and legacy's `journal` and
`cashbook` are both empty against 127 real payments. The `difference` figure is
shown prominently and completion is refused unless it is zero.

**Disposals.** The gain or loss is the point, and it is the figure legacy could
not produce: its depreciation was recomputed inside each report, so book value
depended on the day you asked, and a gain measured against a moving book value
is an opinion. `accumulated_at_disposal` is snapshotted on the row.

**Inventory Items.** `on_hand` is summed from movements and has no column to
corrupt. Legacy wrote `$leftquantity = $quantity2 - $quantityuser` straight back
into `qnty_on_hand` with no guard, which is how the uniform stock in the dumps
reached **-85**.

**Library Members.** A member is a real foreign key to a learner *or* a staff
member, and the model enforces exactly one. Legacy's `book_issues` carried a
free-text name, so "who has this book" could only be answered by reading a
string somebody typed.

---

## One lint finding, fixed properly

`react-hooks/set-state-in-effect` fired on the staff register, which was seeding
its form state from the query in a `useEffect`. Rewritten so only the user's
*edits* live in state and what is already saved is derived from the query at
render — the two now cannot drift apart, and there is no effect copying one into
the other. Changing the date clears the edits.

---

## Not built, and deliberately

**No create/edit forms on the read-only screens.** Guardians, Enrolment,
Library Members, Inventory Items, Disposals and Settlements all have write
endpoints, and their write paths already exist where a school actually uses
them — a guardian is created when a learner is admitted, an enrolment when a
learner is enrolled, a disposal from the asset register. Adding a second
creation route from a list screen invites two records for one person, which is
the legacy shape this whole rebuild exists to leave behind.

**No unclear-line control on bank reconciliation.** `unclearLine` exists on the
API, but `reconciliationSummary` returns only the *uncleared* rows, so there is
nothing on the screen to unclear. Rather than ship a button that guesses,
the screen states what the cleared count is and leaves the endpoint for a screen
that can list them.
