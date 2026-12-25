# Karnameh — school report cards

A Persian (RTL) school system for grades, attendance, discipline and printable report cards.

![Dashboard](docs/dashboard.png)

**Stack:** Django, Django REST Framework, xhtml2pdf (Persian PDF), PWA, SMS integration, cPanel/Passenger deployment

## Features
- Students, teachers, classes and terms
- Grade entry, report cards with PDF export
- Attendance, disciplinary records, announcements, SMS
- Backup and restore

## Run locally
```bash
python -m venv .venv && .venv\Scripts\activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver      # demo login: admin / 1234
```

On a real server set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `KARNAMEH_ADMIN_PASSWORD` (before the first run) and change the password after first login. Deployment notes: [CPANEL_DEPLOY_FA.md](CPANEL_DEPLOY_FA.md)
