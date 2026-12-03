# Database audit — selected controls

Checkpoint: 18 November 2026. This is not a complete schema audit or an audit
of actual school records. The application uses Django migrations and PostgreSQL.
No real-school data correction or production migration was performed.

| Area | Observed control | Remaining work |
|---|---|---|
| Admission contacts and consent | The schema has unique application/contact-priority and application/consent-kind constraints. The API locks the application and uses application and consent revisions. | Direct database writes can bypass revision increments. Document policy and retention remain open. |
| Examinations | Results have database constraints; report-card services now reject mismatched exam and enrolment years. | Review all historical data and published-result correction/snapshot policy. School assignments and roles require acceptance. |
| Online payments | Payment attempts have unique request identifiers and status/amount checks. Provider functionality remains disabled by default. | Sandbox verification, accounting reconciliation, reversals and real-data review are not complete. |
| Backups | Synthetic database and media staging tests exist, and backup control counts share a database snapshot with the dump. | Database and media are archived separately; a complete authorized real-data restore and application recovery drill has not been demonstrated. |
| Migrations | Django's migration dry-run passed at this checkpoint; the checkout and new admission revision migrations were applied to isolated test databases only. | Review and apply migrations through an authorized deployment and verified backup procedure. |

For commands and test outcomes see [test results](TEST_RESULTS.md). Review the
remaining data and integrity work in [outstanding work](../OUTSTANDING_WORK.md).
