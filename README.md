# CX Website

The CX website with a live customer-satisfaction (CSAT) dashboard, served by a small FastAPI app.

The dashboard polls the survey platform every few seconds (read-only), keeps responses in memory, and the page updates live. Without a `SAT_TOKEN`, it runs on generated demo data so you can work on it offline.

## How satisfaction is calculated

- Each survey has one satisfaction question scored 1–5.
- Scores of 4–5 count as satisfied, 1–3 as dissatisfied. CSAT is the percentage of satisfied responses.
- Each survey is reported separately, plus an overall CSAT weighted by survey (`WEIGHTS` in `app/config.py`): cleanliness 20%, service speed 30%, staff service 50%. Surveys with no responses in the selected period are left out and the remaining weights are rescaled.
- Responses with status `demo` or `rejected` are not counted.
- Dissatisfied respondents may answer a follow-up "where was the problem?" question; the dashboard shows the breakdown and recent "other" comments.

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 and dependencies), or
- Docker

## Running locally

```bash
cp .env.example .env   # then fill in SAT_TOKEN, or leave it empty for demo data
uv run python -m app
```

Open http://127.0.0.1:8011. The dashboard is the `#dashboard` tab.

## Running with Docker

```bash
docker build -t cx-website .
docker run -d -p 8011:8011 --env-file .env cx-website
```

`.env` is not copied into the image; pass it at runtime with `--env-file`. The image sets `HOST=0.0.0.0`.

## Deployment

Merging to `main` deploys automatically: [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) builds the image, pushes it to Artifact Registry and rolls it out to the `expo-website` Cloud Run service (project `performance-measuring-platform`, region `me-central2`), which serves https://expo.moasherat.sa. To redeploy without a new commit, run the workflow from the Actions tab.

Only the image changes on deploy. Environment variables, scaling and the `SAT_TOKEN` secret (`expo-sat-token` in Secret Manager) are set on the service and kept as they are.

The workflow signs in to Google Cloud without a key, through the org identity pool. [`deploy/setup-ci.sh`](deploy/setup-ci.sh) is the one-time setup for that and is safe to re-run.

## Configuration

Set in `.env` or as environment variables:

| Variable                 | Default       | Description                                                                                  |
| ------------------------ | ------------- | -------------------------------------------------------------------------------------------- |
| `SAT_URL`              |               | Base URL of the survey platform API.                                                         |
| `SAT_TOKEN`            |               | API token. Empty means demo data.                                                            |
| `SAT_SURVEYS`          | all           | Comma-separated survey keys to show, in display order.                                       |
| `HAJJ_SURVEY_ID`       |             | Survey shown at `/hajj-dashboard` (rows where `HAJJ_SURVEY_FIELD` equals it); override per visit with `?survey_id=`. |
| `HAJJ_SURVEY_FIELD`    |             | NocoDB column holding the survey ID. |
| `NOCODB_URL` / `NOCODB_TABLE` / `NOCODB_TOKEN` |             | NocoDB that `/hajj-dashboard` reads its responses from. |
| `POLL_SECONDS`         | `3`         | How often new responses are fetched.                                                         |
| `FULL_REFRESH_SECONDS` | `300`       | How often everything is re-fetched, to pick up deletions, status changes and question edits. |
| `FETCH_DAYS`           | `30`        | Days of history kept in memory; also the furthest back the date filter can go.               |
| `HOST`                 | `127.0.0.1` | Address the server binds to.                                                                 |
| `PORT`                 | `8011`      | Port the server listens on.                                                                  |

## Project layout

```
app/
  config.py     settings and constants (weights, timezone)
  metrics.py    CSAT calculations, date filter ranges, day labels
  platform.py   read-only client for the survey platform
  mock.py       demo data
  store.py      in-memory responses and the polling sync
  stats.py      dashboard numbers and charts
  main.py       FastAPI app and routes
web/
  index.html    the website, including the dashboard
  assets/       site images and styles
  static/       chart library and fonts
```

Only `web/assets` and `web/static` are served as static folders, so files like `.env` are never exposed.

## API

| Method   | Path             | Description                                                                                                                                            |
| -------- | ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `GET`  | `/`            | The website.                                                                                                                                           |
| `GET`  | `/api/stats`   | Dashboard data. Filter with `preset` (`hour`, `today`, `yesterday`, `week`, `all`) or `from`/`to` (`YYYY-MM-DDTHH:MM`, Riyadh time). |
| `GET`  | `/api/version` | Lightweight change counter the page polls to know when to reload data.                                                                                 |
| `POST` | `/api/refresh` | Re-fetches all data from the platform now.                                                                                                             |
| `GET`  | `/health`      | Sync status and record count.                                                                                                                          |

The app only ever sends `GET` requests to the survey platform; it never writes to it.

## Managing dependencies

```bash
uv add <package>      # add a dependency
uv lock --upgrade     # upgrade the lockfile
```

Commit both `pyproject.toml` and `uv.lock`.
