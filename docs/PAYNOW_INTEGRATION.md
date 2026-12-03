# Paynow and EcoCash integration: work in progress

The intended provider is Paynow Zimbabwe, including EcoCash mobile payments.
Online payments are not enabled. A disabled-by-default guardian checkout is
implemented in development, but no gateway account, provider sandbox acceptance
or live integration has been verified. A callback receiver exists but is disabled
and has only synthetic test coverage. Do not collect gateway secrets in
chat or place them in frontend variables or source control.

The isolated response verifier in `apps/billing/services/paynow_verification.py`
checks ordered response signatures, the expected merchant reference and an exact
decimal amount. Durable attempt and reconciliation primitives can record a signed,
matching paid status and post one unallocated credit through the existing payment
service. The attempt is locked during posting, provider references are unique,
and a confirmed attempt can be retried if posting fails. The receiver can post
an unallocated receipt when a separate settlement switch is explicitly enabled;
both switches are off by default. The guardian checkout now invokes the
transport only when all explicit switches and configuration are present.
These paths have only been tested using synthetic responses. Successful
posting creates an unallocated credit; a separate
allocation and reconciliation workflow is still required.

The response verifier preserves the supplied integration key's case, as in
Paynow's [hash-generation instructions](https://developers.paynow.co.zw/docs/paynow/generating_hash/).
Its tests use synthetic responses, including a mixed-case key; provider sandbox
interoperability has not yet been established.

Offline Express Checkout protocol helpers now prepare an exactly signed EcoCash
form with a 32-character merchant trace derived from the durable attempt UUID.
They reject fractional cents and floats, verify successful initiation signatures,
and restrict polling URLs to the documented HTTPS Paynow host and path. A bounded
transport can send an initiation, poll or trace an existing attempt; it refuses
redirects, limits response size and time, and does not automatically retry an
uncertain initiation. Mocked tests include Paynow's published hash vector,
tampered responses, hostile URLs, timeouts and trace recovery. The URL restrictions
are deliberately narrow and need provider sandbox testing. The development
checkout connects these functions, but no provider account has been connected. Paynow's documentation
describes [Express Checkout](https://developers.paynow.co.zw/docs/paynow/express_checkout_transactions/),
[polling and merchant trace](https://developers.paynow.co.zw/docs/paynow/polling_status/)
and [test-mode mobile numbers](https://developers.paynow.co.zw/docs/paynow/test_mode/).
An uncertain initiation must remain recoverable under the original attempt and
merchant trace. A trace error is not proof that no transaction exists, and the
current code does not automatically retry or resolve an ambiguous outcome.

The attempt record now also tracks whether initiation is ready, sending,
awaiting payment or uncertain. The send marker is committed before contacting
the provider, a second start is refused, and an interrupted send can be flagged
for tracing. Internal recovery can save a verified poll URL and confirm a signed
matching paid status; it does not issue a receipt or allocate money. Mocked and
database tests cover concurrent starts, timeouts, trace recovery, bad signatures
and repeated confirmation. The additive migration was applied to the local
database. The new checkout migration has only been exercised in the isolated test
database. Verifying the merchant currency, full reconciliation, refunds, provider
sandbox tests and browser acceptance remain open.
The callback parser matches a single merchant reference to a started attempt and
verifies its signed status before confirmation. A receiver is available at
`/api/v1/billing/paynow/callback/`, but is disabled by default; its server-only
configuration requires `PAYNOW_CALLBACK_ENABLED` and `PAYNOW_INTEGRATION_KEY`.
Optional receipt posting additionally requires `PAYNOW_SETTLEMENT_ENABLED` and
`PAYNOW_MERCHANT_CURRENCY`. Before posting, the receiver independently polls the
validated Paynow URL and requires a matching signed paid status and provider
reference. Posting creates an unallocated credit, not an invoice allocation.
Synthetic HTTP tests cover disabled configuration, duplicate callbacks,
unstarted attempts, tampering, amount mismatch and oversized requests. The
checkout is disabled by default. Do not enable these switches until merchant
currency, staff reconciliation and provider sandbox checks are complete.

New attempts now snapshot an explicitly supplied merchant currency. Creating,
starting and posting an attempt require this to match both the active base
currency and the school setting. Missing or mismatched currency and fractional
cents are rejected; a database lock serializes these operations with base-currency
changes. Existing attempts without a currency cannot be posted automatically.
The local database has the additive currency migration. This check depends on an
operator correctly configuring the Paynow merchant currency; Paynow's signed
status does not itself establish that currency. The provider account still needs
to be checked before enabling checkout or settlement.

Verified disputed, refunded, reversed and chargeback statuses set a durable
review flag and are listed under Billing > Online Payment Review for users with
payment-view permission. Duplicate identical notifications are recorded once.
They stop automatic settlement but do not reverse an existing receipt or resolve
the case. A complete reversal, resolution workflow and provider sandbox tests
are still required before enabling online payments.

Before enabling payments, verify guardian access, the server-side Paynow client,
currency rules and callback recovery in the authorised sandbox. Complete staff
resolution, allocation and reconciliation for payments that arrive after balances change. Verify callback and poll details with
Paynow's sandbox and integration documentation. Keep the feature disabled until
end-to-end sandbox tests and school financial acceptance are complete.
The current primitives also do not reconcile a later dispute or refund; any
eventual integration needs an auditable reversal or adjustment process for
those statuses before it is enabled.

Provider references: https://github.com/paynow/Paynow-Python-SDK and
https://github.com/paynow/Paynow-NodeJS-SDK. The Python SDK source currently
converts money to float and its polling method does not verify the response hash;
the application must not treat the SDK's status alone as proof of payment.

The existing finance review queue also shows pending attempts whose initiation
outcome is unknown or whose sending state has exceeded the conservative
two-minute threshold. It warns staff to investigate the original reference
before requesting another payment. The queue is read-only: it does not trace,
retry, settle, resolve, or prove that an uncertain transaction failed. Synthetic
API and permission tests passed; provider sandbox and browser acceptance remain.

## Development checkout and operational limits

The guardian portal can display a disabled-by-default EcoCash checkout. The
server requires a linked active guardian and learner, all three enable switches,
merchant configuration and matching school currency. It validates exact decimal
amounts against the balance after unallocated credit, stores a keyed fingerprint
instead of phone or email, and uses a guardian-scoped request UUID to prevent a
repeat send. An unresolved attempt blocks a new one; staff must investigate it.
A timeout is not evidence of failure. A database status refresh does not poll
the provider. Successful posting creates unallocated credit, not an invoice
allocation. Outstanding ready, sending and unknown attempts appear in the
read-only review queue after the applicable delay, but no staff resolution action
is implemented yet. The balance can change while a provider transaction is in
flight; reconciliation remains essential. Rotating the Django secret can prevent
a retry of an older request and will require staff review.

`PAYNOW_CHECKOUT_ENABLED`, `PAYNOW_CALLBACK_ENABLED` and
`PAYNOW_SETTLEMENT_ENABLED` default to false. The integration ID, key, merchant
currency, result URL and return URL are server-only. These are configuration
switches, not proof that the merchant account is in test mode. **Do not enable
them for a real account until the school and provider have approved the sandbox
and financial workflow.** Migration `billing.0008` was generated and tested in
an isolated test database only; it has not been applied to the running or
production database. Apply it only through an authorized deployment process.
The frontend and backend must be deployed together; browser and provider
sandbox acceptance have not been performed.
