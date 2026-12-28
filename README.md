# CareConnect

CareConnect is an academic hospital-records prototype with a plain HTML/CSS/JavaScript frontend, a Python HTTP API, and a persistent SQLite database.

## Run locally

1. Install Python 3.9 or later. No third-party Python packages are needed.
2. Open a terminal in this folder and start the backend:

   ```powershell
   python server.py
   ```

3. Open http://127.0.0.1:8000 in your browser to sign in.
4. Sign in with the demo credentials `staff` / `care123`.
5. After sign-in, the **Home** page opens inside the main menu. Choose Dashboard, Patient Registration, Appointments, Payments, or the other sections from that menu.

The root route `/` opens the sign-in page, while `/dashboard` opens the existing patient-management app. After successful sign-in, the Home menu item displays the separate landing page (`home.html`, `home.css`, and `home.js`) within the app. The legacy `/index.html` URL redirects to `/dashboard`. Sign-in requires the running server; opening `index.html` directly as a `file://` page cannot connect to the API.

The database is created as `careconnect.sqlite3` in this folder on first start. Set `CARECONNECT_DATABASE` to use a different file. Demo login can be changed with `CARECONNECT_USERNAME` and `CARECONNECT_PASSWORD` before starting the server.

## Included workflow

- Patient profiles with medical history, appointments, and payments.
- Create, edit, and delete patients, appointments, and payments.
- Appointment and payment statuses; doctor and department appointment filters.
- Dashboard with today's/upcoming appointments, payment totals, and patient counts by department.
- Branded lobby login, responsive menu, project details (including frontend), live department directory, team, and About views.
- Responsive signed-in Home page with locally optimized, user-supplied hospital photographs, department illustrations, feature highlights, dashboard links, and a clearly marked non-sending demo contact form. The Dashboard also includes a welcome panel and patient-records photo.
- Server-side field validation, parameterized SQL, authenticated API routes, and escaped HTML rendering.

## Prototype warning

This project is for local academic demonstration only. The demo credentials are not production authentication; sessions are held in memory and reset on server restart. Do not expose this service to the internet or enter real patient information. A real deployment requires security, privacy, access-control, audit, backup, and regulatory work beyond this prototype.
