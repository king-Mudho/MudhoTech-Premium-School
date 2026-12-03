# Handover — incomplete development checkpoint

Updated 18 November 2026. This is a handover of the current work, not a
production release or assertion that every master-prompt requirement is done.

- Start with [the master completion tracker](MASTER_COMPLETION_TRACKER.md),
  [the full outstanding-work list](../OUTSTANDING_WORK.md), and the
  [implementation report](FINAL_IMPLEMENTATION_REPORT.md).
- Check [test evidence](TEST_RESULTS.md), the [role test matrix](../ROLE_TEST_MATRIX.md),
  the [security audit](SECURITY_AUDIT.md), and the
  [database audit](DATABASE_AUDIT.md) before continuing.
- Draft updates require `expected_revision` after migration `learners.0008`;
  individual consent decisions require their ID and revision after `learners.0009`.
  Marks and learner-level
  performance reports have new assignment restrictions. Review existing client
  integrations, school role grants and assignments before deployment.
- The Paynow/EcoCash checkout and settlement remain disabled by default.
  Provider sandbox verification, financial controls and school acceptance are
  required before enabling them. See [Paynow integration](../PAYNOW_INTEGRATION.md).
- Receipt instance deletion uses the dependency check; bulk and hard deletion
  are disabled. Migration `billing.0009` records the manager change. Direct SQL,
  queryset updates and financial correction workflows still require review and
  must not be used as an unapproved workaround.
- Receipt Exceptions is a read-only screen for selected historical anomalies.
  It requires billing-report and journal-view access and does not replace
  accountant reconciliation. Browser and physical print acceptance remain open.
- Allocation service changes now produce events; the receipt interface can
  change or reverse an allocation with a reason and current revision. The
  read-only Allocation History page covers service events after deployment.
  Migrations `billing.0010`–`0012` have only been applied in test databases.
  This is not a refund, ledger reversal or maker-checker approval workflow.
- Browser acceptance, print and physical printer review, authorized production
  deployment, and a real backup and private-file recovery drill remain open.
  See [external dependencies](EXTERNAL_DEPENDENCIES.md).

No production deployment, live payment, real refund, real notification, or
real-school data modification was performed in this checkpoint. The latest
standard-database run after the revision migrations had 2,752 passes, 1 failure
and 9 skips after an unexpected connection closure. The latest isolated full
regression passed 2,784 tests without skips after the allocation-history changes.
The original connection problem, browser
and school acceptance remain open.
