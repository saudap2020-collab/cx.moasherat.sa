"""الردود بالذاكرة والسحب الدوري من المصدر (المنصة أو البيانات التجريبية)."""
import logging
import threading
from datetime import datetime

from .config import MOCK, TZ
from .mock import MockSource
from .platform import PlatformSource
from .stats import build_stats

log = logging.getLogger("sat_live")


class Store:
    """الردود بالذاكرة: {id: {id, dt, survey, score, [problems, other]}} + أسماء الاستبانات وأسئلتها.
    fields: حقل سؤال الرضا لكل استبانة. followups: سؤال المتابعة {field, values, labels, multi}."""

    def __init__(self, source):
        self.source = source
        self.lock = threading.Lock()
        self.records, self.titles, self.questions, self.fields, self.followups = {}, {}, {}, {}, {}
        self.last_sync = self.error = None
        self.version, self._sig = 0, None  # يزيد مع كل تغيّر في البيانات — الصفحة تراقبه وتعيد العرض فوراً
        self.sync_lock = threading.Lock()
        source.setup(self)

    def sync(self, full=False):
        """سحب من المنصة (قراءة فقط). full=True يعيد سحب كل البيانات الآن (زر التحديث) بدل انتظار السحب الكامل الدوري.
        sync_lock: سحب واحد في كل مرة، فلا يتداخل زر التحديث مع السحب الدوري."""
        with self.sync_lock:
            try:
                self.source.sync(self, full)
                self.last_sync, self.error = datetime.now(TZ), None
            except Exception as e:
                self.error = str(e)
                log.exception("فشل السحب")
            # تغيّر البيانات: ردود جديدة أو محذوفة أو تغيّر الأسئلة أو حالة الاتصال
            with self.lock:
                sig = (len(self.records), max(self.records, default=0), str(self.titles), str(self.questions),
                       str(self.followups), self.error)
            if sig != self._sig:
                self._sig, self.version = sig, self.version + 1

    def stats(self, preset="", frm="", to=""):
        """الفلتر يعمل على الردود المسحوبة بالذاكرة — لا يرسل أي طلب للمنصة."""
        return build_stats(self, preset, frm, to)


STORE = Store(MockSource() if MOCK else PlatformSource())
