# External dependencies and acceptance

| Dependency | Work in place | Owner / remaining action | Validation afterward |
|---|---|---|---|
| Admission and direct-enrolment policy | Applications and legacy enrolment exist | School leadership approves policy and exceptions; security-control changes require authorisation | Permission and backward-compatibility journeys |
| Consent text, document rules, retention | Versioned decisions and private documents exist | School supplies approved documents, applicability and retention rules | Record, withdraw, verify and audit with synthetic records and school acceptance |
| Paynow merchant and sandbox | Disabled provider primitives and synthetic tests exist | Merchant administrator provides authorised configuration through secrets management and confirms currency | Provider sandbox scenarios, reconciliation and accountant acceptance |
| Live payments and refunds | Not enabled | School and provider authorise only after financial acceptance | Controlled production approval and monitoring; no live operations during development |
| Email | SMTP configuration and reset logic exist; a synthetic reset journey passed with local Mailpit | Mail administrator provides approved test and production services | Approved service delivery, browser acceptance and production deliverability |
| Existing deployment private files | Shared volume configured in repository | Deployment owner inventories and authorises maintenance and safe copy; preserve originals | Counts, checksums, downloads, rollback and backup drill before switch |
| School backup and records | Synthetic tests exist | School authorises appropriate isolated drill and provides approved data | Restore, private-file access and financial reconciliation |
| Role grants and users | Seeded role tests exist | School administrator approves actual grants and assignments | Role-specific acceptance and cross-user denial |
| Physical printing | Print layouts exist | School provides representative printer and media | Preview, dimensions, pagination and paper sign-off |
| AI provider | Built-in guide works without provider | Organisation approves account, configuration and data-handling | Provider-enabled synthetic tests and school acceptance |
| Production deployment | Repository configuration only | Deployment owner approves readiness and rollout | Staged deployment, monitoring and rollback checks |

The isolated nurse frontend launch was rejected by automatic approval review
with the stated reason "blocked by policy". Do not bypass this restriction; the
associated browser journey remains unverified.
