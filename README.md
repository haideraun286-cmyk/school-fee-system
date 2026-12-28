# School Fee & Attendance System

A Django web app for **Al-Haider Educational World**. Students carry an ID card with a barcode. At the school gate a staff member scans it, and the screen shows the student's photo, name, class and **fee status**. Attendance is recorded, and an SMS goes to the parent. A cashier panel lets the office update fee status (Paid / Unpaid / Deferred).

## Features

- **Gate screen** (`/students/`): scan a barcode with a USB scanner (it types the student ID and presses Enter). Shows photo, name, class, fee status and amount due.
- **Attendance**: marked once per student per day. Report at `/students/attendance/` with a tab per class and totals.
- **SMS to parents** through [SMSGate](https://sms-gate.app), using an Android phone as the gateway.
- **Cashier panel** (`/students/cashier/`): look up a student, see all details, then update fee status (Paid / Unpaid / Deferred until a date).
- **Admin panel** (`/students/admin-panel/`): add, search and delete students, generate ID cards.
- **ID cards**: dynamic data (name, class, ID, photo, barcode) is drawn onto `static/template.png` with Pillow. Single card or a ZIP of all cards.
- **Bulk tools**: Excel student upload, ZIP photo upload (files named by student ID).
- **Monthly fees**: amounts come from `FEE_STRUCTURE` in settings; unpaid balances carry forward month by month.
- **Roles**: `Admin` and `Cashier` groups. Staff with the `must_change_password` flag are forced to change their password on first login.

## Tech stack

Python 3.13, Django 6.0, PostgreSQL 16, psycopg 3, Pillow, openpyxl, python-barcode, requests, Docker (optional).

## Project layout

```
schoolsystem/         Django project (settings.py, root urls.py)
students/             The main app
  models.py           Student, Fee, Attendance, FeeRecord, UserProfile
  views.py            Gate, scan, cashier, reports, uploads, auth, ID cards
  urls.py             All routes (mounted under /students/)
  sms_service.py      send_sms() -> SMSGate cloud API
  templates/          HTML pages
generate_ids.py       Pillow ID-card + barcode generator (also used by views)
generate_qr.py        Standalone QR helper script
assign_photos.py      Standalone script: assigns photos from bulk_photos/
static/               template.png (ID card background), fonts/
dockerfile            Image for the web app
docker-compose.yml    Postgres + web app
.env.example          Template for your private .env
```

## Setup

You need a PostgreSQL database in both options. The app **requires** the `POSTGRES_*` variables and will refuse to start without them.

First, in both cases:

```bash
cp .env.example .env      # Windows: copy .env.example .env
# then edit .env: set SECRET_KEY, POSTGRES_PASSWORD, SMS_LOGIN, SMS_PASSWORD
```

### Option A: Docker (easiest, includes Postgres)

```bash
docker compose up --build
```

This starts Postgres, runs migrations, and serves the app at <http://localhost:8000/students/>. Data lives in the `pgdata` Docker volume and survives restarts.

Create the first admin account:

```bash
docker compose exec web python manage.py createsuperuser
```

### Option B: Run locally (Postgres installed on your PC, or only the db container)

1. Create a virtual environment and install packages:
   ```bash
   python -m venv venv
   venv\Scripts\activate          # Windows;  Linux/Mac: source venv/bin/activate
   pip install -r requirements.txt
   ```
2. Get a database. Either install PostgreSQL and run:
   ```sql
   CREATE USER schoolfee WITH PASSWORD 'your-password';
   CREATE DATABASE schoolfee OWNER schoolfee;
   ```
   or just start the container: `docker compose up -d db`.
3. Make sure `.env` has `DB_HOST=localhost` and matching `POSTGRES_*` values.
4. Run:
   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py runserver
   ```

## Environment variables

| Variable | Required | Meaning |
|---|---|---|
| `SECRET_KEY` | yes | Django secret key. Keep it private. |
| `DEBUG` | no | **Any non-empty value turns debug on**, even `0` or `False`. Leave it empty to turn it off. `runserver` only serves `/static` and `/media` while it is on. |
| `DJANGO_ALLOWED_HOSTS` | no | Comma separated. Default is only `127.0.0.1`, so add `localhost` and your LAN IP if needed. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | yes | Database name and login. The Postgres container uses the same names. |
| `DB_HOST`, `DB_PORT` | no | Default `localhost` / `5432`. Docker Compose sets `DB_HOST=db` for the web container. |
| `SMS_LOGIN`, `SMS_PASSWORD` | for SMS | SMSGate cloud credentials. |

## Moving existing SQLite data to PostgreSQL

Do this once, if you have a `db.sqlite3` with data you want to keep. Run step 1 **before** you switch to the new code, or use a copy of the old code.

1. **Export from SQLite** (old settings still pointing at SQLite):
   ```bash
   # Windows PowerShell:  $env:PYTHONUTF8=1      cmd: set PYTHONUTF8=1
   python manage.py dumpdata --natural-foreign --natural-primary \
     --exclude contenttypes --exclude auth.permission \
     --exclude admin.logentry --exclude sessions \
     --indent 2 -o data.json
   ```
2. Switch to the new code, set up `.env`, and start Postgres.
3. **Create the tables and import:**
   ```bash
   python manage.py migrate
   python manage.py loaddata data.json
   ```
4. Check the counts in the admin panel, then keep `data.json` somewhere safe and **do not commit it** (it contains password hashes and student data).

Student photos are files, not database rows. Copy the old `media/` folder across (with Docker, into the `media` volume).

## Using the system

### Excel upload
Admin panel → upload. The first row is a header, and the columns, in order, are:

`student_id, name, father_name, class_name, section, phone, parent_phone, address, date_of_birth`

### Photos
Zip the photos so each file is named with the student ID (for example `S101.jpg`), then upload the ZIP on the assign-photos page.

### ID cards
Generated from `static/template.png`. Text and photo positions are in the `COORDS` dictionary in `generate_ids.py`. If you change the template, adjust the coordinates there. Fonts are in `static/fonts/`.

### Fees
- Fees per class are set in `FEE_STRUCTURE` in `schoolsystem/settings.py` (Mont, KG-1, KG-2 and classes 1 to 7 = 3200; classes 8 to 10 = 3700).
- On the 5th of each month the first scan of the day triggers `run_monthly_fee_reset()`, which writes month-wise `FeeRecord` rows and carries unpaid amounts forward.
- The gate and cashier screens read the `Fee` table, while the history lives in `FeeRecord`. See known issues below.

### Roles and accounts
- **Admin** (superuser, staff, or in the `Admin` group): everything, including upload, ID cards and the admin panel. Create admins with `createsuperuser`.
- **Cashier**: the cashier panel, attendance report and fee updates.
- The **gate screen and scan endpoint need a Cashier or Admin login** (sessions last 8 hours). Log in once on the gate PC.
- Create cashier accounts with `python manage.py create_cashier <username>` (add `docker compose exec web` in front if you run in Docker). You type a temporary password at the prompt, and the cashier must change it at first login. No default passwords exist in the code.

## Tests and CI

```bash
python manage.py test        # needs the same POSTGRES_* variables as the app; the test runner creates and drops its own test_ database
```

GitHub Actions (`.github/workflows/ci.yml`) runs on every push to `master` and on every pull request: Django system check, a check that no model change is missing a migration, the test suite against a real PostgreSQL 16, and a Docker image build. The CI uses throwaway passwords, never your real `.env`.

Deployment (CD) is the last job in the same workflow. See **Deploying to a VPS** below.

## Deploying to a VPS (CD)

**How it works:** every push to `master` runs the CI. If the tests and the Docker build pass, the last job (`deploy`) connects to your server over SSH, pulls the new code and rebuilds the containers. If CI fails, nothing is deployed. Pull requests never deploy.

The production stack (`docker-compose.prod.yml`) has three containers: **Caddy** (public, free automatic HTTPS), **web** (the Django app under gunicorn) and **db** (PostgreSQL, not reachable from the internet). Migrations and `collectstatic` run each time `web` starts.

### One-time server setup (Ubuntu 22.04 or 24.04)

1. Rent a small VPS (1 GB RAM is enough) and point a domain or subdomain at its IP with an `A` record.
2. Install Docker: `curl -fsSL https://get.docker.com | sh`
3. Create a deploy user and let it use Docker:
   ```bash
   adduser --disabled-password deploy && usermod -aG docker deploy
   mkdir -p /opt/school-fee-system && chown deploy: /opt/school-fee-system
   ```
4. On **your own PC** create a key used only for deploying: `ssh-keygen -t ed25519 -f deploy_key -N ""`. Put `deploy_key.pub` into `/home/deploy/.ssh/authorized_keys` on the server (make the folder with mode 700 and the file 600, owned by `deploy`).
5. On the server, as `deploy`: `git clone https://github.com/haideraun286-cmyk/school-fee-system /opt/school-fee-system` (a private repo needs a read-only GitHub deploy key on the server).
6. In `/opt/school-fee-system` create `.env` from `.env.example` with **real, new** values:
   - `SECRET_KEY`, `POSTGRES_PASSWORD`, `SMS_LOGIN`, `SMS_PASSWORD`
   - `DEBUG=` (empty), `DJANGO_ALLOWED_HOSTS=fees.yourdomain.com`
   - `SITE_ADDRESS=fees.yourdomain.com`, `HTTPS=1`, `CSRF_TRUSTED_ORIGINS=https://fees.yourdomain.com`
   - Use different values from your PC's `.env`. This file stays on the server and is never committed.
7. First start by hand: `docker compose -f docker-compose.prod.yml up -d --build`, then create the admin: `docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser`
8. In GitHub, **Settings → Secrets and variables → Actions**, add four secrets:

   | Secret | Value |
   |---|---|
   | `VPS_HOST` | server IP or domain |
   | `VPS_USER` | `deploy` |
   | `VPS_SSH_KEY` | the full contents of `deploy_key` (the private key) |
   | `VPS_KNOWN_HOSTS` | output of `ssh-keyscan -t ed25519 your-server-ip` run on your PC |

   Then delete `deploy_key` from your PC.

From now on, `git push` to `master` deploys automatically. Watch it in the **Actions** tab.

### Daily operations

- **Backups:** the database lives only in a Docker volume on the server. Add a nightly job with `crontab -e` as `deploy`: `15 2 * * * /opt/school-fee-system/deploy/backup.sh`. It keeps the last 14 dumps in `backups/`. Copy them off the server now and then.
- **Restore a backup:** `gunzip -c backups/schoolfee-YYYY-MM-DD.sql.gz | docker compose -f docker-compose.prod.yml exec -T db psql -U <POSTGRES_USER> <POSTGRES_DB>`
- **Roll back a bad deploy:** `git revert <bad commit>` and push. That deploys the fix the same way.
- **Logs:** `docker compose -f docker-compose.prod.yml logs -f web`
- **Cashier accounts:** `docker compose -f docker-compose.prod.yml exec web python manage.py create_cashier <username>`

## Known issues / to-do

These are still open. (Already fixed: hard-coded cashier password, attendance date/timezone bug, SMS on every scan, missing stats route, missing `ContentFile` import.)

- Two fee tables (`Fee` and `FeeRecord`) can disagree: the automatic monthly reset writes `FeeRecord` only, while the manual `reset_fees` view updates `Fee`.
- `DEBUG` parsing treats any non-empty string as true (see table above).
- `logo.png`, `bgimage.png` and the signature image are used by templates but are **not in the repo**, because `static/` is gitignored. Add them to `static/` (and force-add them with `git add -f`) or the logo and background will be missing on a fresh clone or in Docker.
- `weasyprint` and `playwright` are pinned in `requirements.txt` but not used anywhere, so they can be removed to make installs and the image smaller.
- The model field `Fee.deffered_date` is misspelled. It is kept as is, because migrations and views use that name.
- The Docker image uses `runserver`. For real deployment use gunicorn plus WhiteNoise (or nginx), `DEBUG` off, and HTTPS.

## Security notes

- Never commit `.env`, `data.json`, `db.sqlite3` or the `media/` folder.
- The repo's git history contains an old `db.sqlite3` (two user password hashes and one test student). Change those passwords, and consider making the repo private.
