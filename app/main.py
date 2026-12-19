"""تطبيق الويب: صفحة الموقع وواجهات اللوحة."""
import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime

import requests
import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import hajj
from .config import HAJJ_SURVEY_FIELD, HAJJ_SURVEY_ID, HOST, NOCODB_TABLE, NOCODB_TOKEN, NOCODB_URL, MOCK, POLL, PORT, TZ, WEB
from .store import STORE

logging.basicConfig(level="INFO", format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("sat_live")


@asynccontextmanager
async def lifespan(_app):
    if MOCK:
        log.warning("SAT_TOKEN غير معرّف في .env — تعمل اللوحة على بيانات تجريبية")

    def poll():
        while True:
            STORE.sync()
            time.sleep(POLL)
    threading.Thread(target=poll, daemon=True).start()
    yield


app = FastAPI(title="Satisfaction live dashboard", lifespan=lifespan)
# مجلدان فقط يُقدَّمان للمتصفح: static (مكتبة المخططات والخط) و assets (صور الموقع)
# لا يُقدَّم مجلد المشروع كاملاً، حتى لا يصل أحد إلى ملف .env والتوكن
app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


@app.get("/")
def index():
    """الموقع كاملاً (index.html)، ولوحة التحكم فيه تاب #dashboard.
    بدون تخزين مؤقت: المتصفح يتحقق منها كل مرة، فتظهر أي نسخة جديدة بمجرد تحديث الصفحة."""
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/hajj-dashboard", include_in_schema=False)
def hajj_dashboard():
    """داشبورد قياس الرضا عن الورش: رابط مباشر فقط، بدون أي رابط له في الموقع، ومخفي من /docs."""
    return FileResponse(WEB / "hajj_dashboard.html", headers={"Cache-Control": "no-cache", "X-Robots-Tag": "noindex"})


@app.get("/api/hajj/records", include_in_schema=False)
def hajj_records(survey_id: str = ""):
    """ردود استبيان الورش من NocoDB (survey_id من الرابط، وإلا HAJJ_SURVEY_ID)."""
    missing = [k for k, v in {"NOCODB_URL": NOCODB_URL, "NOCODB_TABLE": NOCODB_TABLE, "NOCODB_TOKEN": NOCODB_TOKEN,
                              "HAJJ_SURVEY_FIELD": HAJJ_SURVEY_FIELD}.items() if not v]
    if missing:
        raise HTTPException(503, "غير معرّف في .env: " + "، ".join(missing))
    sid = survey_id or HAJJ_SURVEY_ID
    if not hajj.valid_id(sid):
        raise HTTPException(400, "survey_id غير صالح")
    try:
        return hajj.records(sid)
    except requests.HTTPError as e:
        code = e.response.status_code
        hint = {401: "التوكن غير صحيح", 403: "التوكن ما عنده صلاحية على الجدول", 404: "معرّف الجدول غير صحيح",
                400: f"عمود {HAJJ_SURVEY_FIELD} غير موجود في الجدول", 422: f"عمود {HAJJ_SURVEY_FIELD} غير موجود في الجدول"}
        raise HTTPException(502, f"NocoDB ردّ بـ {code}: {hint.get(code, '')}".rstrip(": "))
    except requests.RequestException:
        raise HTTPException(502, "تعذّر الوصول إلى NocoDB")


@app.get("/health")
def health():
    return {"ok": STORE.error is None, "mock": MOCK, "records": len(STORE.records)}


@app.get("/api/stats")
def api_stats(preset: str = "", frm: str = Query("", alias="from"), to: str = ""):
    try:
        return STORE.stats(preset, frm, to)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/refresh")
def api_refresh():
    """زر التحديث: يعيد سحب كل البيانات من المنصة الآن (طلبات GET للمنصة فقط) ويرجع بعد انتهائه."""
    STORE.sync(full=True)
    return {"ok": STORE.error is None, "error": STORE.error, "records": len(STORE.records)}


@app.get("/api/version")
def api_version():
    """طلب خفيف تسأله الصفحة كل ثانية: هل تغيّرت البيانات؟"""
    return {"v": STORE.version, "error": STORE.error, "poll_seconds": POLL,
            "hour": f"{datetime.now(TZ):%Y-%m-%d %H}",  # بداية ساعة جديدة: يتقدّم المخطط بهدوء
            "last_sync": f"{STORE.last_sync:%H:%M:%S}" if STORE.last_sync else None}


def run():
    # بدون سجل الطلبات: الصفحة تسأل كل ثانية، فتبقى في النافذة الأخطاء والتنبيهات المهمة فقط
    uvicorn.run(app, host=HOST, port=PORT, access_log=False)
