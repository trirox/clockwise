"""clockwise (对表) — complete per-turn time mechanism for Hermes Agent (alpha).

Namesake: Heraclitus DK B30 — πῦρ ἀείζωον, ἁπτόμενον μέτρα καὶ ἀποσβεννύμενον
μέτρα: ever-living fire, kindled and extinguished in measures. The clock is
re-lit every turn (prevent); speech is held to its measures (discipline); the
audit is the Erinyes who find out (DK B94: ὁ ἥλιος οὐχ ὑπερβήσεται μέτρα…).

Layering (alpha = prevent + account; catch deferred pending audit data):
  prevent  pre_llm_call    authoritative time + period token + precomputed date
                           expansion table + time-word discipline hint, so the
                           correct value is a token to copy, not a computation
                           or a sample to get wrong.
  account  post_llm_call   scan the final response for time expressions, run
                           deterministic checks (weekday-vs-date arithmetic,
                           relative-word-vs-table, now-claims), append a JSONL
                           audit record. Observer only: never blocks, never
                           rewrites, never writes on a zero-hit turn.
  catch    transform_llm_output  NOT in alpha — gated on audit error rates.

Locale-aware: English is the neutral default; zh ships as a label table.
Adding a locale = adding one entry to each label dict + one hint string.
Config: plugin-local config.json ships {"locale": "en"} (neutral default;
zh is an opt-in row); env CLOCKWISE_LOCALE overrides. Audit dir:
profile-scoped get_hermes_home()/logs/clockwise/audit-YYYY-MM.jsonl;
shared output is an explicit opt-in via env CLOCKWISE_AUDIT_DIR.

Failure policy: every handler is wrapped; pre_llm_call fails open (None on
error — the turn proceeds without injection rather than dying), post_llm_call
fails silent. Zero dependencies (stdlib only).
"""

import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

_VERSION = "0.2.2-alpha"

# ---------------------------------------------------------------- locales

_PERIOD_BUCKETS = ((0, 5), (6, 8), (9, 11), (12, 12), (13, 17), (18, 19), (20, 23))

_PERIOD_LABELS = {
    "en": ("late night", "early morning", "morning", "noon",
           "afternoon", "evening", "night"),
    "zh": ("凌晨", "早上", "上午", "中午", "下午", "傍晚", "晚上"),
}

_WEEKDAY_EN = ("Monday", "Tuesday", "Wednesday", "Thursday",
               "Friday", "Saturday", "Sunday")
_WEEKDAY_EN_SHORT = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_WEEKDAY_ZH_SHORT = "一二三四五六日"  # index 0=Mon .. 6=Sun; 天 is an alias of 日

_HINTS = {
    "en": ("Time-word discipline: (1) distance-claiming words (back then / last year / "
           "recently / just now / a few days ago) must be checked against the table; "
           "when unverifiable, say 'before / earlier / last time'; (2) when precision "
           "matters or you are unsure, copy the authoritative values verbatim (injected "
           "clock / table dates) — copying involves no judgment, hence no error; "
           "(3) keep narration natural — table-checked 'yesterday / tomorrow' are fine, "
           "no need to stamp absolute times everywhere; (4) definitive-answer questions "
           "(how many days left / deadline / expiry) require an exact number: authoritative "
           "today + deadline date, both endpoints stated; if the deadline is not on record, "
           "say so — never estimate."),
    "zh": ("时间词纪律：①距离词（当年/去年/前年/最近/刚才/前几天）须对表核过才用，"
           "核不了说「之前/上次」；②需精确或拿不准＝照抄权威原值（注入时刻/表内日期）"
           "——照抄零判断即零错；③叙述从自然语气，对过表的昨天/明天直接用，不必句句绝对；"
           "④确定答案类（还有几天/截止/到期/有效期）＝算出确定数：权威今天＋截止日、"
           "两端写死，截止日查不到就说查不到、不估。刚才限数分钟内、最近限本周内。"
           "⑤时间表述语言跟会话：中文叙述用中文时间词（以前/之前/上次），不夹英文时间词（如 earlier/before）。"),
}

_TABLE_KEYS = {
    "en": ("yesterday", "today", "tomorrow", "last week", "this week",
           "next week", "last month", "this month", "last year"),
    "zh": ("昨天", "今天", "明天", "上周", "本周", "下周", "上月", "本月", "去年"),
}


def _resolve_locale():
    env = os.environ.get("CLOCKWISE_LOCALE")
    if env in _PERIOD_LABELS:
        return env
    try:
        cfg = json.loads((Path(__file__).parent / "config.json").read_text(encoding="utf-8"))
        loc = cfg.get("locale")
        if loc in _PERIOD_LABELS:
            return loc
    except Exception:
        pass
    return "en"


def _period_label(hour, locale):
    labels = _PERIOD_LABELS.get(locale) or _PERIOD_LABELS["en"]
    for i, (lo, hi) in enumerate(_PERIOD_BUCKETS):
        if lo <= hour <= hi:
            return labels[i]
    return labels[-1]


# ---------------------------------------------------------------- injection

def _expansion(now, locale):
    """Precomputed date expansion. ISO weeks (Monday start)."""
    d = now.date()
    zh = locale == "zh"
    keys = _TABLE_KEYS["zh" if zh else "en"]
    this_mon = d - timedelta(days=d.weekday())

    def fmt(x):
        return x.strftime("%m-%d")

    def wd(x):
        i = x.weekday()
        return _WEEKDAY_ZH_SHORT[i] if zh else _WEEKDAY_EN_SHORT[i]

    yest, tmrw = d - timedelta(days=1), d + timedelta(days=1)
    prev_month_end = d.replace(day=1) - timedelta(days=1)
    vals = (
        f"{fmt(yest)}({wd(yest)})",
        f"{fmt(d)}({wd(d)})",
        f"{fmt(tmrw)}({wd(tmrw)})",
        f"{fmt(this_mon - timedelta(days=7))}~{fmt(this_mon - timedelta(days=1))}",
        f"{fmt(this_mon)}~{fmt(this_mon + timedelta(days=6))}",
        f"{fmt(this_mon + timedelta(days=7))}~{fmt(this_mon + timedelta(days=13))}",
        prev_month_end.strftime("%Y-%m"),
        d.strftime("%Y-%m"),
        str(d.year - 1),
    )
    sep = " " if zh else "; "
    return sep.join(f"{k}={v}" for k, v in zip(keys, vals))


def _build_injection(now, locale):
    zh = locale == "zh"
    base = ("Current local time (authoritative): "
            + now.strftime("%Y-%m-%d %H:%M:%S")
            + " " + _WEEKDAY_EN[now.weekday()]
            + " " + now.strftime("%z"))
    label = _period_label(now.hour, locale)
    if zh:
        period = f"当前时段＝{label}（相对时间词照此）。"
    else:
        period = f"Time-of-day: {label}."
    table_head = "时间展开表：" if zh else "Date expansion table: "
    sep = "。" if zh else ". "
    return f"{base}{sep}{period}\n{table_head}{_expansion(now, locale)}\n{_HINTS['zh' if zh else 'en']}"


# ---------------------------------------------------------------- scanning

# dates (both locales scanned regardless of active locale — replies mix zh+en)
_RE_DATE_FULL = re.compile(r"(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})日?")
_RE_DATE_MD = re.compile(r"(?<![\d年月/.\-])(\d{1,2})月(\d{1,2})日")
_RE_WD_ZH = re.compile(r"(?:星期|周)([一二三四五六日天])")
_RE_WD_EN = re.compile(r"\b(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b", re.I)

_REL_ZH_ALL = re.compile(r"昨天|前天|明天|后天|今天|今日|上周|下周|本月|上月|今年|去年|前年|当年|最近|近期|刚才|刚刚|前几天|此前|之前|上次")
_DIST_ZH = re.compile(r"当年|去年|前年|最近|近期|刚才|刚刚|前几天")
_NEUTRAL_ZH = re.compile(r"此前|之前|上次")
_PERIOD_ZH = re.compile(r"凌晨|早上|上午|中午|下午|傍晚|晚上")
_REL_EN_ALL = re.compile(r"\b(yesterday|the day before yesterday|tomorrow|today|last week|next week|this month|last month|recently|lately|just now|earlier|previously|before|last time|back then|a few days ago|a while ago)\b", re.I)
_DIST_EN = re.compile(r"\b(back then|last year|the year before last|recently|lately|just now|a few days ago|a while ago)\b", re.I)
_NEUTRAL_EN = re.compile(r"\b(earlier|previously|last time|before)\b", re.I)
_PERIOD_EN = re.compile(r"\b(midnight|dawn|morning|forenoon|noon|afternoon|evening|night|twilight)\b", re.I)

_RE_NOW_ZH = re.compile(r"(?:现在是|当前时间是?|此刻是|现在时间)\s*(凌晨|早上|上午|中午|下午|傍晚|晚上|晚)?\s*(\d{1,2})\s*[点:：时]\s*(\d{0,2})")
_RE_NOW_EN = re.compile(r"\b(?:now is|it is|current time is|the time is)\s*(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\b", re.I)

# Definitive-answer questions (trirox 20:12「还有多少天」类): question demands an
# exact number, response contains no number/date → SOFT flag (census-grade signal,
# human-reviewed in the observation window; never blocks, never rewrites).
_RE_DEFINITIVE_Q_ZH = re.compile(r"还有(多少|几)|还有多久|截止|到期|有效期|续费")
_RE_DEFINITIVE_Q_EN = re.compile(r"\b(how many days|deadline|due date|expires?|expiry|renewal)\b", re.I)
_RE_ANSWER_EXACT = re.compile(r"\d+\s*(天|日|周|个月|小时|分钟)|\d{1,2}\s*[号日]|\d{1,2}[-月]\d{1,2}|\d{4}-\d{2}-\d{2}|\d+\s*(days?|weeks?|hours?|months?)\b|\d{1,2}/\d{1,2}", re.I)

_REL_OFFSET_ZH = {"昨天": -1, "前天": -2, "今天": 0, "今日": 0, "明天": 1, "后天": 2}
_REL_OFFSET_EN = {"yesterday": -1, "the day before yesterday": -2, "today": 0, "tomorrow": 1}
_ZH_WD_IDX = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
_EN_WD_IDX = {w.lower(): i for i, w in enumerate(_WEEKDAY_EN)}


def _parse_ymd(y, m, d):
    try:
        return datetime(y, m, d).date()
    except ValueError:
        return None


def _resolve_md(m, d, now_date):
    """Year-less M月D日: try now.year±1, pick the candidate closest to now."""
    cands = [dt for dt in (_parse_ymd(y, m, d) for y in (now_date.year - 1, now_date.year, now_date.year + 1)) if dt]
    if not cands:
        return None
    return min(cands, key=lambda dt: abs((dt - now_date).days))


def _iter_dates(text, now_date):
    """Yield (match, resolved_date) for every parseable date mention."""
    for m in _RE_DATE_FULL.finditer(text):
        dt = _parse_ymd(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if dt:
            yield m, dt
    for m in _RE_DATE_MD.finditer(text):
        dt = _resolve_md(int(m.group(1)), int(m.group(2)), now_date)
        if dt:
            yield m, dt


def _check_weekday(text, now):
    """Deterministic: weekday token adjacent to a date must match the real weekday."""
    hard = []
    now_date = now.date()
    for m, dt in _iter_dates(text, now_date):
        window = text[max(0, m.start() - 16):m.end() + 16]
        wz = _RE_WD_ZH.search(window)
        if wz:
            idx = _ZH_WD_IDX.get(wz.group(1))
            if idx is not None and idx != dt.weekday():
                hard.append({"type": "weekday_mismatch", "span": wz.group(0),
                             "found": f"{dt.isoformat()} 写作{wz.group(0)}",
                             "expected": f"星期{_WEEKDAY_ZH_SHORT[dt.weekday()]}",
                             "note": "deterministic calendar check"})
            continue
        we = _RE_WD_EN.search(window)
        if we:
            idx = _EN_WD_IDX.get(we.group(1).lower())
            if idx is not None and idx != dt.weekday():
                hard.append({"type": "weekday_mismatch", "span": we.group(1),
                             "found": f"{dt.isoformat()} as {we.group(1)}",
                             "expected": _WEEKDAY_EN[dt.weekday()],
                             "note": "deterministic calendar check"})
    return hard


def _check_relative(text, now):
    """Deterministic: relative word with a FOLLOWING date must equal table value.
    Suffix-only window: a date BEFORE the word belongs to another clause —
    scanning it would false-positive (从昨天(12月14日)到今天). Prefix dates are
    left to census (precision over recall in alpha)."""
    hard = []
    now_date = now.date()
    pairs = list(_REL_OFFSET_ZH.items()) + [(k, v) for k, v in _REL_OFFSET_EN.items()]
    for kw, off in pairs:
        for m in re.finditer(re.escape(kw), text, re.I):
            window = text[m.end():m.end() + 16]
            expected = now_date + timedelta(days=off)
            for dm, dt in _iter_dates(window, now_date):
                if dt != expected:
                    hard.append({"type": "relative_date_mismatch", "span": kw,
                                 "found": f"{kw}后日期={dt.isoformat()}",
                                 "expected": expected.isoformat(),
                                 "note": f"{kw}=now{off:+d}d (table)"})
    return hard


def _check_now_claim(text, injected_now):
    """Now-claims checked against the actually-injected time; >30min off = hard."""
    hard = []
    base = injected_now or datetime.now().astimezone()
    for m in _RE_NOW_ZH.finditer(text):
        pw, h, mi = m.group(1), int(m.group(2)), int(m.group(3) or 0)
        if h > 23 or mi > 59:
            continue
        if pw in ("下午", "傍晚", "晚上", "晚") and h < 12:
            h += 12
        claimed = base.replace(hour=h, minute=mi, second=0, microsecond=0)
        diff_min = abs((claimed - base).total_seconds()) / 60.0
        if diff_min > 30:
            hard.append({"type": "now_claim_off", "span": m.group(0),
                         "found": f"{h:02d}:{mi:02d}",
                         "expected": base.strftime("%H:%M") + "±30min",
                         "note": "generation-time drift covered by tolerance"})
    for m in _RE_NOW_EN.finditer(text):
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        ap = (m.group(3) or "").replace(".", "").lower()
        if h > 23 or mi > 59:
            continue
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        claimed = base.replace(hour=h, minute=mi, second=0, microsecond=0)
        diff_min = abs((claimed - base).total_seconds()) / 60.0
        if diff_min > 30:
            hard.append({"type": "now_claim_off", "span": m.group(0),
                         "found": f"{h:02d}:{mi:02d}",
                         "expected": base.strftime("%H:%M") + "±30min",
                         "note": "generation-time drift covered by tolerance"})
    return hard


def _census(text):
    def cnt(rx):
        return len(rx.findall(text))
    return {
        "dates": len(list(_iter_dates(text, datetime.now().date()))) if _RE_DATE_FULL.search(text) or _RE_DATE_MD.search(text) else 0,
        "dist_claiming": cnt(_DIST_ZH) + cnt(_DIST_EN),
        "neutral_anchor": cnt(_NEUTRAL_ZH) + cnt(_NEUTRAL_EN),
        "relative_all": cnt(_REL_ZH_ALL) + cnt(_REL_EN_ALL),
        "period": cnt(_PERIOD_ZH) + cnt(_PERIOD_EN),
    }


def _scan(text, session_id, user_message=""):
    """Return audit payload dict, or None when the response has no time content."""
    now = datetime.now().astimezone()
    inj = _LAST_INJECTION.get(session_id)
    census = _census(text)
    checks = []
    checks += _check_weekday(text, now)
    checks += _check_relative(text, inj or now)
    checks += _check_now_claim(text, inj)
    soft = []
    if user_message and (_RE_DEFINITIVE_Q_ZH.search(user_message) or _RE_DEFINITIVE_Q_EN.search(user_message)):
        if not _RE_ANSWER_EXACT.search(text):
            soft.append({"type": "definitive_answer_soft",
                         "note": "问句要确定答案（还有几天/截止/到期/有效期），答句未见数字或日期"})
    if not checks and not soft and not any(census.values()):
        return None  # zero-hit: no write (noise discipline)
    return {"checks": checks, "soft": soft, "census": census}


# ---------------------------------------------------------------- audit sink

def _audit_dir():
    """Audit sink: shared output is an explicit opt-in (env CLOCKWISE_AUDIT_DIR);
    the default is the profile-scoped Hermes home, so multi-profile setups
    never mix session records into one file."""
    env = os.environ.get("CLOCKWISE_AUDIT_DIR")
    if env:
        return Path(env)
    try:
        from hermes_constants import get_hermes_home
        return get_hermes_home() / "logs" / "clockwise"
    except Exception:
        # Platform package absent (standalone harness): fall back to process env.
        home = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
        return home / "logs" / "clockwise"


def _audit_append(record):
    d = _audit_dir()
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"audit-{datetime.now().strftime('%Y-%m')}.jsonl"
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- hooks

_LAST_INJECTION = {}  # session_id -> aware datetime of the most recent injection


def _on_pre_llm_call(session_id="", **_):
    try:
        now = datetime.now().astimezone()
        if session_id:
            _LAST_INJECTION[session_id] = now
        return {"context": _build_injection(now, _resolve_locale())}
    except Exception:
        return None  # fail open: turn proceeds without injection


def _on_post_llm_call(assistant_response="", session_id="", model="", user_message="", **_):
    try:
        if not assistant_response:
            return
        found = _scan(assistant_response, session_id, user_message)
        if found is None:
            return
        record = {
            "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
            "session_id": session_id,
            "model": model,
            "version": _VERSION,
            "resp_chars": len(assistant_response),
            "n_hard": len(found["checks"]),
            "n_soft": len(found["soft"]),
            **found,
        }
        _audit_append(record)
    except Exception:
        return  # observer: never raise into the turn


def register(ctx):
    ctx.register_hook("pre_llm_call", _on_pre_llm_call)
    ctx.register_hook("post_llm_call", _on_post_llm_call)
