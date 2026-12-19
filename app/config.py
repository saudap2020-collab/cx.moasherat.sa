"""الإعدادات: تُقرأ من متغيرات البيئة أو ملف .env (انظر .env.example)."""
import os
import pathlib
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE = pathlib.Path(__file__).resolve().parent.parent
WEB = BASE / "web"
load_dotenv(BASE / ".env")

API_URL = os.environ.get("SAT_URL", "").rstrip("/")
TOKEN = os.environ.get("SAT_TOKEN", "")
KEYS = [k.strip() for k in os.environ.get("SAT_SURVEYS", "").split(",") if k.strip()]
# داشبورد ورش الحج (/hajj-dashboard): معرّف الاستبيان في المنصة، ويمكن تغييره بـ ?survey_id= في الرابط
HAJJ_SURVEY_ID = os.environ.get("HAJJ_SURVEY_ID", "").strip()
HAJJ_SURVEY_FIELD = os.environ.get("HAJJ_SURVEY_FIELD", "").strip()
# NocoDB اللي تُقرأ منه ردود داشبورد الورش — كلها من .env (انظر .env.example)
NOCODB_URL = os.environ.get("NOCODB_URL", "").rstrip("/")
NOCODB_TABLE = os.environ.get("NOCODB_TABLE", "").strip()
NOCODB_TOKEN = os.environ.get("NOCODB_TOKEN", "").strip()
POLL = int(os.environ.get("POLL_SECONDS", "3"))
FULL_REFRESH = int(os.environ.get("FULL_REFRESH_SECONDS", "300"))
FETCH_DAYS = int(os.environ.get("FETCH_DAYS", "30"))  # كم يوماً تُسحب وتُحفظ بالذاكرة — أقصى مدى لفلتر التاريخ
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8011"))
MOCK = not TOKEN

EXCLUDED_STATUSES = ("demo", "rejected")  # حالات الردود التي لا تُحتسب، وكل الحالات الأخرى تُحتسب
# أوزان الاستبانات في الرضا العام: (الاسم المختصر، الوزن %) — s1..s3 للبيانات التجريبية
WEIGHTS = {"expocleanliness": ("نظافة الموقع", 20), "exposervicespeed": ("سرعة تقديم الخدمة", 30),
           "expostaffservice": ("تعامل الموظفين", 50),
           "s1": ("نظافة الموقع", 20), "s2": ("سرعة الخدمة", 30), "s3": ("تعامل العاملين", 50)}
TZ = ZoneInfo("Asia/Riyadh")
VIEW_DAYS = 4  # فترة أطول من 4 أيام يصير المخطط فيها باليوم بدل الساعة
TIMELINE_DAYS = 3  # الخط الزمني: آخر يوم في الفترة (اليوم) + يومان قبله
