# webuntis-ics

A small HTTP service that converts a WebUntis school timetable into an iCalendar (ICS) feed.
Your calendar client (Google Calendar, Outlook, Apple Calendar, ...) subscribes to a single URL
and receives one event per lesson, or per merged block of matching lessons.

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
With a bearer token you can also pass `?token=<token>` (useful for calendar apps that cannot send
auth headers, see below).

## Quick start (Docker)

```bash
cp config.example.yaml config.yaml   # non-secret settings
cp .env.example .env                 # secrets + port
# config.yaml: school, server, username, element_id (12345 is a placeholder!)
# .env: WU_PASSWORD (and HTTP_PORT if you want a different port)
docker compose up --build -d
curl http://localhost:8080/calendar.ics
```

The feed is available at `http://<host>:<port>/calendar.ics`. Put it behind HTTPS for real use
(e.g. the reverse proxy on your Proxmox host), because the feed URL is a capability URL.

## Configuration

Configuration is split into two files so secrets are never duplicated:

- **`config.yaml`** — non-secret settings (copy `config.example.yaml`). The path defaults to
  `./config.yaml` and can be overridden with `WEBUNTIS_ICS_CONFIG` (the Docker image uses
  `/config/config.yaml`; JSON works too).
- **`.env`** — secrets and the port (copy `.env.example`). Docker Compose reads it automatically;
  `docker-compose.yml` passes the listed variables to the container.

Every environment variable overrides the matching `config.yaml` key; empty values count as unset.
The default date range is the current week plus the next four weeks (`days_back: 0`,
`days_forward: 28`, `align_to_week: true` expands to Monday–Sunday boundaries).

| `config.yaml` key | Env var | Default | Purpose |
| --- | --- | --- | --- |
| `webuntis.school` | `WU_SCHOOL` | — | School name, the `?school=` parameter |
| `webuntis.server` | `WU_SERVER` | — | WebUntis base URL, e.g. `https://school.webuntis.com` |
| `webuntis.username` | `WU_USERNAME` | — | WebUntis login name |
| — | `WU_PASSWORD` | — | WebUntis password (secret, `.env` only) |
| — | `WU_TOTP_SECRET` | — | Optional base32 TOTP secret for 2FA (secret) |
| `webuntis.user_agent` | `WU_USER_AGENT` | `webuntis-ics/1.0` | User-agent/client string sent to WebUntis |
| `webuntis.timeout` | `WU_TIMEOUT` | `30` | Upstream HTTP timeout in seconds |
| `webuntis.retries` | `WU_RETRIES` | `3` | Attempts on transient connection errors; each retry re-resolves DNS |
| `timetable.element_type` | `WU_ELEMENT_TYPE` | `STUDENT` | Element type: `STUDENT`/`KLASSE`/`TEACHER`/`ROOM`/`SUBJECT` (5/1/2/4/3) |
| `timetable.element_id` | `WU_ELEMENT_ID` | `0` (required) | Internal WebUntis ID of the student |
| `timetable.days_back`, `timetable.days_forward` | `WU_DAYS_BACK`, `WU_DAYS_FORWARD` | `0`, `28` | Days before/after today to include |
| `timetable.align_to_week` | — | `true` | Expand the range to Monday–Sunday week boundaries |
| `timetable.subject_include`, `timetable.subject_exclude` | `WU_SUBJECT_INCLUDE`, `WU_SUBJECT_EXCLUDE` | `[]` | Keep/drop subjects by short or long name (comma-separated) |
| `ics.timezone`, `ics.calname` | `ICS_TIMEZONE`, `ICS_CALNAME` | `Europe/Berlin`, `WebUntis Timetable` | IANA timezone for datetimes and calendar display name |
| `templates.title` | `TEMPLATE_TITLE` | `{subject} {exam_short} {cancelled}` | Event title template |
| `templates.description` | `TEMPLATE_DESCRIPTION` | Subject/Teacher/Room/Class + `{exam}` lines | Event description template (multi-line) |
| `templates.default_subject`, `templates.default_room`, `templates.placeholder_default` | `DEFAULT_SUBJECT`, `DEFAULT_ROOM`, `PLACEHOLDER_DEFAULT` | `No subject`, `""`, `""` | Fallbacks for missing subject, missing room/location, and unknown/empty placeholders |
| `templates.cancelled_marker`, `templates.exam_marker`, `templates.exam_short_marker` | `CANCELLED_MARKER`, `EXAM_MARKER`, `EXAM_SHORT_MARKER` | `Cancelled`, `Exam`, `Exam` | Marker texts for `{cancelled}`, `{exam}`, `{exam_short}` |
| `cancelled.keep` | `CANCELLED_KEEP` | `keep` | `keep` or `skip`: whether cancelled events exist at all |
| `cancelled.mark` | `CANCELLED_MARK` | `true` | Fill the `{cancelled}` placeholder for cancelled lessons |
| `cancelled.title_prefix` | `CANCELLED_TITLE_PREFIX` | `""` | Text prepended to cancelled titles, e.g. `[CANCELLED] ` |
| `cancelled.ics_status` | `CANCELLED_ICS_STATUS` | `true` | Write `STATUS:CANCELLED` into cancelled VEVENTs |
| `exams.mode`, `exams.mark` | `EXAMS_MODE`, `EXAMS_MARK` | `keep`, `true` | Keep/skip exam lessons; fill `{exam}`/`{exam_short}` |
| `merging.enabled` | `MERGE_ENABLED` | `true` | Merge matching lessons into one event |
| `merging.strict_room`, `merging.strict_teacher`, `merging.strict_class` | `MERGE_STRICT_ROOM`, `MERGE_STRICT_TEACHER`, `MERGE_STRICT_CLASS` | all `true` | Whether differing rooms/teachers/classes block a merge |
| `merging.allow_metadata_loss` | `MERGE_ALLOW_METADATA_LOSS` | `false` | Allow merging when exam names/info texts would be lost |
| `merging.irregular_as_normal` | `MERGE_IRREGULAR_AS_NORMAL` | `true` | Treat `irregular` lessons as normal for merging |
| `merging.max_break_minutes` | `MERGE_MAX_BREAK_MINUTES` | `null` | Fixed maximum gap (minutes) that still merges; `null` = gap shorter than both lessons |
| `cache.max_age` | `CACHE_MAX_AGE` | `3600` | Cache lifetime in seconds; also the delay after upstream failures |
| `http.host` | `HTTP_HOST` | `0.0.0.0` | HTTP listen address |
| — | `HTTP_PORT` | `8080` | Container listen port + published port (Compose) |
| `http.path`, `http.health_path` | `HTTP_PATH` | `/calendar.ics`, `/health` | Feed and health-check URL paths |
| — | `HTTP_BEARER_TOKEN`, `HTTP_BASIC_AUTH` | — | Optional feed authentication (secrets) |
| `logging.level` | `LOG_LEVEL` | `INFO` | Log level: `DEBUG`, `INFO`, `WARNING`, `ERROR` |

## WebUntis credentials and the student element ID

Use a WebUntis user that is allowed to see the student's timetable (usually the student's own
account or a parent account). `school` is the school name from the WebUntis URL
(`https://<school>.webuntis.com`), `server` is that base URL; the password goes to `.env`.

The reliable way to find the numeric element ID is the JSON-RPC `getStudents` call:

```bash
# 1. authenticate (note the sessionId in the result)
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

The `id` of the matching student entry is `timetable.element_id` (`element_type: STUDENT`).
The `12345` in `config.example.yaml` is only a placeholder — with an unknown ID the API answers
`no such element`.

If your account may not call `getStudents` (error `no right for getStudents()`), the element ID is
often the person ID visible in the web app's own timetable requests (`resources=<id>` in the
`/WebUntis/api/rest/view/v1/timetable/entries` URL). The tenant/school ID is **not** the element ID.

## Two-factor (TOTP)

If your school uses WebUntis 2FA, copy the base32 secret shown with the QR code in your WebUntis
account security settings into `WU_TOTP_SECRET` in `.env`. The service generates the 6-digit code
(RFC 6238, SHA-1, 30 s step) at login time and sends it as the `otp` field of the `authenticate`
request. Without a secret, login works exactly as before. Test the secret with
`oathtool --totp -b <secret>`.

Sessions last roughly 20 minutes of inactivity; the client re-authenticates automatically on
session errors.

## Templates

`templates.title` and `templates.description` support these placeholders:

| Placeholder | Meaning |
| --- | --- |
| `{subject}`, `{subject_long}` | Subject short/long name (fallback: `default_subject`) |
| `{teacher}`, `{teacher_long}` | Teacher name(s) |
| `{room}`, `{room_long}` | Room name(s) (fallback: `default_room`) |
| `{class}`, `{class_long}` | Class short/long name(s) |
| `{date}`, `{start}`, `{end}` | `2024-01-15`, `08:00`, `08:50` (event start/end) |
| `{code}` | Lesson code (`normal`, `cancelled`, `irregular`, ...) |
| `{exam}` | Exam name(s), empty when no exam |
| `{exam_short}` | `exam_short_marker` text when an exam is present, else empty |
| `{cancelled}` | `cancelled_marker` text when cancelled, else empty |
| `{info}` | Period info of this timetable entry |
| `{lstext}` | Lesson text from the lesson master data (a different field from `info`) |

Unknown or empty placeholders resolve to `placeholder_default`. Marker placeholders
(`{exam}`, `{exam_short}`, `{cancelled}`) always resolve to an empty string when not applicable,
so `"{subject} {exam_short} {cancelled}"` inserts nothing for normal lessons. Multi-line
descriptions are supported; commas, semicolons, backslashes and newlines are escaped for ICS
automatically. Lessons without a subject or room are kept and rendered with the configured
defaults — they are never skipped because of missing data.

## Merging, cancelled lessons and exams

- **Merging** (`merging.enabled`, default on): lessons with matching subject, teacher, room, class,
  code category and exam presence are merged into one event. Back-to-back lessons merge as before;
  a gap also merges when it is a **short break** — by default when it is shorter than both lessons,
  or up to `merging.max_break_minutes` when that is set. Lessons are grouped by their matching
  details first, so overlapping lessons of other subjects no longer block merging, and overlapping
  lessons with identical details are combined into one event. `strict_room` / `strict_teacher` /
  `strict_class` (default all true) decide whether a differing value blocks the merge; when merging
  is allowed anyway, distinct values are listed comma-separated. Per-lesson metadata that would be
  lost (different exam names, info texts) blocks merging unless `allow_metadata_loss: true`.
  `irregular` counts as normal unless `irregular_as_normal: false`.
- **Cancelled lessons** (`code: cancelled` or `cancellation`) are handled at three independent
  layers, because they affect different things:
  1. **Existence** — `cancelled.keep: keep|skip` decides whether a VEVENT exists at all.
  2. **Text marking** — `cancelled.mark` fills the `{cancelled}` placeholder in title/description
     (text: `cancelled_marker`); `cancelled.title_prefix` additionally prepends e.g. `[CANCELLED] `
     to the title, even when the template does not use `{cancelled}`.
  3. **Calendar semantics** — `cancelled.ics_status` writes `STATUS:CANCELLED`, which calendar
     clients may show as struck-through or remove from the view.

  Defaults: keep the event, mark it via templates, set `STATUS:CANCELLED`, no title prefix. You
  only need to change these options if you want different behavior in specific clients. Cancelled
  lessons only merge with other cancelled lessons.
- **Exams** are detected from the lesson's `exam` data or `lstype: ex` — a plain lesson text
  (`lstext`) alone does not mark a lesson as an exam. `exams.mode: keep|skip` controls existence,
  `exams.mark` controls the `{exam}`/`{exam_short}` placeholders. Exam lessons only merge with exam
  lessons.

## Caching, failures and abuse protection

Each feed request serves the cached ICS while it is younger than `cache.max_age` seconds;
otherwise the timetable is fetched from WebUntis, merged, rendered and cached. Regeneration is
single-flight (a lock), so concurrent requests never trigger parallel upstream fetches.

If the upstream fetch fails, the stale cached feed is served with a warning; without any cache yet
the endpoint answers `502`. After a failed regeneration, further upstream attempts are delayed by
`cache.max_age`: during an outage you get the stale feed (or `503` with `Retry-After`) instead of
every request calling WebUntis again. Authentication is checked before any upstream call, and
`/health` never calls upstream.

Logs are JSON lines on stdout (config summary without secrets, cache hits/misses, upstream errors,
regeneration duration). Secrets are masked in the config summary and never logged.

## Subscribing from a calendar client

Use the full URL of the feed, e.g. `https://calendar.example.com/calendar.ics`.

- **Google Calendar**: Settings → *Add calendar* → *From URL* → paste the URL → *Add calendar*.
  Google cannot send auth headers; if you configured `http.bearer_token` via `HTTP_BEARER_TOKEN`,
  append `?token=<token>`.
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
