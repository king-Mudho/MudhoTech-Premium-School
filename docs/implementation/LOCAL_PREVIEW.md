# Local preview status

Updated 19 November 2026. This preview is separate from the existing school
database and starts with no school records. Its PostgreSQL and Redis containers
are `mudhotech-local-preview-postgres` and `mudhotech-local-preview-redis`,
bound to loopback ports 55433 and 56379. PostgreSQL uses the persistent Docker
volume `mudhotech-local-preview-db`.

The preview profile is `config.settings.local_preview`. It forces the isolated
database and Redis addresses, uses storage under the absolute
`MUDHOTECH_PREVIEW_ROOT`, rejects overlap with the workspace, XAMPP web root
and configured school storage, disables Paynow and external AI, and uses in-memory email. The
current preview root is the user's local application-data directory under
`MudhoTech/local-preview`; the preview administrator credentials are in
`preview-login.txt` there. Treat that file as a password and do not commit it.

The schema and foundation roles were initialized in the preview database. An
in-process check returned HTTP 200 for CSRF, preview login and the authenticated
session. This is not a browser test and does not mean the web application is
running.

Automatic approval review rejected launching the backend and frontend processes
with the reason "blocked by policy". The intended ports 8001 and 3000 therefore
are not listening. Resolve the host policy or start the application through an
authorized local workflow; do not assume it is available until its health and
login are checked over HTTP.
