<p align="center">
  <img src="client/assets/logo.png" width="76" alt="">
</p>

<h1 align="center">Gleaner</h1>

<p align="center">
  <strong>Keep track of coursework, deadlines, and changes across campus sites.</strong>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="#chrome-extension">Chrome extension</a> &nbsp;·&nbsp;
  <a href="#architecture">Architecture</a> &nbsp;·&nbsp;
  <a href="#development">Development</a>
</p>

![Gleaner Desk with today's tasks, course names, time remaining, and a seven-day deadline chart](assets/readme/desk.png)

Gleaner brings Moodle assignments and campus notices into a personal workspace. Use the Chrome extension to find the part of a page you care about. In **Desk**, see what is due this week. Open an item in **Inbox** to check the requirements, revisit the original page, or compare changes.

## A closer look

<p align="center">
  <img src="assets/readme/capture.png" width="49%" alt="The Chrome extension highlights one WebSocket match on the Network Programming course page">
  <img src="assets/readme/assignment.png" width="49%" alt="The WebSocket lab in Gleaner with a due date, submission requirements, and a PDF attachment">
</p>

The Chrome screenshots show the same lab in two views. The extension finds a **WebSocket** link on the course page. The assignment in the demo workspace comes from Moodle and includes the deadline and submission instructions. A link preview alone cannot supply those details.

- **Capture** a keyword, course name, or phrase. Review the matching text before saving it.
- **Organize** items as to-dos, events, or notices. Use **Courses** to find work for a particular class.
- **Follow changes** in **Sources**. Check the last successful read and compare saved versions when a deadline or requirement changes.

## Quick start

The local demo uses SQLite, a simulated Moodle site, and a local mail server. You can try it without Docker, school credentials, or an AI API key.

Use **Python 3.12+**, **Flutter 3.47.7** (Dart 3.13.5), and **Chrome 110+**. Run the commands below from the repository root.

### 1. Install the server

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e "server[dev]"
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell.

### 2. Build the web app

```bash
cd client
flutter pub get
flutter build web --release --no-web-resources-cdn
cd ..
```

The gateway serves the compiled app from `client/build/web/`. Rebuild after changing the Flutter source.

### 3. Start the demo

```bash
python devtools/dev_all.py --seed
```

Wait for the demo account to be ready, then open [Gleaner](http://localhost:8080) and select the account icon in the sidebar. The first sync may take a moment.

| Local service | Username | Password |
| --- | --- | --- |
| [Gleaner workspace](http://localhost:8080) and Chrome extension | `demo@gleaner.test` | `demo12345` |
| [Simulated Moodle](http://localhost:8090/my/) | `student` | `moodle123` |

These accounts are for local demonstrations only. Press **Ctrl+C** to stop the services. The workspace persists in `data/dev.db`.

## Chrome extension

1. Open `chrome://extensions`, enable **Developer mode**, and choose **Load unpacked**. Select the [extension](extension/) directory and pin **Gleaner**.
2. Sign in to [simulated Moodle](http://localhost:8090/my/) and open **CS3105 Network Programming**.
3. Open Gleaner from the Chrome toolbar. Use `http://localhost:8080` as the backend address and sign in with the **workspace** account.
4. Enter `WebSocket`, select **Extract**, and allow access to the demo site when Chrome prompts you. Expand **Original** to inspect the match.
5. Choose whether to **Monitor after saving**. Review the source settings and save the match.

For a quick change demo, open the [Moodle control panel](http://localhost:8090/admin), move a seeded assignment deadline forward by two days, then check the item in **Inbox** after the next sync.

> **Browser monitoring** requires Chrome and the local backend to be running. Keep any dedicated monitoring tab open. If a site session expires, sign in on the original site and check the source status again.

## Architecture

The Chrome extension reads the current page and presents a preview. The Python backend stores confirmed items and their versions. The Flutter client reads those items over REST and receives live updates through the gateway.

| Component | Responsibility |
| --- | --- |
| [Chrome extension](extension/) | Manifest V3 popup, page adapters, extraction, and browser checks |
| [Flutter client](client/) | Desk, inbox, courses, source settings, and local cache |
| [Core](server/gleaner/core/) and [storage](server/gleaner/storage/) | Item classification, deduplication, deadlines, version history, SQLite, and PostgreSQL |
| [Collection](server/gleaner/collector/) and [monitoring](server/gleaner/monitoring/) | Source connectors, scheduled checks, and change detection |
| [Gateway](server/gleaner/gateway/) and [network protocols](server/gleaner/net/) | HTTP routing, WebSocket connections, MQTT, mail protocols, and the internal message bus |
| [Developer tools](devtools/) and [deployment](deploy/) | Demo services, interoperability tests, Docker Compose, Prometheus, and Grafana |

## Development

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
<summary><strong>Docker Compose and protocol demos</strong></summary>

Build the web app first and stop the local stack to free its ports. Copy `deploy/.env.example` to `deploy/.env` and replace the sample credentials and keys before starting the services.

```bash
docker compose -f deploy/docker-compose.yml --profile dev up -d --build
python devtools/compose_demo.py
```

The demo registers a test account, changes a deadline, checks WebSocket and MQTT delivery, and stops a push node to exercise failover. Run it only against the development stack.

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
