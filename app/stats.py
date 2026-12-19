"""أرقام اللوحة: كل استبانة منفصلة، والرضا العام الموزون.
قاعدة الرضا: 4 و 5 = راضٍ (1)، و 1 و 2 و 3 = غير راضٍ (0). CSAT = نسبة الراضين."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from .config import FETCH_DAYS, MOCK, POLL, TIMELINE_DAYS, TZ, VIEW_DAYS
from .metrics import csat, day_label, day_start, pct, resolve_range, wcsat


def problems(rs, fu):
    """أين كانت المشكلة؟ — بين غير الراضين الذين أجابوا سؤال المتابعة (النسبة من المجيبين)."""
    ans = [r for r in rs if r["score"] <= 3 and r.get("problems")]
    c = Counter(i for r in ans for i in r["problems"])
    return {"n": len(ans), "multi": fu["multi"],
            "items": sorted(({"label": p, "n": c[i + 1], "pct": pct(c[i + 1], len(ans))} for i, p in enumerate(fu["labels"])),
                            key=lambda x: -x["n"]),
            # نصوص "أخرى": آخر 20 تعليقاً مختلفاً (المكرر يظهر مرة واحدة)، الأحدث أولاً
            "other": list(dict.fromkeys(r["other"].strip() for r in reversed(ans) if r.get("other", "").strip()))[:20]}


def survey(store, key, rs, today0, start, stop, title=None):
    """الأرقام (CSAT والإجمالي والأسباب وآخر الردود) على كل rs، والمخطط والبطاقات من start إلى stop."""
    # نسبة الرضا: للاستبانة = الراضون ÷ ردودها، وللرضا العام = موزونة بأوزان الاستبانات
    rate = wcsat if key == "all" else (lambda rs: csat([r["score"] >= 4 for r in rs]))
    n, sat = len(rs), sum(r["score"] >= 4 for r in rs)
    today = sum(r["dt"] >= today0 for r in rs)
    # المخطط: فترة حتى 4 أيام = آخر يوم فيها بالساعة (00–23)، وأطول من 4 أيام = عمود لكل يوم (h = "")
    daily = stop - start > timedelta(days=VIEW_DAYS)
    unit = lambda dt: dt.replace(hour=0 if daily else dt.hour, minute=0, second=0, microsecond=0)
    hours = defaultdict(list)
    for r in rs:
        hours[unit(r["dt"])].append(r)
    last0 = day_start(stop)
    h, end_h = (unit(start), stop) if daily else (last0, last0 + timedelta(hours=23))
    hourly = []
    while h <= end_h:
        v, s = hours[h], sum(r["score"] >= 4 for r in hours[h])
        hourly.append({"day": day_label(h, today0), "h": "" if daily else h.strftime("%H:00"),
                       "sat": s, "dis": len(v) - s, "csat": rate(v)})
        h += timedelta(days=1) if daily else timedelta(hours=1)
    # خط زمني: آخر يوم + يومان قبله (TIMELINE_DAYS) داخل الفترة، كل يوم بنسبة رضاه هو فقط،
    # من الأقدم إلى آخر يوم (اليوم آخرها = يسار الصفحة)
    days, d = [], last0
    first = max(day_start(start), last0 - timedelta(days=TIMELINE_DAYS - 1))
    while not daily and d >= first:
        v = [r for r in rs if d <= r["dt"] < d + timedelta(days=1)]
        days.insert(0, {"day": day_label(d, today0), "n": len(v), "csat": rate(v)})
        d -= timedelta(days=1)
    return {
        "key": key, "title": title or store.titles.get(key, key), "question": store.questions.get(key, ""),
        "n": n, "sat": sat, "dis": n - sat,
        "problems": problems(rs, store.followups[key]) if key in store.followups else None,
        "csat": rate(rs) or 0, "today": today,
        "hourly": hourly, "days": days, "chart_day": None if daily else day_label(last0, today0),
        "feed": [{"id": r["id"], "score": r["score"], "sat": r["score"] >= 4, "ts": int(r["dt"].timestamp() * 1000),
                  "survey": store.titles.get(r["survey"], r["survey"]),
                  # آخر 30 رداً: الصفحة تعرض 6، والبطاقة التي بلا قسم "أين كانت المشكلة؟" تملأ مساحتها بردود أكثر
                  "time": f'{day_label(r["dt"], today0)} {r["dt"]:%H:%M}'} for r in reversed(rs[-30:])],
    }


def build_stats(store, preset="", frm="", to=""):
    now = datetime.now(TZ)
    today0 = day_start(now)
    start, end = resolve_range(preset, frm, to, now, today0)
    until = end + timedelta(minutes=1) if end else None  # النهاية تشمل دقيقتها
    stop = min(end, now) if end else now
    # بدون فلتر: الأرقام تراكمية منذ البداية، والمخطط والخط الزمني للأيام الأخيرة فقط. ومع الفلتر: كلها على فترته
    active = bool(preset or frm or to)
    view = start if active else max(start, today0 - timedelta(days=VIEW_DAYS - 1))
    with store.lock:
        recs = sorted((r for r in store.records.values() if r["dt"] >= start and (not until or r["dt"] < until)),
                      key=lambda r: r["dt"])
    if not active and recs:  # بدون فلتر: لا بطاقات لأيام قبل أول رد
        view = max(view, day_start(recs[0]["dt"]))
    by = defaultdict(list)
    for r in recs:
        by[r["survey"]].append(r)
    # كل الاستبانات المعرّفة تظهر حتى قبل وصول أول رد، بترتيب SAT_SURVEYS
    keys = list(store.titles) + sorted(k for k in by if k not in store.titles)
    # الرضا العام: موزون بأوزان الاستبانات (WEIGHTS)
    return {"overall": survey(store, "all", recs, today0, view, stop, "الرضا العام"),
            "surveys": [survey(store, k, by[k], today0, view, stop) for k in keys],
            "meta": {"mock": MOCK, "fetch_days": FETCH_DAYS, "poll_seconds": POLL, "error": store.error,
                     "last_sync": f"{store.last_sync:%H:%M:%S}" if store.last_sync else None,
                     "filter": {"active": active, "preset": preset,
                                "from": f"{start:%Y-%m-%dT%H:%M}", "to": f"{end:%Y-%m-%dT%H:%M}" if end else "",
                                "min": f"{today0 - timedelta(days=FETCH_DAYS - 1):%Y-%m-%dT%H:%M}",
                                "now": f"{now:%Y-%m-%dT%H:%M}", "daily": stop - view > timedelta(days=VIEW_DAYS)}}}
