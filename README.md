# Clockwise · 对表

> ποταμοῖσι τοῖσιν αὐτοῖσιν ἐμβαίνουσιν
> καὶ ἴδια ὕδατα ἐπιρρεῖ.
> "On those stepping into the same rivers, other
> and still other waters flow."
> — Heraclitus, DK B91
>
> κόσμον τόνδε… πῦρ ἀείζωον, ἁπτόμενον μέτρα καὶ ἀποσβεννύμενον μέτρα.
> "This world-order… was ever-living fire, kindling in measures and being
> extinguished in measures."
> — Heraclitus, DK B30
>
> ὁ ἥλιος οὐχ ὑπερβήσεται μέτρα· εἰ δὲ μή, ἐρινύες μιν δίκης ἐπίκουροι
> ἐξευρήσουσιν.
> "The sun will not overstep his measures; if he does, the Erinyes, helpers
> of Justice, will find him out."
> — Heraclitus, DK B94
>
> *Translations: commonly cited renderings (the river fragment and the
> "common account" line are common renderings of DK B91 and B1; B30 after
> Laks & Most 2016 / Burnet; B94 after the standard English versions).
> Greek after the Diels–Kranz citations
> as reproduced in secondary sources; fragment numbers as commonly cited —
> editions vary slightly; the DK critical edition itself was not consulted for
> this README.*

## You and your agent are in the same river of time

When it says 「明天」, you need it to mean the same tomorrow you mean.
Plans, deadlines, 「以前那次」— everything you two share stands on that.
Two minds, one now.

Plato later reported him: no man ever steps in the same river twice. For
two companions in time the remedy is precise — the waters may run new
every turn; the river must stay the same river.

Sharing a time reference frame is not a technical convenience. It is an old
human need — as old as the practice of syncing watches so the ship's log and
the harbor clock agree about what day it is. **对表 (duìbiǎo)** is that
practice: to align one's watch against a standard. Two watches cannot tell
you the time; they can only tell you whether they agree.

An agent without a shared clock is two watches that were never synced. It
has words for time and no standard, so its 「今天」 drifts with the prompt
cache, the context window, the handoff. Not malice — the companion was
simply never told what time it is.

**Clockwise** re-lights the shared standard every turn, so the two of you
are always in the same now. That is the whole need; everything below is
how it is kept.

## The three layers

| Fragment | Layer | Hook | What it does |
|---|---|---|---|
| πῦρ ἀείζωον — ever-living fire | **Prevent** | `pre_llm_call` | The shared standard, re-fetched every turn (immune to cache, compression, handoff): authoritative clock + period-of-day token + precomputed date expansion table (yesterday/today/tomorrow/weeks/month/last year) + the discipline hint. The right value becomes a token to copy — copying beats computing, and copying beats sampling. |
| μέτρα — the measures | **Discipline** (carried in the injection) | — | The ladder below: what you two may say about time, agreed in advance. |
| ἐρινύες… ἐξευρήσουσιν — the Erinyes find him out | **Account** | `post_llm_call` | The ledger checks what was said against the standard: weekday-vs-date arithmetic, relative-word-vs-table agreement, now-claims vs the injected clock (±30 min), a soft signal for definitive-answer questions. JSONL audit at the profile-scoped hermes home (`logs/clockwise/`; a shared location only via explicit `CLOCKWISE_AUDIT_DIR` opt-in). Observer-only: never blocks, never rewrites, silent on zero-hit turns. The ledger does not punish; it finds out — it keeps the companion to their word about time. |

A fourth layer — **Catch** (`transform_llm_output`, the only output-rewrite
channel) — is deliberately absent in alpha. Enforcement is earned by audit
data, not assumed: if the ledger shows residual hard errors, the gate goes
on; if it shows none, the gate never earns its false-positive risk.

## How it began

It began on 2026-09-27 as a 102-character shell hook that prepended the
current time to every turn. It ran for two and a half months — through model
swaps, engine migrations, context compressions — with zero quality
incidents. The minimal shared clock worked. What remained was the other
half of the need: *discipline* (what may be said about time) and
*accountability* (who checks what was said). Heraclitus supplies both — the
fire that kindles in measures (B30), and the ones who find out when the
measures are overstepped (B94). The audit layer's callsign is **Erinyes**.

And his first fragment names the need itself: the account (logos) is
common, though most live as if each had a private one (B1). The ledger is
that common account made mechanical — the two of you never keep separate
books.

The philosophical handle for the whole is **活火** — ever-living fire: a
standard that is not stored once and trusted forever, but re-lit every turn.

## Proof, not promises — the observation window

The alpha ran a pre-registered observation window: 2026-12-16 → 12-24
(early-closed: its 300-turn gate passed on day 5), across **two independent
agent instances** — the author's, and a second agent running as a separate
measurement source (same plugin, same version, independently configured).

- **550 turns** (411 + 139) logged, **zero hard errors** in the ledger
  (weekday-vs-date, relative-word-vs-table, now-claims ±30 min).
- **One real bug, found by the human**: time words leaked across languages —
  a Chinese conversation got "earlier" where 以前 belonged. The ledger had
  caught nothing because nothing was *wrong*; the human caught the *style*.
  The companion had slipped out of the shared language, if not the shared
  time. Fixed the same day (v0.2.1, clause ⑤: language follows the
  conversation), verifiable in the audit log's version field.
- **Census against a pre-plugin baseline** (400 messages / 183K chars):
  relative time words +63%, dates +40% — the discipline made time language
  *more* present, not timid; no over-anchoring runaway.

The division of labor this revealed became the design: **the human is the
sensor, the ledger is the auditor.** Both serve the same river.

## The discipline ladder (zh shown; the en equivalent ships by default)

1. Distance-claiming words (当年 / 去年 / 前年 / 最近 / 刚才 / 前几天) are usable only after checking the expansion table.
2. Unverifiable → distance-neutral words (之前 / 上次 / earlier / last time) — they assert sequence, not distance.
3. Precision needed, or in doubt → copy the authoritative values verbatim (injected clock / table dates). Copying involves no judgment, hence no error.
4. Narration stays natural — table-checked 昨天/明天 are fine; no need to stamp absolute times everywhere.
5. Definitive-answer questions (还有几天 / 截止 / 到期 / 有效期) require an exact number: authoritative today + deadline date, both endpoints stated. If the deadline is not on record, say so — never estimate.
6. Time words follow the conversation's language — a Chinese reply says 以前/之前, never "earlier"; an English reply says the reverse. (Clause ⑤, added by the bug above.)

## What the injection looks like (zh locale sample)

```
Current local time (authoritative): 2026-12-15 20:18:19 Tuesday +0800。当前时段＝晚上（相对时间词照此）。
时间展开表：昨天=12-14(一) 今天=12-15(二) 明天=12-16(三) 上周=12-07~12-13 本周=12-14~12-20 下周=12-21~12-27 上月=2026-11 本月=2026-12 去年=2025
时间词纪律：①距离词…②照抄权威原值…③叙述从自然语气…④确定答案类…⑤语言跟会话…
```

Ephemeral, user-message side, prompt-cache safe. One `pre_llm_call` hook, zero
dependencies (stdlib only), single `__init__.py`.

## Install

Once listed in the catalog:

```
hermes plugins install clockwise --enable
```

Manually: copy this directory to `~/.hermes/plugins/clockwise/`, then
`hermes plugins enable clockwise`.

## Token cost — read before enabling on metered models

Not everyone runs local models. If your provider charges per token, the
injection is a recurring cost on **every LLM call**: a simple chat turn pays
once; a tool-heavy turn pays per call (the injection is ephemeral and re-sent
with each call, not persisted in history).

Per-call prompt cost, measured below: **+293 tokens (zh) / +306 (en)** — a
fixed tax on every LLM call, not one-off setup.

Measured — one-shot CLI, identical trivial prompt, fixed working directory,
plugin enabled vs disabled; prompt total = `input_tokens + cache_read_tokens`
from the session store; baseline reproduced exactly twice:

| Locale | Injection | Δ tokens / call |
|---|---|---|
| zh | 394 chars | **+293** |
| en | 1000 chars | **+306** |

Measured on a Qwen-family tokenizer (local inference). Your tokenizer will
differ — run the recipe below on your own model. The two locales cost about
the same despite a 2.5× character difference: CJK packs more tokens per
character; English is verbose but spreads thin.

What you pay for, per call: the shared standard, re-lit — an authoritative
clock that cannot go stale, the precomputed expansion table, the discipline
ladder — and, indirectly, the ledger, which itself costs zero tokens.

### Measure it on your own model

```bash
# 1. baseline (plugin off) — from ONE fixed working directory
hermes plugins disable clockwise
hermes chat -q "Reply with exactly: ok"
# 2. with plugin — same directory, same prompt
hermes plugins enable clockwise
hermes chat -q "Reply with exactly: ok"
# 3. Δ = difference of prompt totals
sqlite3 ~/.hermes/state.db \
  "select id, input_tokens+cache_read_tokens from sessions order by rowid desc limit 2"
```

Three gotchas, all hit the hard way while producing the numbers above:

- **Naive `input_tokens` misleads.** Prompt-cache hits shuffle tokens between
  `input_tokens` and `cache_read_tokens`; always compare the **sum**.
- **Fix the working directory.** The system prompt carries the cwd and any
  project-context files found from it — we measured a ~550-token swing between
  two directories. (A Δ that comes out *negative* for an additive injection is
  the tell that something else moved.)
- **Locale env overrides may not propagate** to one-shot CLI processes
  (observed: `CLOCKWISE_LOCALE=en hermes chat …` ran as zh). To measure a
  locale, flip `config.json` instead.

### If the cost is too high

Today the block is all-or-nothing: `hermes plugins disable clockwise`.
Planned from alpha feedback: per-section toggles (clock line / period token /
expansion table / discipline hint) so you pay only for what you use. For
reference, the minimal shape (clock line + period token only, ~100 chars) is
what our own shell hook carried before this plugin existed.

## What the ledger retains

Turns with time content append one JSONL record to
`<hermes home>/logs/clockwise/audit-YYYY-MM.jsonl`, where hermes home is the
profile-scoped `get_hermes_home()` — multi-profile setups keep separate logs;
a shared location happens only by explicit `CLOCKWISE_AUDIT_DIR` opt-in.
Fields: `ts`, `session_id`, `model`, `version`, `resp_chars` (length only),
`n_hard`, `n_soft`, `checks[]` (rule type, matched span, found vs expected,
note), `soft[]` (rule type, note), `census{}` (five pattern counts). Response
text and user messages are never written; zero-hit turns write nothing.

## Configuration

- `config.json` — ships `{"locale": "en"}`. **English is the neutral default**;
  no assumption that authors or users are any single language. Chinese ships
  as an opt-in row: set `"locale": "zh"` plugin-local or `CLOCKWISE_LOCALE=zh`
  in the environment. A locale ships as one row of label tables + one hint
  string; adding a language is one edit.
- Env overrides: `CLOCKWISE_LOCALE`, `CLOCKWISE_AUDIT_DIR`.
- Hot-reloadable: `hermes plugins disable clockwise && hermes plugins enable clockwise`
  swaps code without a gateway restart.

## Tests

```
python3 test_alpha.py   # ~90 stdlib-only checks, offline, any install location
```

Covers period buckets at hour boundaries, the expansion table across
year/month/leap-week/week-boundary dates, weekday and relative-word arithmetic
(incl. 12-hour clock period adjustment and drift tolerance), zero-hit silence,
handler exception-safety, locale resolution, and the definitive-answer soft
signal (zh/en). The suite resolves the plugin path from `__file__` — run it
from wherever the plugin lives.

## Aliases

- Internal (zh): **对表** — to align one's watch to the standard (the whole
  mechanism in two characters); **活火** — the philosophical handle.
- The audit layer's callsign: **Erinyes** — the ones who find you out.

---

Status: alpha (v0.2.2-alpha; observation window closed 2026-12-24, zero hard
errors across 550 turns / two instances; 2026-12-28 maintainer review applied:
profile-scoped audit home, shared-output opt-in, neutral locale default,
retention disclosure). Author: Anaxa, for trirox.
Division: trirox — conception, experience, bug reports; Anaxa — code,
execution, fixes.
