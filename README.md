# Employee Attrition Prediction System

CS6180 Advanced Software Engineering — Imam Mohammad Ibn Saud Islamic University
Reham Alqadhi (Product Owner) · Bashayr Alhusainy (Scrum Master)

A web application that helps HR staff see which employees are likely to leave, understand
why, and record what was done about it.

> **Release.** Final delivery (Phase 3). All fourteen user stories of the product backlog
> are complete across three sprints: employee records (add, import, view, update, delete),
> risk analysis with factors, the dashboard, insights, recommendations, assessment history,
> follow-up actions, the risk report export and account management.

Everything runs locally in Docker. There is no cloud account, no paid service and no
external API: the application, the Git server and the CI/CD pipeline all run on your own
machine.

> **Scope note.** The prediction model is **not** trained in this project. It is produced
> by the machine-learning course and arrives here as an exported artifact
> (`model/model.json`). This project is responsible for the software around it. If the
> artifact is absent, the system loads a documented fallback model so that the
> application, the tests and the pipeline all still run.

---

## 1. What you need

| | |
|---|---|
| Docker Desktop (or Docker Engine + Compose v2) | required |
| `make` | optional — every target below is also given as a plain `docker` command |
| Python 3.11+ | only if you want to run the system without Docker |

Check Docker is ready:

```bash
docker --version
docker compose version
```

---

## 2. Run the system — three commands

```bash
make up         # build the image and start the system on http://localhost:8000
make down       # stop it, keeping the data
make destroy    # stop it and delete the data, the volume and the local image
```

Without `make`:

```bash
docker compose up -d --build                 # = make up
docker compose down                          # = make down
docker compose down -v --rmi local           # = make destroy
```

Then open **http://localhost:8000** and sign in with one of the accounts created on first
start:

| Username | Password | Role | Sees |
|---|---|---|---|
| `hr` | `hr-password` | HR staff | every department; may add, edit and import |
| `sales.manager` | `manager-password` | Department manager | the Sales department only; read and follow-up |

Twelve demo employees are created and assessed on first start, so the dashboard has
content immediately. To start with an empty system instead:

```bash
ATTRITION_SEED_DEMO=false docker compose up -d --build
```

Useful extras:

```bash
make logs       # follow the application log
make dev        # run without Docker, on http://localhost:8000
make help       # list every target
```

---

## 3. What the system does

| Page | What it is for |
|---|---|
| **Overview** | How much of the workforce is at risk, and who needs attention first |
| **Employees** | The employees you are permitted to see, searchable and filterable by band |
| **Employee** | The risk result, the factors behind it, suggested next steps, the follow-up log and the full assessment history |
| **Insights** | Average risk compared across departments or job roles |
| **Export** | Download the risk report as CSV (a manager's file holds only their own department) |
| **Import data** | Load many employees from a CSV or Excel file; every rejected row is reported with its reason (HR staff only) |

A file you import needs these columns:

```
employee_no, full_name, department, job_role, age, monthly_income,
years_at_company, job_satisfaction, overtime, distance_from_home
```

A sample file is in `data/sample_employees.csv`.

---

## 4. Run the checks

```bash
make check      # everything the pipeline runs
```

which is:

```bash
ruff check .                                              # style
pytest --cov=src/attrition --cov-fail-under=70            # 185 tests, 93% coverage
bandit -r src/attrition -c bandit.yaml                    # insecure code patterns
pip-audit --requirement requirements.txt --strict         # vulnerable dependencies
detect-secrets scan --baseline .secrets.baseline          # committed secrets
```

To run them outside Docker, install the tooling first:

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

---

## 5. Gitea and the CI/CD pipeline, locally

This sets up a Git server **and** a pipeline runner on your own machine.

### 5.1 Start Gitea

```bash
make gitea-up            # or: docker compose -f docker-compose.gitea.yml up -d gitea
```

Open **http://localhost:3000** and complete the first-run installation page. Keep the
defaults (SQLite is fine) and create your administrator account. Leave **Gitea Base URL**
as `http://localhost:3000/`.

### 5.2 Create the repository and push

In Gitea: **+ → New Repository**, name it `attrition-system`, and do **not** tick any
initialisation option.

Then, from this folder:

```bash
git init
git add .
git commit -m "Employee Attrition Prediction System"
git branch -M main
git remote add origin http://localhost:3000/<your-username>/attrition-system.git
git push -u origin main
```

When it asks for a password, use a **Gitea access token**, not your account password:
**Settings → Applications → Generate New Token**, give it the `repo` scope, and paste the
token as the password.

### 5.3 Register the pipeline runner

Get a registration token from **Site Administration → Actions → Runners → Create new
Runner**, then:

```bash
RUNNER_TOKEN=<paste-the-token> docker compose -f docker-compose.gitea.yml up -d runner
docker logs gitea-runner --tail 20      # should report that the runner registered
```

The runner then appears under **Site Administration → Actions → Runners**.

### 5.4 Watch the pipeline run

Push any change and open **your repository → Actions**. The three jobs run in order:

| Job | What it does |
|---|---|
| `quality` | ruff, the test suite with a 70% coverage floor, bandit, pip-audit, detect-secrets |
| `build` | builds the image, starts the container and polls `/health` until it answers |
| `deploy-staging` | starts the new image on **http://localhost:8080** and verifies it is healthy |

A failure in one job stops the jobs after it.

### 5.5 Stop Gitea

```bash
make gitea-down          # keeps your repositories
make gitea-destroy       # DELETES your repositories and settings
```

---

## 6. Configuration

Every value has a working default for a local run.

| Variable | Default | Meaning |
|---|---|---|
| `ATTRITION_SECRET_KEY` | generated per process | Signs the session cookie. **Required** when `ATTRITION_ENV=production`. |
| `ATTRITION_ENV` | `development` | Set to `production` to make the secret key mandatory. |
| `ATTRITION_COOKIE_SECURE` | `false` | Set to `true` once the system is served over HTTPS. |
| `ATTRITION_DB` | `data/attrition.db` | Where the SQLite database lives. |
| `ATTRITION_MODEL` | `model/model.json` | The trained model artifact. |
| `ATTRITION_SEED_DEMO` | `true` | Create the twelve demo employees on first start. |
| `ATTRITION_PORT` | `8000` | The port inside the container. |
| `ATTRITION_RISK_HIGH` / `ATTRITION_RISK_MEDIUM` | `0.60` / `0.30` | The risk band thresholds. |

Generate a real session key with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

---

## 7. How the code is organised

The folders follow the four layers of the architecture, so the design is visible in the
file listing and not only in the diagram.

```
src/attrition/
  web/                presentation + application layers
    app.py              routes and rendering — no business rules, no SQL
    security.py         session signing, CSRF tokens, login throttle, response headers
    templates/          the pages
    static/app.css      the interface styles
  service.py          domain layer: the use cases and the access rules
  validation.py       the ten employee-record rules
  predictor.py        the adapter to the prediction model (FileModel / StubModel)
  explanation.py      the plain-language reading of a result
  recommendations.py  the documented retention rule set
  repository.py       data access layer: every SQL statement in the system
  db.py               schema and connections
  models.py           the domain records
  bootstrap.py        creates the schema, the accounts and the demo data
tests/                185 tests across 13 modules
model/                the artifact exported by the machine-learning work
.gitea/workflows/     the CI/CD pipeline
```

The rule that holds it together: **a layer may call only the layer directly below it.**
The domain layer knows nothing about HTTP, and the presentation layer contains no
business rule. That is what lets most of the system be tested without a browser.

---

## 8. Security controls

| Control | Where |
|---|---|
| PBKDF2-HMAC-SHA256 password hashes, 240,000 iterations, per-user salt | `auth.py` |
| Signed, HTTP-only, SameSite session cookies | `web/security.py` |
| A CSRF token on every form | `web/security.py`, every template |
| Login throttling: 5 attempts per 5 minutes | `web/security.py` |
| One generic sign-in failure message | `web/app.py` |
| Access rules enforced once, in the domain layer | `service.py` |
| Upload type and size limits, streamed to a temporary file | `web/app.py` |
| Content-Security-Policy and the other response headers | `web/security.py` |
| Unprivileged container user, read-only filesystem, no-new-privileges | `Dockerfile`, `docker-compose.yml` |
| Dependencies pinned exactly and scanned on every push | `requirements.txt`, CI |

One accepted finding: bandit reports that the server binds to every interface. Inside a
container that is correct — the process is reachable only through the port Docker
publishes. It is marked at the line with the reason beside it.

---

## 9. Troubleshooting

| What you see | Why | What to do |
|---|---|---|
| `Could not resolve host: gitea` during a pipeline run | The runner starts each job in a new container; unless that container joins Gitea's network it cannot resolve the name | Handled by `runner-config.yaml` (`container.network: attrition-ci-net`). Check the network exists: `docker network ls` |
| `Conflict. The container name "/gitea" is already in use` | Containers from a previous Compose project are still present | `docker rm -f gitea gitea-runner`, then `make gitea-up`. Do **not** change the Compose project name — that creates a new, empty volume and loses your repositories. |
| `remote: Unauthorized` when pushing | Gitea does not accept an account password for Git over HTTP | Use an access token as the password. If your OS credential store cached the old password, clear it: `git credential-manager erase` on Windows, or delete the entry from Keychain on macOS. |
| `port is already allocated` | Something else uses 8000, 8080 or 3000 | Publish a different port: `APP_PORT=8010 docker compose up -d` |
| The pipeline cannot find `docker` | The job container has no access to the Docker socket | The workflow mounts it; check `runner-config.yaml` still lists `/var/run/docker.sock` under `valid_volumes` |
| The dashboard is empty after `make up` | Demo data was switched off, or an old volume is reused | `make destroy`, then `make up` |
| `ATTRITION_SECRET_KEY must be set` | `ATTRITION_ENV=production` with no key | Generate one (Section 6) and pass it in |
| Sessions are lost on every restart | No secret key was supplied, so one is generated per process | Set `ATTRITION_SECRET_KEY` |

---

## 10. Tools used

| Area | Tool | Version |
|---|---|---|
| Language | Python | 3.11 |
| Web framework | FastAPI | 0.161.1 |
| ASGI server | Uvicorn | 0.53.0 |
| Templates | Jinja2 | 3.1.6 |
| Session signing | itsdangerous | 2.2.0 |
| Spreadsheets | openpyxl | 3.1.5 |
| Uploads | python-multipart | 0.0.31 |
| Database | SQLite | bundled with Python |
| Password hashing | `hashlib` (standard library) | — |
| Tests | pytest, pytest-cov | 8.3.4, 6.0.0 |
| Style | ruff | 0.8.6 |
| Security scanning | bandit, pip-audit, detect-secrets | 1.8.0, 2.7.3, 1.5.0 |
| Containers | Docker, Docker Compose | — |
| Source control and CI/CD | Gitea, Gitea Actions (act_runner) | 1.22, 0.2.11 |

All of them are open source and run locally.
