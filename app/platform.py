"""السحب من منصة الاستبانات — قراءة فقط."""
import json
import logging
import time
from datetime import datetime, timedelta

import requests

from .config import API_URL, EXCLUDED_STATUSES, FETCH_DAYS, FULL_REFRESH, KEYS, TOKEN, TZ
from .metrics import day_start

log = logging.getLogger("sat_live")
PAGE = 500


def score_of(v):
    """درجة صحيحة من 1 إلى 5، أو None."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f in (1, 2, 3, 4, 5) else None


def text_of(t):
    """نص من survey_json: إما نص مباشر أو ترجمات {ar, default, ...}."""
    if isinstance(t, dict):
        t = t.get("ar") or t.get("default") or next(iter(t.values()), "")
    return str(t or "").strip()


class PlatformSource:
    def __init__(self):
        self.http = requests.Session()  # اتصال واحد يبقى مفتوحاً مع المنصة بدل اتصال جديد كل سحب
        self.last_full = 0.0

    def setup(self, store):
        pass

    def sync(self, store, full=False):
        """full=True يعيد سحب كل البيانات الآن بدل انتظار السحب الكامل الدوري."""
        if full:
            self.last_full = 0.0
        now_ts = time.time()
        full = now_ts - self.last_full >= FULL_REFRESH  # سحب كامل دوري لالتقاط الحذف وتغيّر الحالات والأسئلة
        if full:
            self._load_surveys(store)
        since = day_start(datetime.now(TZ)) - timedelta(days=FETCH_DAYS - 1)
        rows = self._fetch(0 if full else max(store.records, default=0), since)
        recs = {r["id"]: r for r in (self._parse(raw, store) for raw in rows) if r}
        with store.lock:
            if full:
                store.records, self.last_full = {}, now_ts
            store.records.update(recs)

    def _get(self, path, params):
        """كل الاتصال بالمنصة يمر من هنا، وهو طلب GET (قراءة) فقط — لا يوجد أي طلب إضافة أو تعديل أو حذف."""
        r = self.http.get(f"{API_URL}{path}", params=params, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=90)
        r.raise_for_status()
        return r.json().get("data", [])

    def _load_surveys(self, store):
        """أسماء الاستبانات وأسئلتها من survey_template.survey_json: سؤال الرضا (csat) وسؤال المتابعة إن وُجد."""
        if not KEYS:
            return
        rows = {t["key"]: t for t in self._get("/items/survey_template", {
            "fields": "key,title,survey_json", "filter[key][_in]": ",".join(KEYS), "limit": -1})}
        for k in KEYS:
            if k not in rows:
                log.warning("الاستبانة %s غير موجودة في المنصة", k)
                continue
            sj = rows[k].get("survey_json") or {}
            if isinstance(sj, str):
                sj = json.loads(sj or "{}")
            els = [e for p in sj.get("pages", []) for e in p.get("elements", [])]
            q = next((e for e in els if e.get("questionType") == "csat"), els[0] if els else {})
            f = next((e for e in els if e is not q and e.get("choices")), None)
            store.titles[k] = text_of(rows[k].get("title")) or k
            store.questions[k], store.fields[k] = text_of(q.get("title")), q.get("name")
            if f:
                ch = [(str(c.get("value")), text_of(c.get("text") or c.get("value"))) if isinstance(c, dict) else (str(c), str(c))
                      for c in f["choices"]]
                if f.get("showOtherItem"):
                    ch.append(("other", text_of(f.get("otherText")) or "أخرى"))
                store.followups[k] = {"field": f.get("name"), "values": [v for v, _ in ch], "labels": [t for _, t in ch],
                                      "multi": f.get("type") == "checkbox"}

    def _fetch(self, min_id, since):
        out, offset = [], 0
        while True:
            params = {"limit": PAGE, "offset": offset, "sort": "id", "filter[status][_nin]": ",".join(EXCLUDED_STATUSES),
                      "fields": "id,date_created,submission,survey.key,survey.title",
                      "filter[date_created][_gte]": since.isoformat()}
            if KEYS:
                params["filter[survey][key][_in]"] = ",".join(KEYS)
            if min_id:
                params["filter[id][_gt]"] = min_id
            page = self._get("/items/survey_submissions", params)
            out += page
            if len(page) < PAGE:
                return out
            offset += PAGE

    def _parse(self, raw, store):
        sub = raw.get("submission") or {}
        if isinstance(sub, str):
            sub = json.loads(sub or "{}")
        sv = raw.get("survey") or {}
        if not isinstance(sv, dict):
            return None
        key = sv.get("key")
        # الدرجة من حقل سؤال الرضا، أو أول قيمة بين 1 و 5 إن لم يُعرف الحقل
        field = store.fields.get(key)
        score = score_of(sub.get(field)) if field else next((s for s in map(score_of, sub.values()) if s), None)
        if not score:
            return None
        store.titles.setdefault(key, sv.get("title") or key)
        # وقت الرد = finish_time (وقت انتهاء المستجيب، من جهازه) — يُقرأ فقط ولا يُكتب في المنصة.
        # وإن لم يوجد أو كان غير صالح: وقت استلام المنصة date_created
        when = lambda v: datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(TZ)
        try:
            dt = when(sub["finish_time"])
        except (KeyError, ValueError, TypeError):
            dt = when(raw["date_created"])
        rec = {"id": raw["id"], "dt": dt, "survey": key, "score": score}
        # سؤال المتابعة: قيمة واحدة أو قائمة من قيم الخيارات، ونص "أخرى" في حقل <الحقل>-Comment
        fu = store.followups.get(key)
        v = sub.get(fu["field"]) if fu else None
        if v not in (None, "", []):
            rec["problems"] = sorted({fu["values"].index(str(x)) + 1 for x in (v if isinstance(v, list) else [v])
                                      if str(x) in fu["values"]})
            rec["other"] = str(sub.get(f'{fu["field"]}-Comment') or "")
        return rec
