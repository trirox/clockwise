#!/usr/bin/env python3
"""clockwise alpha — pre-enable validation harness.

Per hermes-agent skill: importlib-spec the __init__.py, call handlers with fake
payloads, look at the files they write. Runs entirely offline; audit dir is a
scratch temp dir via CLOCKWISE_AUDIT_DIR.
"""
import importlib.util
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

PLUGIN = str(Path(__file__).parent / "__init__.py")
AUDIT_DIR = tempfile.mkdtemp(prefix="cw-test-")
os.environ["CLOCKWISE_AUDIT_DIR"] = AUDIT_DIR

spec = importlib.util.spec_from_file_location("clockwise", PLUGIN)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

TZ8 = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 15, 20, 5, 0, tzinfo=TZ8)  # Tuesday 12-15, 晚上

fails = []
def check(name, cond, detail=""):
    status = "PASS" if cond else "FAIL"
    if not cond:
        fails.append((name, detail))
    print(f"[{status}] {name}" + (f"  -- {detail}" if detail and not cond else ""))

# ---------- 1. period label buckets ----------
for hour, expect_zh in [(0,"凌晨"),(5,"凌晨"),(6,"早上"),(8,"早上"),(9,"上午"),(11,"上午"),
                        (12,"中午"),(13,"下午"),(17,"下午"),(18,"傍晚"),(19,"傍晚"),(20,"晚上"),(23,"晚上")]:
    check(f"period zh h={hour}", mod._period_label(hour, "zh") == expect_zh, mod._period_label(hour,"zh"))
check("period en h=20", mod._period_label(20, "en") == "night")
check("period en h=18", mod._period_label(18, "en") == "evening")

# ---------- 2. expansion table boundaries ----------
def exp(now, loc="zh"):
    return mod._expansion(now, loc)

e = exp(NOW)
check("exp 2026-12-15 昨天", "昨天=12-14(一)" in e, e)
check("exp 2026-12-15 今天", "今天=12-15(二)" in e, e)
check("exp 2026-12-15 明天", "明天=12-16(三)" in e, e)
check("exp 2026-12-15 本周", "本周=12-14~12-20" in e, e)
check("exp 2026-12-15 上周", "上周=12-07~12-13" in e, e)
check("exp 2026-12-15 下周", "下周=12-21~12-27" in e, e)
check("exp 2026-12-15 上月", "上月=2026-11" in e, e)
check("exp 2026-12-15 去年", "去年=2025" in e, e)

ny = exp(datetime(2027, 1, 1, 10, 0, tzinfo=TZ8))  # Friday, new year
check("exp 2027-01-01 昨天跨年", "昨天=12-31(四)" in ny, ny)
check("exp 2027-01-01 上月跨年", "上月=2026-12" in ny, ny)
check("exp 2027-01-01 去年", "去年=2026" in ny, ny)
check("exp 2027-01-01 本周跨年", "本周=12-28~01-03" in ny, ny)

sun = exp(datetime(2026, 3, 1, 9, 0, tzinfo=TZ8))  # Sunday
check("exp 2026-03-01 昨天非闰", "昨天=02-28(六)" in sun, sun)
check("exp 2026-03-01 周日归本周", "本周=02-23~03-01" in sun, sun)

leap = exp(datetime(2024, 2, 29, 12, 0, tzinfo=TZ8))  # leap day, Thursday
check("exp 2024-02-29 昨天", "昨天=02-28(三)" in leap, leap)
check("exp 2024-02-29 明天", "明天=03-01(五)" in leap, leap)

jan1 = exp(datetime(2026, 1, 1, 8, 0, tzinfo=TZ8))  # Thursday
check("exp 2026-01-01 上月跨年", "上月=2025-12" in jan1, jan1)
check("exp 2026-01-01 本周跨年", "本周=12-29~01-04" in jan1, jan1)

ee = exp(NOW, "en")
check("exp en yesterday", "yesterday=12-14(Mon)" in ee, ee)
check("exp en this week", "this week; 12-14~12-20" in ee or "this week=12-14~12-20" in ee, ee)

# ---------- 3. injection build ----------
inj = mod._build_injection(NOW, "zh")
check("inj zh base", "Current local time (authoritative)" in inj and "2026-12-15 20:05:00" in inj and "Tuesday" in inj, inj)
check("inj zh period", "当前时段＝晚上" in inj, inj)
check("inj zh table", "时间展开表" in inj and "昨天=12-14(一)" in inj, inj)
check("inj zh hint", "时间词纪律" in inj and "之前/上次" in inj and "照抄权威原值" in inj, inj)
check("inj zh hint v3", "④确定答案类" in inj and "叙述从自然语气" in inj, inj)
check("inj zh hint v4", "⑤时间表述语言跟会话" in inj and "不夹英文时间词" in inj, inj)
inje = mod._build_injection(NOW, "en")
check("inj en period", "Time-of-day: night." in inje, inje)
check("inj en table", "Date expansion table" in inje, inje)
check("inj en hint fallback rung", "copy the authoritative values verbatim" in inje, inje)
check("inj en hint v3", "definitive-answer questions" in inje and "keep narration natural" in inje, inje)

# ---------- 4. deterministic checks ----------
check("wd correct zh", mod._check_weekday("决定2026-12-15星期二生效", NOW) == [])
h = mod._check_weekday("决定2026-12-15星期一生效", NOW)
check("wd wrong zh flagged", len(h) == 1 and h[0]["type"] == "weekday_mismatch", str(h))
check("wd correct full-cn", mod._check_weekday("2026年12月15日 Tuesday 生效", NOW) == [])
h = mod._check_weekday("2026年12月16日 Tuesday 上线", NOW)  # 12-16 is Wed
check("wd wrong en flagged", len(h) == 1, str(h))
h = mod._check_weekday("12月16日 星期二上线", NOW)  # 12-16 Wed, written 星期二
check("wd md-form wrong flagged", len(h) == 1, str(h))
check("wd no date no check", mod._check_weekday("星期一开会", NOW) == [])  # no adjacent date → no verdict

check("rel correct yesterday", mod._check_relative("昨天(12月14日)的会议改了方案", NOW) == [])
h = mod._check_relative("昨天(12月13日)的会议改了方案", NOW)
check("rel wrong yesterday flagged", len(h) == 1 and h[0]["type"] == "relative_date_mismatch", str(h))
check("rel correct tomorrow", mod._check_relative("明天(12月16日)上线", NOW) == [])
h = mod._check_relative("明天(12月17日)上线", NOW)
check("rel wrong tomorrow flagged", len(h) == 1, str(h))
check("rel bare no date", mod._check_relative("昨天的会", NOW) == [])
check("rel today correct", mod._check_relative("今天(12月15日)的会", NOW) == [])
h = mod._check_relative("今天(12月14日)的会", NOW)
check("rel today wrong flagged", len(h) == 1, str(h))
check("rel no cross-contamination", mod._check_relative("从昨天(12月14日)到今天还没完", NOW) == [])
check("rel today-suffix wrong flagged", len(mod._check_relative("决定今天(12月16日)复查", NOW)) == 1)

check("now correct hhmm", mod._check_now_claim("现在是20:05，继续", NOW) == [])
h = mod._check_now_claim("现在是08:00，继续", NOW)
check("now wrong flagged", len(h) == 1 and h[0]["type"] == "now_claim_off", str(h))
check("now period-adjust 晚上8点", mod._check_now_claim("现在是晚上8点", NOW) == [])
h = mod._check_now_claim("现在是下午3点", NOW)
check("now period-adjust wrong flagged", len(h) == 1, str(h))
check("now drift tolerance 25min", mod._check_now_claim("现在是19:45", NOW.replace(minute=5)) == [])  # 20min off < 30
check("now not-a-claim", mod._check_now_claim("日志显示20:05重启", NOW) == [])

# ---------- 5. census + scan ----------
c = mod._census("之前提到的问题，最近我们讨论过，昨天又提了一次")
check("census neutral", c["neutral_anchor"] == 1, str(c))
check("census dist", c["dist_claiming"] == 1, str(c))
check("census rel", c["relative_all"] >= 2, str(c))
c0 = mod._census("纯文本，没有任何时间内容")
check("census zero", sum(c0.values()) == 0, str(c0))

mod._LAST_INJECTION["s1"] = NOW
check("scan zero-hit returns None", mod._scan("没有任何时间内容的回复", "s1") is None)
r = mod._scan("昨天(12月13日)的会开了，2026-12-15 星期一继续", "s1")
check("scan finds 2 hard", r is not None and len(r["checks"]) == 2, str(r))

# ---------- 5b. definitive-answer soft signal (trirox 20:12「还有多少天」类) ----------
r = mod._scan("还有 4 天（今天 12-15，12-19 结转）", "s9", "我的主腿账单还有多少天？")
check("definitive answered → no soft", r is None or len(r["soft"]) == 0, str(r))
r = mod._scan("快到期了，之前提过", "s9", "我的主腿账单还有多少天？")
check("definitive vague → soft", r is not None and len(r["soft"]) == 1 and r["checks"] == [], str(r))
r = mod._scan("昨天开了会", "s9", "今天天气怎么样？")
check("non-definitive question → no soft", r is None or len(r.get("soft", [])) == 0, str(r))
r = mod._scan("4 days left (Dec 15 → Dec 19)", "s9", "how many days left on the bill?")
check("definitive en answered", r is None or len(r["soft"]) == 0, str(r))
r = mod._scan("soon", "s9", "how many days left on the bill?")
check("definitive en vague → soft", r is not None and len(r["soft"]) == 1, str(r))
r = mod._scan("每月 19 号结转", "s9", "账单什么时候到期？")
check("definitive 号-form answered", r is None or len(r["soft"]) == 0, str(r))

# ---------- 6. handlers end-to-end ----------
class FakeCtx:
    def __init__(self): self.hooks = {}
    def register_hook(self, ev, fn): self.hooks[ev] = fn

ctx = FakeCtx()
mod.register(ctx)
check("register both hooks", set(ctx.hooks) == {"pre_llm_call", "post_llm_call"}, str(set(ctx.hooks)))

pre = ctx.hooks["pre_llm_call"](session_id="live-1")
check("pre returns context", isinstance(pre, dict) and "context" in pre, str(pre)[:80])
_loc = mod._resolve_locale()
if _loc == "zh":
    check("pre context has table (zh)", "时间展开表" in pre["context"] and "昨天=" in pre["context"] and "今天=" in pre["context"], pre["context"][:120])
else:
    check("pre context has table (en)", "Date expansion table" in pre["context"] and "yesterday=" in pre["context"] and "today=" in pre["context"], pre["context"][:120])

audit_file = Path(AUDIT_DIR) / f"audit-{datetime.now().strftime('%Y-%m')}.jsonl"
ctx.hooks["post_llm_call"](assistant_response="", session_id="live-1", model="m")
check("post empty → no write", not audit_file.exists())
ctx.hooks["post_llm_call"](assistant_response=None, session_id="live-1", model="m")
check("post None → no raise", True)
ctx.hooks["post_llm_call"](assistant_response="昨天(12月13日)的会开了", session_id="live-1", model="m")
check("post hard-error → write", audit_file.exists())
if audit_file.exists():
    rec = json.loads(audit_file.read_text().strip().splitlines()[-1])
    check("audit record shape", rec["session_id"] == "live-1" and rec["n_hard"] == 1 and rec["checks"][0]["type"] == "relative_date_mismatch", json.dumps(rec, ensure_ascii=False)[:200])
ctx.hooks["post_llm_call"](assistant_response="纯文本无时间", session_id="live-1", model="m")
n_lines = len(audit_file.read_text().strip().splitlines()) if audit_file.exists() else 0
check("post zero-hit → no new write", n_lines == 1, f"lines={n_lines}")

# ---------- 7. locale resolution ----------
os.environ.pop("CLOCKWISE_LOCALE", None)
_shipped = json.load(open(Path(PLUGIN).parent / "config.json")).get("locale") or "en"
check(f"locale resolution = shipped config ({_shipped})", mod._resolve_locale() == _shipped)
_other = "zh" if _shipped == "en" else "en"
os.environ["CLOCKWISE_LOCALE"] = _other
check(f"env override wins (={_other})", mod._resolve_locale() == _other)
os.environ.pop("CLOCKWISE_LOCALE")

print()
if fails:
    print(f"RESULT: {len(fails)} FAILURES")
    for name, detail in fails:
        print(f"  FAIL {name}: {detail}")
    sys.exit(1)
print("RESULT: ALL PASS")
