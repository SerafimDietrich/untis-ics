import base64
import http.client
import json
import re
import time
import urllib.error
import urllib.request
from datetime import date

from . import totp as totp_module
from .models import Lesson


SESSION_ERROR_RE = re.compile(r"session|not logged|log ?in|auth|expired|unauthori[sz]ed", re.IGNORECASE)
OPTIONS_ERROR_RE = re.compile(r"option|unknown method|no such method|undefined method", re.IGNORECASE)


class WebUntisError(Exception):
    pass


class SessionError(WebUntisError):
    pass


class AuthenticationError(WebUntisError):
    pass


def parse_hmm(value):
    digits = int(value)
    return (digits // 100) * 60 + (digits % 100)


def parse_untis_date(value):
    text = str(value).strip()
    return date(int(text[:4]), int(text[4:6]), int(text[6:8]))


def _entries(raw, key, fallback_text_key=None):
    entries = raw.get(key) or []
    names = []
    long_names = []
    for entry in entries:
        if isinstance(entry, dict):
            name = entry.get("name") or entry.get("longname") or entry.get("longName") or ""
            long_name = entry.get("longname") or entry.get("longName") or name
        else:
            name = str(entry)
            long_name = name
        if name:
            names.append(str(name))
            long_names.append(str(long_name))
    if not names and fallback_text_key and raw.get(fallback_text_key):
        names = [str(raw[fallback_text_key])]
        long_names = list(names)
    return names, long_names


def parse_lesson(raw):
    subjects, subjects_long = _entries(raw, "su", "subject")
    teachers, teachers_long = _entries(raw, "te", "teacher")
    rooms, rooms_long = _entries(raw, "ro", "room")
    classes, classes_long = _entries(raw, "kl")

    lstext = raw.get("lstext") or ""
    exam_raw = raw.get("exam")
    lstype = str(raw.get("lstype") or "").lower()
    exam_name = ""
    if isinstance(exam_raw, dict):
        exam_name = exam_raw.get("name") or exam_raw.get("designation") or exam_raw.get("examType") or ""
    elif isinstance(exam_raw, str):
        exam_name = exam_raw
    is_exam = bool(exam_raw) or lstype == "ex"
    if is_exam and not exam_name:
        exam_name = lstext

    return Lesson(
        id=int(raw.get("id") or 0),
        day=parse_untis_date(raw["date"]),
        start_min=parse_hmm(raw.get("startTime") or 0),
        end_min=parse_hmm(raw.get("endTime") or 0),
        subject=subjects[0] if subjects else "",
        subject_long=subjects_long[0] if subjects_long else "",
        teachers=teachers,
        teachers_long=teachers_long,
        rooms=rooms,
        rooms_long=rooms_long,
        classes=classes,
        classes_long=classes_long,
        code=raw.get("code") or "",
        exam=is_exam,
        exam_name=exam_name,
        lstext=lstext,
        info=raw.get("info") or "",
        subst_text=raw.get("substText") or "",
    )


class WebUntisClient:
    def __init__(self, cfg, logger, request_fn=None):
        self.cfg = cfg
        self.log = logger
        self.server = cfg["server"].rstrip("/")
        self.school = cfg["school"]
        self.session_id = None
        self._request_fn = request_fn or self._http_request
        self._counter = 0

    @property
    def rpc_url(self):
        return f"{self.server}/WebUntis/jsonrpc.do?school={self.school}"

    def _http_request(self, url, body, headers):
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.cfg.get("timeout", 30)) as response:
                return response.status, dict(response.headers.items()), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers.items()), error.read()

    @staticmethod
    def _header(headers, name):
        for key, value in headers.items():
            if key.lower() == name.lower():
                return value
        return ""

    def _call(self, method, params, authenticated=True):
        self._counter += 1
        payload = {
            "jsonrpc": "2.0",
            "id": f"webuntis-ics-{self._counter}",
            "method": method,
            "params": params,
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": self.cfg.get("user_agent") or "webuntis-ics/1.0",
        }
        if authenticated and self.session_id:
            school_cookie = "_" + base64.b64encode(self.school.encode("utf-8")).decode("ascii")
            headers["Cookie"] = f"JSESSIONID={self.session_id}; schoolname={school_cookie}"
        body = json.dumps(payload).encode("utf-8")
        attempts = max(1, int(self.cfg.get("retries", 3)))
        for attempt in range(1, attempts + 1):
            try:
                status, response_headers, raw = self._request_fn(self.rpc_url, body, headers)
                break
            except (urllib.error.URLError, ConnectionError, TimeoutError, http.client.HTTPException) as error:
                if attempt >= attempts:
                    raise WebUntisError(f"cannot reach WebUntis at {self.server}: {error}")
                self.log.warning(
                    "webuntis_request_retry",
                    method=method,
                    attempt=attempt,
                    max_attempts=attempts,
                    error=str(error),
                )
                time.sleep(0.5 * attempt)
        if status in (401, 403):
            raise SessionError(f"HTTP {status}")
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
        except (ValueError, UnicodeDecodeError):
            raise WebUntisError(f"invalid JSON-RPC response (HTTP {status})")
        if data.get("error"):
            error = data["error"]
            message = error.get("message") if isinstance(error, dict) else str(error)
            if SESSION_ERROR_RE.search(message or ""):
                raise SessionError(message or f"HTTP {status}")
            raise WebUntisError(f"JSON-RPC error in {method}: {message}")
        if status >= 400:
            raise WebUntisError(f"HTTP {status} in {method}")
        return data.get("result"), response_headers

    def authenticate(self):
        params = {
            "user": self.cfg["username"],
            "password": self.cfg["password"],
            "client": self.cfg.get("user_agent") or "webuntis-ics",
        }
        secret = self.cfg.get("totp_secret")
        if secret:
            params["otp"] = totp_module.totp(secret)
        try:
            result, response_headers = self._call("authenticate", params, authenticated=False)
        except WebUntisError as error:
            raise AuthenticationError(f"WebUntis authentication failed: {error}")
        session_id = None
        if isinstance(result, dict):
            session_id = result.get("sessionId")
        elif isinstance(result, str):
            session_id = result
        if not session_id:
            match = re.search(r"JSESSIONID=([^;]+)", self._header(response_headers, "Set-Cookie"))
            if match:
                session_id = match.group(1)
        if not session_id:
            raise AuthenticationError("WebUntis authentication returned no sessionId")
        self.session_id = session_id
        self.log.info(
            "webuntis_authenticated",
            school=self.school,
            server=self.server,
            otp=bool(secret),
        )

    def _authorized_call(self, method, params):
        try:
            result, _ = self._call(method, params)
            return result
        except SessionError as error:
            self.log.info("webuntis_reauthenticate", method=method, error=str(error))
            self.authenticate()
            result, _ = self._call(method, params)
            return result

    def get_timetable(self, element_id, element_type, start, end):
        if not self.session_id:
            self.authenticate()
        start_int = int(start.strftime("%Y%m%d"))
        end_int = int(end.strftime("%Y%m%d"))
        options = {
            "element": {"id": element_id, "type": element_type},
            "startDate": start_int,
            "endDate": end_int,
            "showLsText": True,
            "showInfo": True,
            "showSubstText": True,
            "showLsNumber": True,
            "showBooking": True,
            "klasseFields": ["id", "name", "longname"],
            "roomFields": ["id", "name", "longname"],
            "subjectFields": ["id", "name", "longname"],
            "teacherFields": ["id", "name", "longname"],
        }
        try:
            result = self._authorized_call("getTimetable", {"options": options})
        except AuthenticationError:
            raise
        except WebUntisError as options_error:
            if not OPTIONS_ERROR_RE.search(str(options_error)):
                raise
            result = self._authorized_call(
                "getTimetable",
                {"id": element_id, "type": element_type, "startDate": start_int, "endDate": end_int},
            )
        if not result:
            return []
        if isinstance(result, dict):
            result = result.get("periods") or result.get("lessons") or []
        return [parse_lesson(item) for item in result]
