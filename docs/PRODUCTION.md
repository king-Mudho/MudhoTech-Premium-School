# Production readiness

**Deployment status: not yet approved for live use (20 November 2026).** The
checks below describe components and previous synthetic test results, not a
production sign-off. Role-by-role browser acceptance, payment-provider sandbox
testing, school financial reconciliation, recovery exercises and other work in
[Outstanding work](OUTSTANDING_WORK.md) remain open. Download Center files
currently use the general media root: verify that the web server cannot serve
them directly and complete a checked private-storage migration before treating
their application permissions as sufficient. Do not enable live payment
processing until provider and school acceptance are complete.

`infra/`, `backend/requirements.txt`, `manage.py backup`, `manage.py restore_drill`.

---

## Where it stands

| | |
|---|---|
| `manage.py check --deploy` | No issues reported with synthetic configuration; real deployment remains unverified |
| Backup | `manage.py backup`, with a manifest |
| Restore | `manage.py restore_drill`, **run for real** — see below |
| Dependency manifest | `requirements.txt` / `requirements-dev.txt`, pinned |
| Images | `Dockerfile.backend`, `Dockerfile.frontend`, both non-root |
| Stack | `docker-compose.prod.yml` — api, worker, beat, frontend, postgres, redis |
| Secrets | `.env.production`, git-ignored, no defaults anywhere |

Django's deployment checks with a synthetic configuration reported no security
warnings for SSL redirect, HSTS, cookies and related settings. The 20 November
2026 run reported no issues after resolving the API-schema warnings. Those
checks do not verify the actual deployment environment, reverse proxy, data,
payment setup or end-to-end behavior.

---

## ★ Backup, and the part that makes it real

An untested backup is not a backup. That is not a slogan on this project — it
is what the source repository shows. It contains **nine** backup files
accumulated over four years, two of them tracked in git, and **not one of them
is the production database**. Somebody was taking backups the whole time. Nobody
ever restored one and looked.

So the tooling does two things, and the second is the one that matters.

```bash
# Take one, prune to a fortnight, and prove it restores — in one command.
python manage.py backup --to /backups --keep 14 --verify-into mudhotech_restore_drill

# Or drill the newest existing backup, on a schedule, whether or not anyone looks.
python manage.py restore_drill --from /backups --into mudhotech_restore_drill
```

`backup` writes a `pg_dump` custom-format archive, a `tar.gz` of the media tree,
and a **manifest** beside them holding the archive's SHA-256, control row counts
for eleven tables, the money totals, and the migration head.
New backups export a read-only PostgreSQL snapshot and use it for both `pg_dump`
and the database counts, financial totals and migration head. Concurrent
commits therefore do not cause those manifest values to describe a later
database state than the dump. This uses PostgreSQL's
[snapshot synchronization](https://www.postgresql.org/docs/16/functions-admin.html)
and [`pg_dump --snapshot`](https://www.postgresql.org/docs/16/app-pgdump.html).
Media is archived separately and is not captured atomically with the database;
use a coordinated maintenance window when that consistency is required. Older
backups without `database_snapshot_consistent: true` did not use this mechanism.
The media archive can contain `media`, `private_homework_submissions`, and
`private_admission_documents`. Their source locations are `MEDIA_ROOT`,
`PRIVATE_HOMEWORK_ROOT`, and `PRIVATE_ADMISSION_ROOT`, respectively. Restore
each to its configured location, never to a public document root. Checking the
archive checksum does not restore these files; a full recovery procedure and
an authorised school-data drill remain outstanding.

For an isolated media recovery drill, stage a backup's files beside, not inside,
the configured live roots. The destination must be a new directory whose
parent already exists:

```bash
python manage.py stage_media_restore --manifest /backups/example.manifest.json --into /secure-drills/example
```

The command verifies the media archive checksum, limits unpacked size and
member count, refuses links and unsafe paths, and never overwrites an existing
destination. It does not restore the database, change the configured storage
roots, or copy staged files into production. A failed write can leave a partial
staging directory; inspect it and use a new destination for a retry. Staging
can contain sensitive data and must be accessible only to authorised operators.
The checksum detects a mismatch against the supplied manifest; it does not
authenticate the manifest or prove that a backup came from a trusted source.
The default unpacked-size limit is 10 GiB; operators can select a suitable
positive limit with `--max-bytes`. Review counts, contents and permissions and
exercise authorised downloads before any separately approved live recovery.

The production Compose configuration mounts a shared `private_uploads` volume
at `/home/school/.mudhotech`, the default parent of both private roots. The API,
worker and scheduler use the same mount. If either private root is overridden,
its configured path must also be backed by an appropriate persistent shared
mount. Do not assume the default volume covers an override.

`backend/.dockerignore` excludes local environment files, virtual environments,
database dumps and uploaded-file directories from the backend build context.
Do not copy school data or credentials into other build-context locations.
`frontend/.dockerignore` excludes local environment files, `node_modules` and
Next.js build artifacts; the image uses a clean container-side install and the
explicit `NEXT_PUBLIC_API_BASE_URL` build argument.

**Existing deployments:** mounting a new volume hides any files already stored
at that path in a container's writable layer. Before replacing a container or
enabling this mount, stop writes in an authorised maintenance window, inventory
referenced files and existing paths, copy them to the new volume, compare file
counts and checksums, verify authorised downloads and retain the original for
rollback. Do not switch until verified. This repository change does not migrate
or delete any existing deployment files.

`restore_drill` creates a new scratch database, restores into it, and compares:

The scratch name must contain only letters, digits and underscores and must not
already exist. The drill refuses an existing target instead of deleting it.
If the matching PostgreSQL client is not on PATH, set `POSTGRES_CLIENT_BIN` to
the directory containing its executables. The client and server major versions
must match. The local development installation has a PostgreSQL 16 client
configured; production deployments must configure their own matching tools.
When a manifest names a media archive, the drill also checks that it exists
beside the database archive and matches the recorded checksum. This is an
integrity check, not a test that the uploaded files have been restored in place.

* every control row count against the manifest;
* total payments, total invoiced, ledger debit and ledger credit;
* **that the restored ledger still balances** — a restore that loses one side of
  a journal keeps every row count and still ruins the accounts.

It then writes `verified: true` back into the manifest, so a later reader can
tell a restore point from a file without re-running anything.

### It has been run

Against PostgreSQL 18 with matching client tools: a seeded school with a
$4,321.50 payment, dumped to a 1 MB archive, restored into a scratch database —
counts, money and the ledger identity all matched. Then the manifest was
tampered with and it failed correctly:

```
FINDING payments: manifest says 999.0000, restored has 4321.5000
```

A drill that cannot fail is decoration.

### ★ What the drill found on its first real run

**`pg_dump` 18 writes `SET transaction_timeout = 0;` into its archive.
PostgreSQL 16 does not know that parameter.** `pg_restore` reports
`errors ignored on restore: 1` — a *warning*, at restore time, on the night
somebody needs the data. The archive is not obviously broken. It restores
almost completely. That is the worst kind of backup there is.

`manage.py backup` now refuses to run when the client and server major versions
differ, with a message saying what to do about it. The mismatch costs nothing at
backup time and everything at restore time, so it is caught at backup time.

`Dockerfile.backend` takes `PG_MAJOR` as a build argument and installs the
matching `postgresql-client-N`. **Keep it in step with the postgres image in
`docker-compose.prod.yml`.**

### What the drill does not do

**Copy the backup off the host.** A `/backups` volume beside the database
survives `docker compose down` and nothing else — not a failed disk, not a
deleted VM, not ransomware. Copying to object storage or another machine is a
deployment decision with a cost, so it is named here rather than assumed:

- copy each archive *and its manifest* — the manifest is what makes the copy
  verifiable;
- run `restore_drill` against **the copy**, not the original;
- encrypt at rest. A backup holds every learner's date of birth and every
  payment. The archive is written `0600`, which is owner-only on Linux and a
  no-op on Windows.

---

## Running the stack

```bash
cp .env.production.example .env.production      # then fill it in
docker compose -f infra/docker-compose.prod.yml up -d --build

docker compose -f infra/docker-compose.prod.yml exec api \
    python manage.py migrate
docker compose -f infra/docker-compose.prod.yml exec api \
    python manage.py seed_foundation
docker compose -f infra/docker-compose.prod.yml exec api \
    python manage.py seed_chart_of_accounts
docker compose -f infra/docker-compose.prod.yml exec api \
    python manage.py createsuperuser
```

Six services: `postgres`, `redis`, `api` (gunicorn), `worker` and `beat`
(Celery), `frontend` (Next.js). The worker and beat run the **same image** as
the API, differing only in command — one image means a task cannot start failing
on a code path nobody deployed.

Deliberate choices worth knowing about:

- **No published database port.** Postgres is reachable on the compose network
  and nowhere else.
- **`api` and `frontend` bind to `127.0.0.1`.** A reverse proxy terminates TLS
  in front of them; `SECURE_PROXY_SSL_HEADER` is already set for it.
- **No default passwords.** Compose uses `${VAR:?message}`, so the stack refuses
  to start rather than coming up with a password somebody will forget to change.
- **Both images run as a non-root user.**

---

## Cutover

In order. Steps 1 and 2 need a person, not a script.

| # | Step | Who |
|---|---|---|
| 1 | **Resolve the 21 orphan deposits — $3,735.** One dollar in six of everything the school has taken points at a deleted invoice. It is on nobody's report in either system | The school, from its own records |
| 2 | **Enter the opening ledger balance.** Legacy posted nothing — 50 accounts, 127 payments, `journal` = 0 — so there is no history to migrate. One dated journal, agreed against bank statements | The accountant |
| 3 | Confirm the current academic year and term; split the synthetic *Full Year (migrated)* term if real terms are wanted | The school |
| 4 | Grant permissions to the ten migrated roles. None were copied — the legacy catalogue borrows codes across 47 controllers | The administrator |
| 5 | Rename the two reconstructed exams (*"Deleted exam N (recovered)"*) | The school |
| 6 | Password reset for all 11 staff accounts. They arrive inactive with unusable passwords | Each person |
| 7 | Destroy the dumps — including the two **other schools'** backups in the legacy repository, which hold 1,613 plaintext passwords | Whoever owns that repository |

Before any of it: `manage.py migrate_legacy --dump live.sql` (a dry run),
`--apply`, then `manage.py parity_report --dump live.sql`. Parity must come back
with **zero unexplained** differences. It did on 2026-09-08: 94 match, 16
explained, 0 unexplained.

### Rolling back

The migration is one transaction, so a failed run leaves nothing behind. After a
successful one, rolling back means restoring the pre-migration backup — which is
why step zero is taking one and **drilling it**:

```bash
python manage.py backup --to /backups --verify-into mudhotech_restore_drill
```

A backup taken and not drilled is not a rollback plan.

---

## Still not done

**Off-host backup copies and encryption at rest.** Named above; both are
deployment decisions with a cost, and neither can be made from inside the
repository.

**Hosted CI acceptance.** `.github/workflows/ci.yml` defines backend and frontend
checks on pushes and pull requests using an isolated test database. The workflow
has not yet been published or verified on the repository's hosted runner; review
its first run before relying on it. It performs no production deployment.

**Log aggregation and alerting.** `/api/v1/health/` reports the database and
cache, and compose health-checks it, but nothing pages anybody. A restore drill
that fails at 3am with nobody watching is a drill that did not happen.

**A rendered-output baseline for fee statements and receipts.** See
`BASELINE.md` — worth less than it first appears, because the live ledger is
empty and thirteen legacy report screens render the balance sheet whatever their
title, but the fee statement and receipt for a handful of the 127 real payments
are what a school will compare by eye on day one.
