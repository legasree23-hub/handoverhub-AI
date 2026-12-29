# HandoverHub AI

**Smart handover. Seamless continuity.**

An AI-assisted employee handover and knowledge-transfer portal for IT teams. Built as an academic full-stack portfolio prototype to keep responsibilities visible when employees take leave, move to another project or leave a team.

## Interface previews

| Sign in | Manager workspace |
| --- | --- |
| ![Login design preview](docs/login-preview.png) | ![Dashboard design preview](docs/dashboard-preview.png) |

These previews use fictional data and demonstrate the interface design. They are not screenshots of a public deployment.

## Features

- Individual employee registration and manager approval; no default login.
- Role-based employee and manager workspaces, with profile and password management.
- Handover requests, pending responsibilities and supporting documents.
- NLP-assisted task prioritization and skill-based replacement recommendations; managers make the final assignment.
- Assignment acceptance or decline, task status updates and completion dashboards.
- Password hashing, CSRF checks, access-controlled downloads and basic login throttling.

## How it works

```mermaid
flowchart LR
    A[Employee creates handover] --> B[Add tasks and documents]
    B --> C[Manager review]
    C --> D[AI-assisted replacement ranking]
    D --> E[Manager assigns]
    E --> F[Replacement accepts and updates tasks]
    F --> G[Handover completed]
```

## Technology stack

Python · Flask · SQLite · Jinja · HTML · CSS · scikit-learn · TF-IDF · Logistic Regression · Cosine Similarity

The dashboard is server-rendered with HTML/CSS; there is no external JavaScript or CDN requirement. The classifier uses 24 illustrative training sentences; it is not validated for production accuracy. Similarity scores reflect text overlap rather than verified competence, workload or availability.

## Run locally

Requires Python 3.13 (the version used for the local verification) and pip. Extract or clone the repository, then open the folder containing `app.py` in a terminal. Keep `static/`, `templates/` and `tests/` intact.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_manager.py
.\.venv\Scripts\python.exe app.py
```

Linux/macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python setup_manager.py
.venv/bin/python app.py
```

Open `http://127.0.0.1:5000` while the server is running. Choose your own manager name, username and strong password during first-time setup; password entry is hidden. Register employees through the website, then approve them from the manager account. No real accounts or records are included in this repository.

## Testing

With the environment active, run:

```bash
python -m unittest discover -s tests -v
```

On GitHub, **Actions → Portal tests** runs the suite automatically when code is pushed. See [TEST_REPORT.md](TEST_REPORT.md) for checks actually completed and checks still pending. Tests use temporary data. A successful CI run does not certify production security.

## Deployment and privacy

This repository contains source code, not a hosted Flask application. GitHub Pages cannot run this Python backend. A separate Python host with persistent storage and HTTPS is necessary for a functional public portal. Use a separate demonstration database containing only fictional information; never expose personal employee records, uploaded work documents, a signing key, a database, credentials or a virtual environment through GitHub. Do not reuse local passwords or old demo databases. For a public application, use a production WSGI server, persistent data storage, HTTPS and secure cookies, a persistent private signing key, backups, registration controls, proxy-aware rate limiting, and appropriate file scanning. The project has not passed a production security audit. See [SECURITY.md](SECURITY.md).
