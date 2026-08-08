# API Conventions

**Every module built from `03_MODULE_BUILD_PROTOCOL.md` follows this document.**
It exists so these decisions are made once, not re-litigated per module.

Interactive schema: `http://127.0.0.1:8000/api/docs/` · raw OpenAPI: `/api/schema/`

---

## 1. Versioning & URLs

```
/api/v1/<resource>/            list, create
/api/v1/<resource>/{id}/       retrieve, update, partial update, destroy
/api/v1/<resource>/{id}/<verb>/  custom action, e.g. set-current, approve
```

- Resources are **plural, lowercase, hyphenated**: `academic-terms`, `grade-scales`.
- Custom actions are **hyphenated verbs**: `set-current`, not `setCurrent`.
- Version prefix is mandatory. Breaking changes mean `/api/v2/`, never a silent change.

## 2. Authentication

Session cookie (`mudhotech_session`), same as Django's, issued at login.

| Step | Call |
|---|---|
| 1. Obtain CSRF cookie | `GET /api/v1/auth/csrf/` |
| 2. Log in | `POST /api/v1/auth/login/` with `X-CSRFToken` header |
| 3. Identity + permissions | `GET /api/v1/auth/me/` |
| 4. Log out | `POST /api/v1/auth/logout/` |

- All requests send `credentials: "include"`.
- **Unsafe methods (POST/PUT/PATCH/DELETE) must send `X-CSRFToken`.** The client
  handles this automatically (`src/services/client.ts`).
- CSRF is **enabled**. The legacy system shipped `csrf_protection = FALSE` while
  rendering tokens on 482 forms that were never validated.

## 3. Status codes

**Real status codes, always.** The legacy system returned `200` for everything —
including permission denials and validation failures — which is why a `fetch()`
client could not tell success from failure.

| Code | Meaning |
|---|---|
| 200 | OK |
| 201 | Created |
| 202 | Accepted (async / deliberately non-committal, e.g. password reset request) |
| 204 | No content (successful delete, logout, password change) |
| 400 | Validation error |
| 401 | Not authenticated / bad credentials |
| 403 | Authenticated but not permitted |
| 404 | Not found |
| 409 | Conflict (e.g. deleting a protected system role) |
| 423 | Account locked |
| 429 | Throttled |
| 500 | Server error |

**A permission failure is `403` with a JSON body — never a redirect to HTML.**

## 4. Error envelope

Exactly one shape, everywhere:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Validation failed.",
    "details": { "start_date": ["Term dates overlap another term in this year."] }
  }
}
```

- `code` — stable, machine-readable. Clients branch on this, not on `message`.
- `message` — one human-readable sentence.
- `details` — present only for field-level validation; `{field: [messages]}`.
- **Messages are plain strings.** Never HTML. The legacy system returned
  `form_error()` output like `<p>The Amount field is required.</p>` inside JSON.

Known codes: `validation_error`, `not_authenticated`, `invalid_credentials`,
`permission_denied`, `not_found`, `method_not_allowed`, `conflict`, `throttled`,
`account_locked`, `account_disabled`, `invalid_token`, `protected_role`,
`server_error`.

Implementation: `apps/core/exceptions.py`. Do not hand-roll error responses —
use `build_error()` or raise a DRF exception.

## 5. Pagination

**Every list endpoint is paginated server-side.** Not optional. The legacy system
had zero server-side pagination across 191 client-side DataTables and shipped
whole datasets to the browser.

```json
{
  "count": 137,
  "page": 2,
  "page_size": 25,
  "total_pages": 6,
  "next": "http://.../?page=3",
  "previous": "http://.../?page=1",
  "results": [ ... ]
}
```

- Default page size 25, `?page_size=` up to 200.
- Implementation: `apps.core.pagination.DefaultPagination`.

## 6. Filtering, search, ordering

| Concern | Parameter | Declared by |
|---|---|---|
| Field filter | `?year=3&is_current=true` | `filterset_fields` |
| Text search | `?search=term` | `search_fields` |
| Ordering | `?ordering=-start_date` | `ordering_fields` |

If the legacy screen had a filter, the new endpoint must support it.

## 7. Permissions

```python
class InvoiceViewSet(ModelViewSet):
    permission_classes = [HasModulePermission]
    permission_module = "billing.invoice"
    permission_action_map = {"approve": "approve"}   # only where needed
```

- Actions: `view`, `add`, `change`, `delete`, `approve`.
- Method mapping: GET→`view`, POST→`add`, PUT/PATCH→`change`, DELETE→`delete`.
- **Every module owns its codenames.** Never borrow another module's permission —
  in MKS, 47 controllers (the whole finance suite, plus medical records) gated on
  the Academics `class` permission, which locked Cashiers out of the Cash Book and
  exposed health data to anyone who could view a class.
- **A view without `permission_module` fails closed.** That is deliberate.
- Superuser is the `is_superuser` flag or a role with `is_superuser_role=True` —
  never a comparison against a role *name*.

## 8. Money

- Stored as `NUMERIC(18,4)` via `apps.core.fields.MoneyField`.
- Serialised as a **JSON string**: `"1250.0000"`, never a JSON number.
- The frontend **never computes** a financial figure — it formats and displays.
- Legacy stored money as `int(11)` (payroll — no cents), `float` (fees), and
  `varchar` (general ledger, cash book, journals, assets, invoices, POS).

## 9. Dates & times

- Dates: `YYYY-MM-DD`. Timestamps: ISO 8601 with timezone.
- `USE_TZ = True`; stored UTC, rendered in the school's timezone.
- Display formatting is a frontend concern driven by `School.date_format`.

## 10. Audit fields

Read-only in every serializer, set by the view:

```python
def perform_create(self, serializer):
    serializer.save(created_by=self.request.user, updated_by=self.request.user)
```

`created_at`, `updated_at`, `created_by`, `updated_by` come from
`apps.core.models.AuditedModel`. Financial and other consequential records extend
`SoftDeleteModel` and are **never hard-deleted**.

## 11. Business logic lives in services

```
apps/<module>/services/<name>_service.py
```

Views orchestrate; services decide. Financial services use `Decimal`,
`transaction.atomic()`, and an audit trail.

**This is the rule the legacy system broke worst**: 203 of 767 view files ran
their own SQL, and the trial balance, income statement and bank reconciliation
existed *only* as view code.

## 12. Document numbering

Never derive a document number from a row count:

```python
from apps.schoolsettings.services import numbering_service
receipt_no = numbering_service.allocate("fee_receipt")   # row-locked, monotonic
```

MKS used `"REC" + sprintf('%04s', COUNT(*) + 1)`, so deleting any deposit row made
the next receipt collide with an existing one. Always pair this with a unique
constraint on the stored number.

## 13. Throttling

Scoped rates on sensitive endpoints (`login`: 10/min, `password_reset`: 5/hour).
Declare via `throttle_scope`. Add a scope for any endpoint that is expensive or
attackable.

## 14. Documentation

Every endpoint carries `@extend_schema` with at minimum a `summary`. The OpenAPI
schema must generate with **zero errors** before a module is marked DONE.

## 15. Checklist for a new endpoint

- [ ] Under `/api/v1/`, plural resource name
- [ ] `permission_module` declared; actions mapped if non-standard
- [ ] Paginated if it returns a list
- [ ] Filter / search / ordering matching the legacy screen's capability
- [ ] Money as `MoneyField`, serialised as a string
- [ ] Audit fields populated, read-only in the serializer
- [ ] Business logic in `services/`, not the view
- [ ] `@extend_schema` summary present
- [ ] Errors go through the shared envelope
- [ ] API test covering happy path, validation, and **each role** in the matrix
