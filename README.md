# PARKPULSE

PARKPULSE is a Flask + SQLite smart parking booking demo with customer and administrator views.

## Features
- Customer registration and login
- Browse parking locations and slot availability
- Book an available slot for 1–24 hours
- Cancel an active booking
- Admin dashboard with booking and location summaries
- Docker image build and GitHub Actions push to Docker Hub

## Run locally (Windows PowerShell)
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py app.py
```
Open http://localhost:5000

## Demo admin
- Email: `admin@parkpulse.demo`
- Password: `admin123`

Change the demo password and `SECRET_KEY` before any public deployment.

## Docker
```powershell
docker build -t parkpulse:local .
docker run --name parkpulse -p 8080:8080 -v parkpulse-data:/data parkpulse:local
```
Open http://localhost:8080

## GitHub Actions → Docker Hub
Add these repository secrets under **Settings → Secrets and variables → Actions**:
- `DOCKERHUB_USERNAME`: Docker Hub username
- `DOCKERHUB_TOKEN`: Docker Hub personal access token
- `DOCKERHUB_REPOSITORY`: Docker Hub repository name, for example `parkpulse`

Push to `main`. The workflow builds and pushes `username/repository:latest` and a commit-SHA tag.

## Team workflow
Create feature branches and open pull requests into `main`. Avoid editing the same file in parallel:
- Frontend: `templates/`, `static/`
- Backend: `app.py`
- Database: `database.py`
- Integration/DevOps: Dockerfile, workflow, requirements, docs
