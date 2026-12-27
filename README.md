<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:0F172A,55:0F766E,100:14B8A6&height=180&section=header&text=Karnameh&fontSize=46&fontColor=FFFFFF&fontAlignY=38&desc=School%20Management%20%26%20Report%20Cards&descAlignY=60&descSize=15" alt="Karnameh banner" width="100%" />
</p>
<p align="center">
  <img src="https://img.shields.io/badge/Django-Web%20Framework-092E20?style=for-the-badge&logo=django&logoColor=white" alt="Django" />
  <img src="https://img.shields.io/badge/DRF-REST%20API-A30000?style=for-the-badge" alt="Django REST Framework" />
  <img src="https://img.shields.io/badge/Persian-RTL%20PDF-0F766E?style=for-the-badge" alt="Persian RTL PDF" />
  <img src="https://img.shields.io/badge/cPanel-Passenger%20Deployment-FF6C2C?style=for-the-badge&logo=cPanel&logoColor=white" alt="cPanel" />
</p>

# Karnameh — School Management & Report Cards

**A Persian, right-to-left school platform for managing academic records and producing printable student report cards.**

<p align="center">
  <img src="docs/dashboard.png" alt="Karnameh dashboard" width="88%" />
</p>

## ✨ Features

- Manage students, teachers, classes, and academic terms.
- Record grades and generate printable PDF report cards.
- Track attendance and disciplinary records.
- Publish announcements and use SMS integration.
- Back up and restore application data.
- Support Persian PDF output and right-to-left content.

## 🧰 Technology

- Django and Django REST Framework
- SQLite / configured Django database
- xhtml2pdf with Persian text shaping support
- Pillow and WhiteNoise
- PWA support and SMS integration

## 🚀 Run locally

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

If your local setup includes a seeded demo account, treat it as development-only and replace its password before exposing the application to a network or deploying it. Never reuse sample credentials on a production system.

## 🌐 Deployment and documentation

- [cPanel deployment notes (Persian)](CPANEL_DEPLOY_FA.md)
- [Deployment guide](README_DEPLOY.md)
- [Example Apache configuration](.htaccess.example)

For a real deployment, configure **DJANGO_SECRET_KEY**, set **DJANGO_DEBUG=False**, and set **KARNAMEH_ADMIN_PASSWORD** before the first run. Review the deployment guide for the full setup.

---

<p align="center"><sub>Academic records, attendance, and report cards in one RTL workflow.</sub></p>