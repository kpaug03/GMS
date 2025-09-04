# Gym Management System (Flask)

A full working Gym Management System built with Python Flask.

## Features
- Roles: **Admin**, **Trainer**, **Member**
- Auth: Register, Login, Logout with **bcrypt** password hashing
- Member Management: Add / Edit / Delete / Search
- Membership Plans: CRUD for plans & pricing
- Trainer Management: Assign trainers to members and manage schedules
- Equipment Tracking: CRUD
- Payment Tracking: Record payments, view history, revenue totals
- Attendance Tracking: Record/view daily attendance
- Dashboard: Charts for total members, revenue, attendance (Chart.js)
- Reports: Export Members/Payments as **CSV** and **PDF**
- Responsive UI (minimal Tailwind-like utility CSS; pure CSS here)

## Quickstart

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt

# Initialize DB (creates admin user)
python app.py --initdb

# Run dev server
python app.py
```

## Default Admin
- **Email**: admin@gym.local
- **Password**: admin123

> Change these immediately in production.

## Tech
- Flask 3, SQLAlchemy, Flask-Login, Flask-Bcrypt
- SQLite DB (default): `instance/gym.db`

## Notes
- Registration creates a **Member** user and a corresponding Member profile.
- Admin can create Trainers and Membership Plans.
- Assign a Trainer to a Member in the Member edit form.
- Reports are available under `/admin/reports`.
