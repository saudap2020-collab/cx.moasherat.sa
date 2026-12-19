"""حساب نسبة الرضا، وفترات الفلتر، وأسماء الأيام."""
from collections import defaultdict
from datetime import datetime, timedelta

from .config import FETCH_DAYS, TZ, WEIGHTS

DAY_NAMES = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def pct(a, b):
    return round(a / b * 100) if b else 0


def csat(flags):
    """نسبة الراضين من قائمة (راضٍ = True)، أو None إن لم توجد ردود."""
    return pct(sum(flags), len(flags)) if flags else None


def wcsat(rs):
    """الرضا العام الموزون: Σ (نسبة رضا الاستبانة × وزنها) ÷ مجموع أوزان الاستبانات التي لها ردود، أو None.
    استبانة بلا ردود في الفترة لا تدخل، فتتوزع أوزان الباقي عليها بنفس النسب."""
    by = defaultdict(list)
    for r in rs:
        by[r["survey"]].append(r["score"] >= 4)
    w = {k: WEIGHTS.get(k, ("", 0))[1] for k in by}
    if not sum(w.values()):
        return None
    return round(sum(w[k] * sum(v) / len(v) for k, v in by.items()) / sum(w.values()) * 100)


def day_start(dt):
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def day_label(dt, today0):
    """اليوم، ثم اسم اليوم (الإثنين، الأحد...) لآخر 6 أيام، وبعدها التاريخ (يوم/شهر)."""
    d = (today0.date() - dt.date()).days
    return "اليوم" if d == 0 else DAY_NAMES[dt.weekday()] if d < 7 else f"{dt.day}/{dt.month}"


def resolve_range(preset, frm, to, now, today0):
    """فترة الفلتر بتوقيت الرياض: (البداية، النهاية) والنهاية None = حتى الآن (لايف).
    فترة سريعة (hour/today/yesterday/week/all) أو من/إلى بالدقيقة (YYYY-MM-DDTHH:MM)، والنهاية تشمل دقيقتها.
    بدون شيء: منذ البداية (كل الأيام المسحوبة). ولا تبدأ قبل أول يوم مسحوب."""
    floor = today0 - timedelta(days=FETCH_DAYS - 1)
    parse = lambda s: datetime.fromisoformat(s).replace(second=0, microsecond=0, tzinfo=TZ)
    try:
        a, b = {"hour": (now - timedelta(hours=1), None), "today": (today0, None),
                "yesterday": (today0 - timedelta(days=1), today0 - timedelta(minutes=1)),
                "week": (today0 - timedelta(days=6), None), "all": (floor, None),
                }.get(preset) or (parse(frm) if frm else floor, parse(to) if to else None)
    except ValueError:
        raise ValueError("صيغة التاريخ غير صحيحة")
    if b and b < a:
        raise ValueError("بداية الفترة بعد نهايتها")
    return max(a, floor), b
