<p align="center">
  <img src="client/assets/logo.png" width="76" alt="">
</p>

<h1 align="center">Gleaner</h1>

<p align="center">
  <strong>Track assignments, deadlines, and changes across Moodle and the web.</strong>
</p>

<p align="center">
  <a href="#how-it-works">Tour</a> &nbsp;·&nbsp;
  <a href="#quick-start">Setup</a> &nbsp;·&nbsp;
  <a href="#architecture">Architecture</a> &nbsp;·&nbsp;
  <a href="#development">Develop</a>
</p>

![Gleaner Desk with today's tasks, course names, time remaining, and a seven-day deadline chart](assets/readme/desk.png)

Save a lab assignment from Moodle, a room change from your student portal, or a scholarship deadline from a university website. **Desk** brings them together in a daily task list and a seven-day deadline chart.

## How it works

<p align="center">
  <img src="assets/readme/capture.png" width="49%" alt="Gleaner in Chrome highlighting the WebSocket lab on a Network Programming course page">
  <img src="assets/readme/assignment.png" width="49%" alt="The same lab in Gleaner with its due date, submission requirements, and PDF attachment">
</p>

**In Chrome**, search a course page for `WebSocket` to find the lab. Open the assignment page to capture the deadline, instructions, and attachment links. Review the match before saving.

**In Gleaner**, open the lab in **Inbox** to read the requirements or jump back to Moodle. If the instructor moves the deadline, open **Sources** to compare versions and see when Gleaner last checked the page.

### Where you can use it

| Source | What you can capture |
| --- | --- |
| **Moodle** | Course activities, assignment links, due dates, and submission requirements |
| **Campus portals** | Announcements, timetable entries, and faculty contact information |
| **Other websites** | Matching text, list entries, and links from pages such as scholarship listings, event calendars, and project updates |

Gleaner can search visible content on **any HTTP or HTTPS page Chrome lets the extension read**, including pages you sign in to. It also recognizes the structure of Moodle, the student portal, and the faculty directory at Macau University of Science and Technology (MUST).

## Quick start

Use **Python 3.12+**, **Flutter 3.47.7** (Dart 3.13.5), and **Chrome 110+**. The local workspace uses SQLite and runs without Docker or an AI API key.

### 1. Start your workspace

Run these commands from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e "server[dev]"

cd client
flutter pub get
flutter build web --release --no-web-resources-cdn
cd ..

python devtools/dev_all.py --seed
```

On Windows, use `.venv\Scripts\Activate.ps1` in PowerShell to activate the environment.

Open [Gleaner](http://localhost:8080) and select the account icon in the sidebar. Sign in with your Gleaner account, or use the sample workspace that `--seed` creates (`demo@gleaner.test` / `demo12345`). Keep private coursework in your own account.

### 2. Connect the Chrome extension

1. Open `chrome://extensions`, enable **Developer mode**, and choose **Load unpacked**.
2. Select the [extension](extension/) directory and pin **Gleaner** to the toolbar.
3. Open the extension, set the backend address to `http://localhost:8080`, and sign in with the same Gleaner account you use in the workspace.

### 3. Capture a page you use

Open a Moodle assignment, a campus notice, or a website you follow. Sign in directly on the site if required.

1. Open **Gleaner** in Chrome and enter a course name, keyword, or phrase.
2. Select **Extract** and grant access to the site when Chrome prompts you. Expand **Original** to review the matching text.
3. To track changes, enable **Monitor after saving** and choose a check interval. Save the match, then open **Sources** to review its status.

> **For browser checks**, keep Chrome, the local backend, and any dedicated monitoring tab open. If your session expires, sign in again on the source website.

<details>
<summary><strong>Try a deadline change without a school account</strong></summary>

Sign in to the [local Moodle practice site](http://localhost:8090/my/) with `student` and `moodle123`. Open **CS3105 Network Programming** and search for `WebSocket` with the extension.

In the [local control panel](http://localhost:8090/admin), move the lab deadline two days earlier. After the next sync, open the assignment in **Inbox** and compare the old and new dates.

</details>

## Architecture

The Chrome extension reads the current page and presents a preview. The Python backend stores confirmed items and their versions. The Flutter client reads those items over REST and receives live updates through the gateway.

| Component | Responsibility |
| --- | --- |
| [Chrome extension](extension/) | Manifest V3 popup, page adapters, extraction, and browser checks |
| [Flutter client](client/) | Desk, inbox, courses, source settings, and local cache |
| [Core](server/gleaner/core/) and [storage](server/gleaner/storage/) | Item classification, deduplication, deadlines, version history, SQLite, and PostgreSQL |
| [Collection](server/gleaner/collector/) and [monitoring](server/gleaner/monitoring/) | Source connectors, scheduled checks, and change detection |
| [Gateway](server/gleaner/gateway/) and [network protocols](server/gleaner/net/) | HTTP routing, WebSocket connections, MQTT, mail protocols, and the internal message bus |
| [Developer tools](devtools/) and [deployment](deploy/) | Local services, interoperability tests, Docker Compose, Prometheus, and Grafana |

## Development

The gateway serves the web app from `client/build/web/`. Rebuild after changing the Flutter source. Press **Ctrl+C** to stop the local stack. Workspace data persists in `data/dev.db`.

Run these checks in order from the repository root with the Python environment active. The server integration tests use the extension's Node.js dependencies and Playwright. CI uses Node.js 22.

```bash
(cd extension && npm ci && npm test)
python -m pip install -e "server[dev,browser]"
python -m playwright install chromium
(cd server && python -m pytest -q)
(cd client && flutter analyze && flutter test)
```

For Flutter hot reload, keep the local stack running and start a separate Chrome session.

```bash
cd client
flutter run -d chrome --dart-define=GLEANER_SERVER=http://localhost:8080
```

After changing a Drift schema, run `dart run build_runner build` in `client/`. After changing the extension, reload it in `chrome://extensions` and refresh the source tab.

<details>
<summary><strong>Docker Compose and failover testing</strong></summary>

Build the web app first and stop the local stack to free its ports. Copy `deploy/.env.example` to `deploy/.env` and replace the sample credentials and keys before starting the services.

```bash
docker compose -f deploy/docker-compose.yml --profile dev up -d --build
python devtools/compose_demo.py
```

The script registers a test account, changes a deadline, checks WebSocket and MQTT delivery, and stops a push node to exercise failover. Run it only against the development stack.

Open [Grafana](http://localhost:3000) or [Prometheus](http://localhost:9090) to inspect the services. See the [load test guide](devtools/loadtest/README.md) for benchmarks.

```bash
docker compose -f deploy/docker-compose.yml --profile dev down
```

</details>

<details>
<summary><strong>Backup and recovery</strong></summary>

For SQLite, run `python devtools/backup.py` to take a snapshot. Stop the local stack before restoring with `python devtools/backup.py --restore path/to/snapshot.db`.

The Compose backup service saves PostgreSQL and application data daily under `deploy/backups/` and retains 14 days by default. Set `BACKUP_DIR` and `BACKUP_KEEP_DAYS` in `deploy/.env` to change those defaults.

```bash
docker compose -f deploy/docker-compose.yml run --rm -e BACKUP_ONCE=1 backup
```

To replace the current PostgreSQL contents, first take a fresh backup and verify the selected dump. The following commands restore the database only. Restore the matching data volume separately if you need transfer files or broker state.

```bash
docker compose -f deploy/docker-compose.yml stop core gateway push1 push2 broker collector mailsvc
docker compose -f deploy/docker-compose.yml exec -T postgres pg_restore -U gleaner -d gleaner --clean --if-exists < path/to/backup.dump
docker compose -f deploy/docker-compose.yml start core gateway push1 push2 broker collector mailsvc
```

</details>
