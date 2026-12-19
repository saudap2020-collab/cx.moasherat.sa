"""البيانات التجريبية: تُستخدم حين لا يوجد SAT_TOKEN، وتُضاف لها ردود جديدة مع كل سحب."""
import random
from datetime import datetime, timedelta

from .config import FETCH_DAYS, TZ
from .metrics import day_start

# الاستبانات: (المفتاح، الاسم المختصر، السؤال، أوزان الدرجات 1..5، الردود يومياً)
SURVEYS = [("s1", "نظافة الموقع", "ما مدى رضاك عن نظافة الموقع؟", (3, 4, 10, 33, 50), 420),
           ("s2", "سرعة الخدمة", "ما مدى رضاك عن سرعة الخدمة؟", (5, 7, 15, 35, 38), 360),
           ("s3", "تعامل العاملين", "ما مدى رضاك عن تعامل العاملين؟", (14, 16, 24, 28, 18), 300)]
# سؤال المتابعة "أين كانت المشكلة؟" (اختيار متعدد) — يظهر لمن أجاب 3 فأقل في سؤال تعامل العاملين
PROBLEMS = ["أسلوب الموظف", "عدم الاهتمام أو التجاهل", "عدم وضوح المعلومات أو التوجيه",
            "عدم الكفاءة أو ضعف المعرفة", "عدم الالتزام بالإجراءات", "أخرى"]
PROBLEM_WEIGHTS = (30, 25, 20, 12, 8, 5)
OTHER = ["طول الانتظار عند الاستقبال", "لم يتم الرد على الاستفسار", "التحويل بين أكثر من موظف"]
HOUR_WEIGHTS = [1, 1, 0, 0, 0, 1, 2, 4, 6, 8, 9, 9, 7, 6, 6, 7, 8, 10, 11, 11, 10, 8, 5, 3]


class MockSource:
    def __init__(self):
        self.rng, self.next_id = random.Random(7), 1

    def setup(self, store):
        store.titles = {k: t for k, t, *_ in SURVEYS}
        store.questions = {k: q for k, _, q, *_ in SURVEYS}
        store.followups = {"s3": {"labels": PROBLEMS, "multi": True}}

    def sync(self, store, full=False):
        now = datetime.now(TZ)
        with store.lock:
            if not store.records:  # أول مرة: الأيام كاملة موزعة حسب ساعات اليوم
                rows = []
                for day in range(FETCH_DAYS):
                    d0 = day_start(now - timedelta(days=day))
                    for key, _, _, w, per_day in SURVEYS:
                        for _ in range(int(self.rng.gauss(per_day, per_day * .15))):
                            dt = d0 + timedelta(hours=self.rng.choices(range(24), HOUR_WEIGHTS)[0],
                                                seconds=self.rng.randint(0, 3599))
                            if dt <= now:
                                rows.append((dt, key, w))
                recs = [self._record(k, w, dt) for dt, k, w in sorted(rows)]
            else:  # بعدها: 0 إلى 3 ردود جديدة مع كل سحب
                recs = []
                for _ in range(self.rng.choice((0, 0, 1, 1, 2, 3))):
                    key, _, _, w, _ = self.rng.choices(SURVEYS, [s[4] for s in SURVEYS])[0]
                    recs.append(self._record(key, w, now))
            store.records.update({r["id"]: r for r in recs})

    def _record(self, key, w, dt):
        self.next_id += 1
        rec = {"id": self.next_id, "dt": dt, "survey": key, "score": self.rng.choices(range(1, 6), w)[0]}
        if key == "s3" and rec["score"] <= 3:  # سؤال المتابعة: خيار أو خياران
            picked = set()
            while len(picked) < self.rng.choices((1, 2), (70, 30))[0]:
                picked.add(self.rng.choices(range(1, 7), PROBLEM_WEIGHTS)[0])
            rec["problems"] = sorted(picked)
            rec["other"] = self.rng.choice(OTHER) if 6 in picked else ""
        return rec
