"""داشبورد ورش الحج (/hajj-dashboard): ردود الاستبيان من NocoDB حسب survey_id — قراءة فقط.

السيرفر هو اللي يكلّم NocoDB، فالتوكن ما يوصل للمتصفح. الصفحة تقرأ من /api/hajj/records فقط،
وأسئلة الاستبيان وخياراته مضمّنة في الصفحة (survey.json).
"""
import re
import threading
import time

import requests

from .config import EXCLUDED_STATUSES, HAJJ_SURVEY_FIELD, NOCODB_TABLE, NOCODB_TOKEN, NOCODB_URL

PAGE = 1000
TTL = 10  # ثوانٍ: أكثر من متصفح مفتوح على الداشبورد لا يضاعف الطلبات على NocoDB
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PRIVATE = {"dem051", "dem052", "الاسم", "البريد الإلكتروني", "name", "email"}  # الاسم والبريد لا يُرسلان للمتصفح

_http = requests.Session()
_lock = threading.Lock()
_cache = {}


def valid_id(sid):
    return bool(sid and ID_RE.match(sid))


def _pivot(rows):
    """الجدول فيه صف لكل إجابة (question, value)، فنجمعها حسب submission_id: رد واحد = {سؤال: قيمة}."""
    subs = {}
    for row in rows:
        if str(row.get("status") or "").lower() in EXCLUDED_STATUSES:
            continue
        sub_id = row.get("submission_id")
        q = row.get("question")
        if sub_id is None:
            continue
        rec = subs.setdefault(sub_id, {"Id": sub_id, "CreatedAt": row.get("finish_time") or row.get("created_at")})
        if q and q not in PRIVATE:
            rec[q] = row.get("value")
    return list(subs.values())


def records(sid):
    def load():
        out, offset = [], 0
        url = f"{NOCODB_URL}/api/v2/tables/{NOCODB_TABLE}/records"
        while True:
            r = _http.get(url, headers={"xc-token": NOCODB_TOKEN, "accept": "application/json"}, timeout=60, params={
                "limit": PAGE, "offset": offset, "sort": "submission_id", "where": f"({HAJJ_SURVEY_FIELD},eq,{sid})"})
            r.raise_for_status()
            j = r.json()
            page = j.get("list") or j.get("records") or []
            out += page
            info = j.get("pageInfo") or {}
            if info.get("isLastPage") or len(page) < PAGE:
                return _pivot(out)
            offset += len(page)

    with _lock:
        hit = _cache.get(sid)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
    val = load()
    with _lock:
        _cache[sid] = (time.time(), val)
    return val
