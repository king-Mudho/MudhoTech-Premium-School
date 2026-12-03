# User acceptance testing

What a school actually checks before signing off, in the order it makes sense to
check it.

Automated tests cover many code paths, but UAT asks whether the system meets this
school's needs with its own data. See `TESTING_PROGRESS.md` for the latest
automated and browser test results and the work that remains open.

The example counts and financial differences later in this document describe a
particular historical migration assessment. They are not expected values for
every school. Replace them with this school's verified migration and accounting
reconciliation before using the checklist for acceptance.

Run it against the migrated data, not a demo. A test on invented rows proves
nothing about the school's own fees.

---

## Before you start

- The migration has been applied and `parity_report` returned **zero
  unexplained** differences.
- A backup has been taken **and drilled** (`docs/PRODUCTION.md`).
- Each tester has their own account. Nobody shares one — half of what is being
  tested is who can see what.

Have last term's fee statements and a class mark sheet to hand. The point is to
compare against paper.

---

## 1. Getting in

| # | Check | Expected |
|---|---|---|
| 1.1 | Sign in with your own account | You reach the dashboard |
| 1.2 | Sign in with a deliberately wrong password, five times | The account locks. Legacy had no lockout at all — a password could be guessed indefinitely |
| 1.3 | Sign out, then press Back | You do not see the dashboard again |
| 1.4 | A migrated staff account signs in without resetting first | Refused. Migrated accounts arrive inactive with unusable passwords, on purpose |

## 2. What you can and cannot see

The single most important section. Legacy had 47 controllers sharing one
permission code, so a teacher marking a register could reach the payroll.

| # | Who | Check | Expected |
|---|---|---|---|
| 2.1 | A **teacher** | Open the menu | No Billing, no Finance, no Payroll |
| 2.2 | A **teacher** | Type `/billing/invoices` into the address bar | Refused, not an empty list |
| 2.3 | A **cashier** | Take a payment | Works |
| 2.4 | A **cashier** | Try to write a journal entry | Refused |
| 2.5 | An **accountant** | Open the trial balance | Works |
| 2.6 | An **accountant** | Open the discipline register | Refused |
| 2.7 | An **admin** | Try to close a fiscal period | Refused — closing is an `approve` action and the admin holds read-write |
| 2.8 | An **accountant** | Close the same period | Works. That split is the point |

## 3. Learners and classes

| # | Check | Expected |
|---|---|---|
| 3.1 | Count learners against your roll | 98 — the same number the migration reported |
| 3.2 | Open three learners you know well | Names, admission numbers, dates of birth and classes are right |
| 3.3 | Find a learner with two parents on file | **One** guardian record each, not one per child. Legacy kept parents as columns on each child, so a family of three held the same person three times |
| 3.4 | Open Enrolment and filter to one class | The register matches your list |
| 3.5 | A learner who left | Shows as inactive, not deleted. Their fees and marks are still there |

## 4. Fees — the section to take slowest

Bring last term's statements. Balances **will** differ from legacy's, and the
differences are explained in `PARITY.md`. What matters is that the new figure is
the *right* one.

| # | Check | Expected |
|---|---|---|
| 4.1 | Open a statement for a learner who has paid in full | Balance **zero**. Legacy's outstanding report showed the full fee owing regardless of payment — `isset($amount_detail['amount'])` was never true |
| 4.2 | The same learner, in your legacy outstanding report | It probably says they owe everything. That is the defect, not a disagreement |
| 4.3 | A learner who has paid part | Billed, paid and balance add up |
| 4.4 | Total received against your bank | **Short by about $3,735.** 21 receipts point at a deleted invoice and are refused rather than guessed at. This is cutover item 1 |
| 4.5 | Take a $10 payment | A receipt number is issued, and it is not one already used |
| 4.6 | Open Fee Structure | Prices match your fee schedule |
| 4.7 | Change a price in Fee Structure, then reopen last term's invoice | The invoice is **unchanged**. Legacy re-derived the charge at read time, so a price change rewrote history |

## 5. Marks and reports

| # | Check | Expected |
|---|---|---|
| 5.1 | Open a class mark sheet against your paper copy | Marks match |
| 5.2 | Total results | 1,046, from 1,085 legacy rows. Two papers were each scheduled twice; 39 learners held a mark on both, counted twice in every legacy average |
| 5.3 | A report card for an **unreleased** exam | Refused. Entering a mark and releasing it are two acts |
| 5.4 | Release the exam, reopen the card | Now it prints |
| 5.5 | A learner absent for one paper | Shown as absent, not as zero, and **not** counted in their percentage |
| 5.6 | Class average against your own | Slightly **higher** than legacy's, because absences no longer drag it down |

## 6. Attendance

| # | Check | Expected |
|---|---|---|
| 6.1 | Mark a class register | Saves |
| 6.2 | Correct one name and save again | Corrected, **not** duplicated. Legacy decided insert-vs-update from a hidden form field and wrote a second row when it was stale |
| 6.3 | Mark the staff register | Saves. Legacy had no staff register at all |
| 6.4 | With notifications on, mark a learner absent | Their guardian is notified once. Correcting a different name does not notify them again |

## 7. Finance

| # | Check | Expected |
|---|---|---|
| 7.1 | Open the trial balance | It **balances**. Legacy's took `max($debit, $credit)` per row, so it always balanced and proved nothing |
| 7.2 | Take a payment, reopen the trial balance | It still balances |
| 7.3 | Open the balance sheet | Assets equal liabilities plus equity, and the page says so |
| 7.4 | Open the income statement for last term | Figures are recognisable |
| 7.5 | Close the period, then try to take a payment dated inside it | Refused, **and no receipt is left behind** |
| 7.6 | Reopen the period, take the same payment | Works |

## 8. Everything else, briefly

| # | Check |
|---|---|
| 8.1 | Every menu item opens. Nothing says "coming soon" |
| 8.2 | Each report exports to CSV and opens in a spreadsheet |
| 8.3 | Search works on learners, invoices and staff |
| 8.4 | A long list pages, and page 2 is not page 1 |
| 8.5 | The public website shows published pages and **not** drafts |
| 8.6 | The public contact form reaches the moderation queue, not the Front Office directly |

## 9. The things that should go wrong

A system that never refuses anything has not been tested.

| # | Try | Expected |
|---|---|---|
| 9.1 | A payment of 0, or a negative one | Refused |
| 9.2 | A mark above the paper's total | Refused. Legacy accepted 150/100 and every percentage from it was wrong |
| 9.3 | Two learners with the same admission number | Refused |
| 9.4 | A register dated tomorrow | Refused |
| 9.5 | Delete a learner who has paid fees | Refused, or archived — never silently removed with their money |

---

## Signing off

Sign-off is not "everything passed". It is:

1. every check above has been **run by a named person on a named date**;
2. every failure is either fixed or written down with a decision beside it;
3. the seven cutover items in `PRODUCTION.md` are done — in particular the
   $3,735 of unattributable receipts and the opening ledger balance, which
   nobody but the school can resolve;
4. a backup has been taken **and drilled** on the day of cutover.

| Section | Tester | Date | Result | Notes |
|---|---|---|---|---|
| 1 Getting in | | | | |
| 2 Permissions | | | | |
| 3 Learners | | | | |
| 4 Fees | | | | |
| 5 Marks | | | | |
| 6 Attendance | | | | |
| 7 Finance | | | | |
| 8 Everything else | | | | |
| 9 Refusals | | | | |
