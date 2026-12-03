# XTag — cross-platform sentiment & narrative intelligence

Editorial "situation room" for public discourse. Search any topic across 15+ platforms,
see real posts with sentiment scoring, narrative clustering, coordination and velocity
signals in one unified feed. Every source activates automatically the moment its API key
env var is set — no code changes needed to bring a platform online.

## Data sources
- **GDELT** — *the backbone*. Broadcast, print and web news from nearly every country in
  100+ languages, machine-translated in near real time, refreshed every 15 minutes. Free,
  no API key, no per-request cost. See the GDELT section below: it is not one source among
  fifteen, it carries the cross-language reach this platform exists for.
- **ScrapeBadger**: X/Twitter, TikTok, and Reddit fallback (rich structured data, paid)
- **Reddit official API**: preferred over ScrapeBadger when `REDDIT_CLIENT_ID` /
  `REDDIT_CLIENT_SECRET` are set — free, but personal/research use only per Reddit's terms;
  commercial deployments need Reddit's separate paid developer agreement
- **SerpApi**: Instagram, Facebook, LinkedIn, Pinterest, Threads, Tumblr, Bluesky
- **Direct free APIs**: YouTube, Google News, Hacker News, Mastodon, OpenAlex/arXiv
- **Telegram**: curated public channels via t.me/s/ preview

Why ScrapeBadger/SerpApi at all instead of "the real API": X's official API is metered
pay-per-use with no free search tier; Instagram's Graph API cannot search arbitrary public
content (only hashtags on your own connected Business account, 30 queries/week); TikTok's
only public API is the Research API, restricted to academic/non-profit non-commercial use.
For X, Instagram, and TikTok there is no free official alternative — ScrapeBadger/SerpApi
is the realistic path, not a stopgap.

## Sentiment
Each result is scored positive / neutral / negative:
- **Claude** (Anthropic API) is the primary engine — set `ANTHROPIC_API_KEY`.
- **Babel Street** is optional enrichment — set `BABELSTREET_API_KEY`; if it works it takes
  priority, otherwise Claude handles it. No hard dependency.
- If neither key is set, sentiment is skipped and everything else still works.

## Environment variables (Railway → Variables)
- `SCRAPEBADGER_KEY` — X, TikTok, Instagram, Reddit fallback (scrapebadger.com)
- `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` — official Reddit API (reddit.com/prefs/apps,
  create a "script" type app); preferred over ScrapeBadger for Reddit when set
- `SERPAPI_KEY` — Instagram/FB/etc. (serpapi.com)
- `YOUTUBE_API_KEY` — YouTube Data API v3
- `ANTHROPIC_API_KEY` — Claude sentiment scoring
- `BABELSTREET_API_KEY` — optional Babel Street sentiment (uncertain on free trial)
- `TELEGRAM_CHANNELS` — comma-separated public channel names
- `DEBUG_TOKEN` — **required** to use any `/debug/*` route. Unset = those routes return
  401 for everyone. Set this and send it back as the `X-Debug-Token` header.
- `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` — persistence (see below); optional
- `MISE_PYTHON_GITHUB_ATTESTATIONS=false` — Railway builder workaround

Relevance gate (`relevance.py`) — see the section below:
- `RELEVANCE_MIN` (0.35) — score a document must clear to enter the corpus. Raising it
  toward 0.65 admits only verified term matches; 0 disables the gate.
- `RELEVANCE_AUDIT_SAMPLE` (20) — rejected documents retained **per platform** so the
  gate can be inspected from the payload rather than trusted.
- `TIKTOK_REGION` (US) — ISO-3166 code selecting ScrapeBadger's regional proxy. "US" is
  a poor default depending on the region you are watching; set it to that region.

Not yet configured, and the reason two sources report zero:
- `BLUESKY_IDENTIFIER` / `BLUESKY_APP_PASSWORD` — Bluesky returns
  "requires auth" on every search until these are set
- `PODCASTINDEX_KEY` / `PODCASTINDEX_SECRET` — podcasts returns HTTP 401 without them

GDELT needs **no key**. Its tunables (all optional, sane defaults):
- `GDELT_RETRY_ATTEMPTS` (4) — retries on a 429. **The most important setting
  here.** GDELT's 429s are transient; lowering this loses analytical stages.
- `GDELT_RETRY_BACKOFF` (3.0) — seconds, linear, overridden by `Retry-After`
- `GDELT_ALLOW_HTTP` (1) — permit the HTTPS→HTTP fallback when TLS is intercepted
- `GDELT_ANALYTICS_BUDGET` (110) — wall-clock seconds for the 4 analytical stages.
  Must absorb one-off transport discovery (~39s worst case) or later stages starve.
- `GDELT_TIMEOUT` (12) — per-request seconds; higher turns a flaky transport into
  a budget killer
- `GDELT_MIN_INTERVAL` (2.0) — politeness gap between calls
- `GDELT_ARTICLE_WINDOWS` (3) — time-slices per search; each buys up to 250 more articles
- `GDELT_TIMESPAN_HOURS` (168) — lookback window, 7 days
- `GDELT_BREAKER_COOLDOWN` (180) — backoff after repeated connection failures
- `GDELT_ANALYTICS_TTL` (3600) — cache for tone/geography/audience/volume series

## Relevance gate (`relevance.py`)

Every upstream source is a third-party search engine with its own fuzzy ranker, and none
of them are obliged to respect the query. Measured against the live deployment on
2026-09-01, `#Expo2048` returned **530 documents of which 389 (73.4%) contained no form
of the query at all** — YouTube alone supplied 450 generic expo videos, because its
ranker silently substitutes the nearest token it can match for one it cannot.

That noise was not cosmetic. Sentiment was computed over it, narratives and entities were
extracted from it, `intel.score_threat` diluted every ratio-based factor with it, and the
confidence formula — which reads document count — reported **94.5 ("high") precisely
because there were 530 documents**. Unfiltered noise does not merely add error; it
certifies it.

**The rule that matters: fused tokens do not decompose.** `#Expo2048` is one identifier,
not `expo` AND `2048`. `expo20` must never match `expo2048` and vice versa.

Matching works by expanding the *query* into its plausible written surface forms and
testing each against the normalised document under word boundaries — never by stripping
separators from both sides and doing a substring test, which is wrong in the silent
direction (with separators gone, `expo20` is a prefix of `expo2048`). `#WorldCup2022`
expands to `worldcup2022`, `worldcup 2022`, `world cup2022` and `world cup 2022`; the Turkish
dotted İ folds onto `i`; non-Latin digits fold to ASCII.

| Tier | Score | Meaning |
|---|---|---|
| Exact | 1.00 | a surface form of the query is present |
| Expansion | 0.65 | a non-Latin-script rendering is present |
| All terms | 0.45 | every term present but not adjacent — multi-word queries only |
| Unverified | 0.40 | long-form source matched the full page; term absent from the snippet we stored |
| No match | 0.00 | dropped |

`LENIENT_SOURCES` (google, gnews, gdelt, academic, state_media, serpapi, notebooklm) are
snippet-bearing: absence of the term in a truncated snippet is not evidence of absence in
the document, so a non-match is admitted at 0.40 and capped at 12 per source. YouTube and
Hacker News are deliberately excluded — both were measured degrading the query rather than
matching it, and a source that rewrites the question gets no benefit of the doubt.

**Dropping is not deleting.** Up to `RELEVANCE_AUDIT_SAMPLE` rejected documents stay on
each platform group as `filtered`, each with the reason it was rejected, and the payload
carries a `relevance` report with per-platform kept/dropped counts. `?relevance=off`
returns the unfiltered corpus so a suspected false negative can be checked rather than
argued about; the resulting assessment is stamped with a caveat saying so.

### Stratified analysis sampling

`_top_docs` feeds the narrative, entity and event prompts. It used to sort the whole
corpus by engagement, which is a popularity contest the largest platform always wins: on
`#Expo2048` the 160-document prompt was 43 YouTube + 17 X and **nothing else**, so the
niche-platform posts driving the campaign and the mainstream reporting on it
never reached the model. That is why the report never mentioned the offline turnout — a sampling
bug, not a prompt bug. It now round-robins across platforms, best-first within each.

## Real-world events (`extract_real_world_events`)

Volume, sentiment and framing answer "what is being posted" and leave the analyst's actual
question — "did this do anything?" — untouched. This stage asks what happened offline:
protests, violence, arrests, official acts, platform enforcement, published attributions.
It is deliberately conservative and returns `[]` when the corpus does not evidence an
event, because an invented protest is far worse than a missing one. Each event carries a
quoted phrase from a source document as its evidence.

## Design
The console at `/app` uses the Constellation system (Dec 2026). Geist for people, Geist Mono
for machine values; graphite surfaces with one system blue for coordination, the current surge
and the leading narrative; amber only for the threat band. Tools float as clear glass over the
propagation graph. Dark by default, with a light theme and a solid-surface option.

- **Graph.** One lane per platform in the order each first carried the story, every account at
  its first post, sized by engagement. Coordination clusters are blue; narratives are hubs
  joined to the accounts behind their cited posts. Undated and out-of-window accounts are
  counted, never placed.
- **Narrative**, the home of a case. The answer first, then what moved since the query last
  ran, the narratives on one time axis, evidence picked by role, what drives the score, who
  carries it, tone and language, and what is not known. Executive / Analyst / Investigation
  density; Investigation adds every measure in full.
- **Timeline.** Posts per hour or day, platform lanes on the same axis with each platform's
  first post and lag, velocity with its rule, the propagation chain, and events with the posts
  either side. Spread beyond 90 days is labelled archive depth, not drawn as spread.
- **Entities.** Actors, coordination, inauthentic amplification, languages and geography,
  beside the post list.

Narrative and Timeline take the whole sheet; the post list opens beside them on request.

**New case page.** What the console shows before a case exists. Four layouts read the same real
data: `/api/status` for the sources, the saved-case index for the analyst's own work, and the
watchlists. **Ring** (the standard) draws every source as one tick around the search; **Desk**
leads with what moved in your cases since each last ran; **Stage** draws your last case's graph,
dimmed, behind the tools; **Plan** lays out the run as you type, including the Arabic, Farsi and
Hebrew expansions and the words left in English. Pick one under **Settings** (the gear, top
right): *For this session* lasts until the tab closes, *Make it my default* keeps it in this
browser until changed. Settings also holds the Night/Day theme.

The public landing page (`templates/landing.html`, "Operator", Dec 2026) uses the same type and
colour. Every section is built to fit one screen, from a 1210×681 laptop window to phones and
tablets. The nav is fixed and marks the section in view.
- **Hero.** A live replay of an illustrative sample case being run: query, sixteen sources, the
  relevance gate, posts per hour, coordination, then the verdict. Its state shows in a Ring
  instead of player controls: one tick per source around the outside, lit as each returns; the
  five stages inside; the stage number in the middle. Tapping the Ring pauses it.
- **Replay and stage jumps.** These live in "Pick a desk. Watch it run." and are sent to the hero
  as `xt-replay` and `xt-seek` window events.
- **How the hero is built.** The tilted screen is sized from the viewport, allowing for its
  perspective overhang. The replay logic is the page's `<template id="xt-hero-tpl">` and
  `XTagHero` class, mounted by a small binding runtime (`XTBind`) with no framework and no build
  step.
- **"One case, end to end".** The console is scaled to fit the section, with working Narrative,
  Graph and Timeline views.
- **Checks.** `tests/test_landing.py` checks the page.

## GDELT (`gdelt.py`)

GDELT is the primary news source and the basis of the geographic and audience
intelligence layers. It needs no API key and costs nothing per request.

**What it provides**
| mode | what XTag uses it for |
|---|---|
| `artlist` | the articles themselves, across every indexed country and language |
| `timelinetone` | average tone over time → hostile-framing signal, tone trend |
| `timelinevolraw` | hourly article volume → surge detection (peak expressed in σ above baseline) |
| `timelinesourcecountry` | which countries' media carry the narrative → **geographic intelligence** |
| `timelinelang` | which languages it runs in → **audience intelligence** |

**Depth.** The DOC 2.0 API caps `maxrecords` at 250 and has no offset or cursor —
there is no conventional pagination. The only way past 250 is to slice the time
range into consecutive windows and query each. `GDELT_ARTICLE_WINDOWS` (default 3)
controls this, so the default ceiling is ~750 articles over 7 days rather than the
250-over-3-days the old hardcoded implementation was stuck at.

**⚠️ Failure modes — the thing to know before touching this.**

An earlier version of this README claimed GDELT "rate-limits by IP and does not
return 429". **That was wrong**, and the wrong diagnosis produced a wrong design.
What is actually true, established against the live API:

1. **GDELT returns real HTTP 429s, and they are stochastic and retryable.** The
   identical request, same User-Agent, seconds apart, returns 429 then 200.
   Measured: 2 of 4 analytical modes 429'd on first attempt and succeeded on the
   second; with retry, 4/4 succeeded. Spacing requests further apart does *not*
   avoid them — an 8-second gap still drew a 429. **Retry is the mechanism that
   matters; throttling is only politeness.**
2. **"Connection reset" is a transport problem, not a rate limit.** Where an
   egress proxy intercepts TLS, HTTPS to `api.gdeltproject.org` resets at
   handshake while the identical request over HTTP returns 200 with correct data
   (confirmed by an MITM-issued certificate in the handshake, and by
   `data.gdeltproject.org` working fine over HTTPS). The client therefore falls
   back HTTPS → HTTP once per process and stays there.
3. **The GEO 2.0 API is dead upstream.** GDELT's own documented example
   (`api/v2/geo/geo?query=trump`) returns 404, as does every documented parameter
   combination. It was removed rather than left to fail on every search.

How `gdelt.py` is built around that:
- **429 → retried** (`GDELT_RETRY_ATTEMPTS`, default 4) with linear backoff that
  honours `Retry-After`. A 429 **never** trips the circuit breaker.
- **Connection failure → transport fallback**, then the breaker only if both
  transports keep failing.
- **Breaker counts failed *calls*, not failed *attempts*.** Counting per attempt
  let one call with 4 retries trip a 3-strike breaker by itself, cascading into a
  self-inflicted outage worse than the fault it reacted to.
- **Analytics stages run in value-if-lost order** — tone, geography, audience,
  volume. Losing geography costs both a threat factor and the whole geographic
  panel, so it never runs last.
- Results cached 1h; a fully degraded snapshot is deliberately **not** cached, so
  recovery is immediate.

Measured after the fix: 3/3 distinct queries returned complete snapshots
(60/109/139 countries; 25/44/60 languages), ~25s cold, ~18s warm, instant cached.

**Plaintext fallback.** `GDELT_ALLOW_HTTP=0` forbids the HTTPS→HTTP downgrade.
GDELT is public, unauthenticated, read-only data and no credentials cross the
wire, but HTTP responses are tamperable in principle — a real if remote concern
for an intelligence platform. Default is on, because no GDELT at all is the worse
failure here.

Check `gdelt` in `/healthz` — it reports live reachability, the transport in use,
and breaker state.

**Bugs this replaced**, all silent, all in the previous inline implementation:
1. `artlist` returns **no `tone` field** — tone only exists in the timeline modes.
   The old tone→framing mapping never executed once.
2. `language` comes back as a human-readable name (`"Russian"`), not an ISO code, and
   was written straight into `doc["language"]`, so every downstream lookup missed.
3. `sourcecountry` is returned on every article and was discarded entirely. It is now
   the basis of the geographic layer.
4. Timespan was hardcoded to `72H` with no pagination — 250 articles over 3 days, full stop.

GDELT's own language identification now takes precedence over XTag's local detector for
GDELT documents. The local one is script-based and cannot tell Turkish from English (both
Latin) or Ukrainian from Russian (both Cyrillic), so letting it overwrite a correct label
was making the multilingual pipeline *less* accurate.

## Assessment layer (`intel.py`)

Everything else answers *what is being said*. This answers *how much should you care,
and why*. Exposed on `/api/search` as `threat`, `risk`, `audience` and `inauthenticity`.

**Narrative threat score** — composite 0–100 over eight weighted signals: coordination
(20), inauthentic amplification (18), velocity (14), coverage volume (12), geographic
breadth (10), hostile tone (10), source-credibility mix (8), cross-platform propagation (8).
Every score ships with its `factors` array: each factor's own score, weight, contribution
and — when unavailable — the reason. A score you cannot interrogate is a score you cannot
defend.

**Three rules the scoring follows, which matter more than the weights:**

1. **Missing signals are excluded, never scored zero.** A rate-limited GDELT or a dead
   Claude key marks its factors unavailable and the weighted mean renormalises over what
   remains. Scoring absent evidence as zero would drag every total toward "nothing to see
   here" — the most dangerous failure mode a threat score has.
2. **Confidence is reported separately from severity.** A 78 from 6 documents and a 78
   from 900 demand opposite responses. `confidence` and `confidence_band` are their own
   fields, driven by signal coverage, corpus size and analysis-engine errors.
3. **Below 25% signal coverage the band becomes `unknown`, not `low`.** The UI shows a
   dash instead of the number and says "insufficient signal — this is not an all-clear".
   A reader acts on green; a system that cannot see must not render green.

**Risk assessment** — the same signals reweighted into four dimensions that belong to
different owners: `reputational`, `information_integrity`, `operational`,
`physical_security`. Each carries its own score, band, coverage, factors and rationale.

`physical_security` is lexical screening only — density of violent vocabulary, weighted up
when it coincides with coordinated distribution. It flags language for human review. It
does **not** assess intent, capability or credibility, and must not be read as a prediction
of violence. Its `method_note` says so in the API response.

**Inauthenticity detection** — five campaign-shape signals: verbatim reposting by distinct
accounts, bulk-registration handle patterns, single-account flooding (institutional bylines
excluded — a newsroom publishing 30 articles is not flooding), narrative laundering from
state media into unattributed sources, and possible outlet impersonation.

This is **not** a bot classifier and says so in its output. Account age, follower graphs
and posting history are not available from any configured source, so no claim is made about
any individual account being automated. Below 8 documents it returns unavailable rather
than a reassuring zero.

**Audience intelligence** — country distribution, language distribution as a proxy for
target audience, geographic concentration (`concentrated` / `regional` / `diffuse`) and
primary amplifiers. GDELT's breakdown and the corpus's own language mix are reported
separately as well as merged, because when they disagree that disagreement is the signal.

## Persistence (Supabase / Postgres)

Watchlists, alert history, the search cache, and — most importantly — a permanent
time series of every watchlist check are stored in Supabase. This is what makes
"track narratives over time" real: without stored history there is no *over time*.

Set two variables and it activates automatically:

- `SUPABASE_URL` — e.g. `https://<ref>.supabase.co`
- `SUPABASE_SERVICE_KEY` — the **service_role** key (Supabase → Project Settings →
  API Keys). `SUPABASE_SERVICE_ROLE_KEY` also works.

**It must be the service_role key, not the anon/publishable one.** All tables are
RLS deny-all, so the anon key connects fine but silently writes nothing. `/healthz`
performs a real write probe and will tell you explicitly if the wrong key is set —
check `persistence.writable` there after deploying.

If both variables are unset, XTag runs exactly as before on in-memory state. Nothing
breaks; you just don't get history. Persistence is an upgrade, never a dependency —
every DB call fails soft and falls back.

### Tables
| table | purpose |
|---|---|
| `watchlists` | saved queries + alert thresholds; survives redeploys |
| `watchlist_snapshots` | **the time series** — one permanent row per check |
| `alerts` | every triggered alert, indexed for fast history queries |
| `search_cache` | cache that survives restarts, so a redeploy no longer re-pays for upstream API calls |

Schema lives in `supabase/migrations/`.

## Known limitations
- **The relevance gate trades recall for precision, on purpose.** A document that
  discusses the campaign without ever naming the tag is dropped unless it came from a
  lenient source. `?relevance=off` and the per-platform `filtered` samples exist so this
  is checkable; if a real query is being over-filtered, lower `RELEVANCE_MIN` rather than
  removing the gate.
- **The GDELT rate limiter is per-process.** It relies on a module-level lock, which
  only serialises correctly because gunicorn runs `--workers 1`. Raising the worker
  count silently multiplies the effective GDELT request rate by the number of workers
  and will get the deployment IP blocked. If workers ever go above 1, the limiter has
  to move to a shared store (Redis or the existing Postgres) first.
- **No threat-score backtesting.** Weights were set from domain reasoning and validated
  against synthetic organic-vs-coordinated scenarios, not against labelled historical
  incidents. They are defensible and transparent, not empirically calibrated. GDELT's
  BigQuery archive is the obvious way to backtest them and has not been done.
- **`physical_security` runs hot on conflict topics** by construction — violent
  vocabulary is the baseline of ordinary war reporting, not an anomaly. The multiplier
  is tuned to keep headroom, but the dimension is a screening aid, not a detector.
- **NotebookLM auth is still in-memory**, so the Knowledge Bank re-syncs from scratch
  after a redeploy. Lower impact than the watchlist problem since it rebuilds itself.
- **Knowledge Bank chat (`/api/kb/chat`) has no UI.** The backend endpoint is fully
  implemented (Claude Q&A over ingested NotebookLM notebooks) but nothing in
  `templates/index.html` calls it — it's dead code from the UI rebuild. Either wire it up
  or remove it.

## Endpoints
- `GET /` — the app
- `GET /api/search?q=Q` — unified JSON incl. sentiment, narratives, entities, velocity,
  coordination, propagation
- `GET /healthz` — lightweight liveness + which sources are configured
- `GET /api/status` — fuller config/source status used by the UI, incl. `persistence`; `platforms` gives each collector's state (`live`, `off`, `paused`, `nologin`)
- `GET /api/expand?q=Q` — the cross-lingual expansion a run will use, from the lexicon alone (no model call); names the words left in English
- `GET /api/history?q=Q[&days=N][&limit=N]` — time series for a query: mentions,
  coordination, sentiment drift, plus per-narrative first/last-seen lifecycle
  (the narrative-emergence signal)
- `GET /api/alerts[?days=N][&limit=N][&unack=1]` — alert history across all watchlists
- `GET /debug/scrapebadger` · `/debug/serpapi` · `/debug/account` · others — all require
  `DEBUG_TOKEN` (see above); never echo full raw keys, only masked last-4
