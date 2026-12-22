# webuntis-ics

A small HTTP service that converts a WebUntis school timetable into an iCalendar (ICS) feed.
Your calendar client (Google Calendar, Outlook, Apple Calendar, ...) subscribes to a single URL
and receives one event per lesson (or per merged block of adjacent lessons).

- Python 3.12, standard library + PyYAML only; shipped as a small Docker image.
- WebUntis JSON-RPC login with optional TOTP (RFC 6238) 2FA and automatic re-authentication.
- RFC 5545 output: stable SHA-256 UIDs, `TZID`-localized datetimes, proper escaping and folding.
- Configurable lesson merging, cancellation/exam handling, title/description templates.
- Regenerate-on-request with a max-age cache; serves the stale feed when WebUntis is unreachable.

## HTTP endpoints

| Path | Description |
| --- | --- |
| `GET /calendar.ics` (configurable) | The ICS feed. `Content-Type: text/calendar; charset=utf-8`. |
| `GET /health` | `200 ok`, never calls WebUntis. |
| anything else | `404`. |

Optional authentication on the feed URL: `Authorization: Bearer <token>` or HTTP basic auth.
When a bearer token is configured you can also pass it as `?token=<token>` (useful for calendar
apps that cannot send auth headers, see below).

## Quick start (Docker)

```bash
cp config.example.yaml config.yaml   # non-secret settings
cp .env.example .env                 # secrets + port
# config.yaml: school, server, username, element_id (12345 is a placeholder!)
# .env: WU_PASSWORD (and HTTP_PORT if you want a different port)
docker compose up --build -d
curl http://localhost:8080/calendar.ics
```

The feed is then available at `http://<host>:8080/calendar.ics`. Put it behind HTTPS for real use
(e.g. the reverse proxy on your Proxmox host), because the feed URL is a capability URL.

To change the port, set `HTTP_PORT` — in the shell or in a `.env` file next to
`docker-compose.yml` (see `.env.example`). Compose publishes that port and passes it to the app,
so listener and mapping always match:

```bash
HTTP_PORT=9090 docker compose up -d
# feed: http://<host>:9090/calendar.ics
```

### Configuration

Configuration is split into two files so secrets are never duplicated:

- **`config.yaml`** — non-secret settings (copy `config.example.yaml`). The path defaults to
  `./config.yaml` and can be overridden with `WEBUNTIS_ICS_CONFIG` (the Docker image uses
  `/config/config.yaml`; JSON works too).
- **`.env`** — secrets and the port (copy `.env.example`). Docker Compose reads it automatically;
  `docker-compose.yml` passes the listed variables to the container.

**Where does the password go?** In `.env` as `WU_PASSWORD=...` — never in `config.yaml`. The same
applies to `WU_TOTP_SECRET` and `HTTP_BEARER_TOKEN`. `HTTP_PORT` in `.env` sets both the container
listener and the published port.

Every environment variable overrides the matching `config.yaml` key; empty values count as unset.

### `config.yaml` keys

| Area | Keys | Default |
| --- | --- | --- |
| `webuntis` | `school`, `server`, `username` | placeholders — fill in your own |
| | `user_agent`, `timeout`, `retries` | `webuntis-ics/1.0`, `30`, `3` |
| `timetable` | `element_type`, `element_id` | `STUDENT`, `0` (required) |
| | `days_back`, `days_forward`, `align_to_week` | `0`, `28`, `true` |
| | `subject_include`, `subject_exclude` | `[]` |
| `ics` | `timezone`, `calname` | `Europe/Berlin`, `WebUntis Timetable` |
| `templates` | `title`, `description` | see `config.example.yaml` |
| | `default_subject`, `default_room`, `placeholder_default` | `No subject`, `""`, `""` |
| | `cancelled_marker`, `exam_marker`, `exam_short_marker` | `Cancelled`, `Exam`, `Exam` |
| `cancelled` | `keep`, `mark`, `title_prefix`, `ics_status` | `keep`, `true`, `""`, `true` |
| `exams` | `mode`, `mark` | `keep`, `true` |
| `merging` | `enabled`, `strict_room`, `strict_teacher`, `strict_class` | all `true` |
| | `allow_metadata_loss`, `irregular_as_normal`, `max_break_minutes` | `false`, `true`, `null` (dynamic) |
| `cache` | `max_age` | `3600` |
| `http` | `host`, `path`, `health_path` | `0.0.0.0`, `/calendar.ics`, `/health` |
| `logging` | `level` | `INFO` |

### Environment variables (`.env`)

All of these can also be set in the shell instead:

| Variable | Purpose |
| --- | --- |
| `WU_PASSWORD` | WebUntis password (secret) |
| `WU_TOTP_SECRET` | optional base32 TOTP secret for 2FA (secret) |
| `HTTP_PORT` | container listen port + published port |
| `HTTP_BEARER_TOKEN`, `HTTP_BASIC_AUTH` | optional feed authentication (secret) |
| `WU_SCHOOL`, `WU_SERVER`, `WU_USERNAME` | override `webuntis.*` |
| `WU_USER_AGENT`, `WU_TIMEOUT`, `WU_RETRIES` | upstream client behavior |
| `WU_ELEMENT_TYPE`, `WU_ELEMENT_ID`, `WU_DAYS_BACK`, `WU_DAYS_FORWARD` | timetable selection |
| `WU_SUBJECT_INCLUDE`, `WU_SUBJECT_EXCLUDE` | subject filters (comma-separated) |
| `ICS_TIMEZONE`, `ICS_CALNAME` | calendar name/timezone |
| `TEMPLATE_TITLE`, `TEMPLATE_DESCRIPTION`, `DEFAULT_SUBJECT`, `DEFAULT_ROOM`, `PLACEHOLDER_DEFAULT` | templates |
| `CANCELLED_MARKER`, `EXAM_MARKER`, `EXAM_SHORT_MARKER` | marker texts |
| `CANCELLED_KEEP`, `CANCELLED_MARK`, `CANCELLED_TITLE_PREFIX`, `CANCELLED_ICS_STATUS` | cancellation |
| `EXAMS_MODE`, `EXAMS_MARK` | exams |
| `MERGE_ENABLED`, `MERGE_STRICT_ROOM`, `MERGE_STRICT_TEACHER`, `MERGE_STRICT_CLASS`, `MERGE_ALLOW_METADATA_LOSS`, `MERGE_IRREGULAR_AS_NORMAL`, `MERGE_MAX_BREAK_MINUTES` | merging |
| `CACHE_MAX_AGE` | cache |
| `HTTP_HOST`, `HTTP_PATH` | HTTP bind/path |
| `LOG_LEVEL` | logging |

The default date range is the current week plus the next four weeks (`days_back: 0`,
`days_forward: 28`, `align_to_week: true` expands to Monday–Sunday boundaries).

Transient upstream connection errors (e.g. a reset while DNS round-robins between server IPs) are
retried `webuntis.retries` times with backoff.

## WebUntis credentials and the student element ID

Use a WebUntis user that is allowed to see the student's timetable (usually the student's own
account or a parent account). The `school` is the school name from the WebUntis URL
(`https://<school>.webuntis.com`), `server` is that base URL.

To find the numeric element ID of the student, log in via JSON-RPC and call `getStudents`:

```bash
# 1. authenticate (note the sessionId)
curl -s 'https://SCHOOL.webuntis.com/WebUntis/jsonrpc.do?school=SCHOOL' \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":"1","method":"authenticate",
       "params":{"user":"USER","password":"PASS","client":"webuntis-ics"}}'

# 2. list students with the JSESSIONID cookie from step 1
curl -s 'https://SCHOOL.webuntis.com/WebUntis/jsonrpc.do?school=SCHOOL' \
  -H 'Content-Type: application/json' \
  -H 'Cookie: JSESSIONID=SESSIONID' \
  -d '{"jsonrpc":"2.0","id":"2","method":"getStudents","params":{}}'
```

The `id` of the matching student entry is the `timetable.element_id` (`element_type: STUDENT`).
The `12345` in `config.example.yaml` is only a placeholder — with an unknown ID the API answers
`no such element`.

## Two-factor (TOTP)

If your school uses WebUntis 2FA, copy the base32 secret shown with the QR code in your WebUntis
account security settings and set it as `webuntis.totp_secret`. The service generates the 6-digit
code (RFC 6238, SHA-1, 30 s step) at login time and sends it as the `otp` field of the
`authenticate` request. Without a secret, login works exactly as before.

Test the secret independently with `oathtool`:

```bash
oathtool --totp -b JBSWY3DPEHPK3PXP
```

Sessions last roughly 20 minutes of inactivity; the client re-authenticates automatically when an
upstream call fails.

## Templates

`templates.title` and `templates.description` support these placeholders:

| Placeholder | Meaning |
| --- | --- |
| `{subject}`, `{subject_long}` | Subject short/long name (fallback: `default_subject`) |
| `{teacher}`, `{teacher_long}` | Teacher name(s) |
| `{room}`, `{room_long}` | Room name(s) (fallback: `default_room`) |
| `{class}` | Class name(s) |
| `{date}`, `{start}`, `{end}` | `2024-01-15`, `08:00`, `08:50` (event start/end) |
| `{code}` | Lesson code (`normal`, `cancelled`, `irregular`, ...) |
| `{exam}` | Exam name(s), empty when no exam |
| `{exam_short}` | `exam_short_marker` text when an exam is present, else empty |
| `{cancelled}` | `cancelled_marker` text when cancelled, else empty |
| `{info}`, `{lstext}` | WebUntis lesson info/text |

Unknown or empty placeholders resolve to `placeholder_default`. Marker placeholders
(`{exam}`, `{exam_short}`, `{cancelled}`) always resolve to an empty string when not applicable,
so `"{subject} {exam_short} {cancelled}"` inserts nothing for normal lessons. Multi-line
descriptions are supported; commas, semicolons, backslashes and newlines are escaped for ICS
automatically.

Lessons without a subject or room are kept and rendered with the configured defaults — they are
never skipped because of missing data.

## Merging, cancelled lessons and exams

- **Merging** (`merging.enabled`, default on): lessons with matching subject, teacher, room, class,
  code category and exam presence are merged into one event. Back-to-back lessons merge as before;
  a gap also merges when it is a **short break** — by default when it is shorter than both lessons,
  or up to `merging.max_break_minutes` when that is set. Lessons are grouped by their matching
  details first, so overlapping lessons of other subjects no longer block merging, and overlapping
  lessons with identical details are combined into one event. `strict_room` / `strict_teacher` /
  `strict_class` (default all true) decide whether a differing value blocks the merge; when merging
  is allowed anyway, distinct values are listed comma-separated. Cancelled lessons only merge with
  cancelled lessons, exam lessons only with exam lessons. Per-lesson metadata that would be lost
  (different exam names, info texts) blocks merging unless `allow_metadata_loss: true`. `irregular`
  counts as normal unless `irregular_as_normal: false`.
- **Cancelled lessons**: `cancelled.keep: keep|skip` controls whether the event exists at all;
  `cancelled.mark` controls the `{cancelled}` placeholder; `cancelled.title_prefix` (e.g.
  `"[CANCELLED] "`) prepends the title; `cancelled.ics_status` (default true) writes
  `STATUS:CANCELLED`.
- **Exams**: detected from the lesson's `exam` data or `lstype: ex` — a plain lesson text
  (`lstext`) alone does not mark a lesson as an exam.
  `exams.mode: keep|skip` controls existence, `exams.mark` controls the `{exam}`/`{exam_short}`
  placeholders.

## Caching and failures

Each feed request serves the cached ICS while it is younger than `cache.max_age` seconds;
otherwise the timetable is fetched from WebUntis, merged, rendered and cached. If the upstream
fetch fails, the stale cached feed is served with a warning in the logs; without any cache yet the
endpoint answers `502`. Logs are JSON lines on stdout (config summary without secrets, cache
hits/misses, upstream errors, regeneration duration).

## Subscribing from a calendar client

Use the full URL of the feed, e.g. `https://calendar.example.com/calendar.ics`.

- **Google Calendar**: Settings → *Add calendar* → *From URL* → paste the URL → *Add calendar*.
  Google cannot send auth headers; if you configured `http.bearer_token`, append `?token=<token>`.
- **Apple Calendar / macOS**: File → *New Calendar Subscription*, paste the URL, enter credentials
  if basic auth is configured.
- **Outlook**: *Add calendar* → *Subscribe from web*, paste the URL.

The feed URL (optionally including the token) should be treated like a password and only be shared
over HTTPS.

## Development

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v   # unit tests, no network needed
cp config.example.yaml config.yaml        # fill in the non-secret settings
export WU_PASSWORD=...                    # secrets via environment outside Compose
python -m app                             # serves on http.host:http.port
```
