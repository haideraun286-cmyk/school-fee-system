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
- The **gate screen and scan endpoint need no login**, so anyone who can reach the server can open them.
- The app auto-creates a `cashier` user on the login page. **Its password is hard-coded in `students/views.py`. Change it immediately after the first login, or remove that code before going live.**

## Known issues / to-do

These were found while reviewing the code and are **not** fixed yet unless noted.

- Hard-coded default cashier password (see above). Move it to an environment variable, or require a password change on first login.
- `scan_student` sends the SMS on **every** scan, not just the first scan of the day. The "unpaid" message also joins two "Dear Parent," texts without a space.
- Two fee tables (`Fee` and `FeeRecord`) can disagree: the automatic monthly reset writes `FeeRecord` only, while the manual `reset_fees` view updates `Fee`.
- The gate screen (`/students/`) and `/students/scan/<id>/` have no login requirement. Fine on a closed school network, not on the open internet.
- `DEBUG` parsing treats any non-empty string as true (see table above).
- `logo.png`, `bgimage.png` and the signature image are used by templates but are **not in the repo**, because `static/` is gitignored. Add them to `static/` (and force-add them with `git add -f`) or the logo and background will be missing on a fresh clone or in Docker.
- `weasyprint` and `playwright` are pinned in `requirements.txt` but not used anywhere, so they can be removed to make installs and the image smaller.
- The `gate_stats_api` view has no URL route.
- The model field `Fee.deffered_date` is misspelled. It is kept as is, because migrations and views use that name.
- The Docker image uses `runserver`. For real deployment use gunicorn plus WhiteNoise (or nginx), `DEBUG` off, and HTTPS.
- Fixed in this change: `assign_photos_view` used `ContentFile` without importing it.

## Security notes

- Never commit `.env`, `data.json`, `db.sqlite3` or the `media/` folder.
- The repo's git history contains an old `db.sqlite3` (two user password hashes and one test student). Change those passwords, and consider making the repo private.
