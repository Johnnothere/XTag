-- ═══════════════════════════════════════════════════════════════════════════
-- XTag funnel, Phase A: stages 2–4 (read every item, gate the noise, group
-- the claims).
--
-- Until now XTag counted items; it never read one. Of 777 documents collected
-- on a live query, 0 carried an extracted claim or a stance — which is the
-- whole reason the output reads as noise. These tables are where a reading
-- goes, so that a claim can be traced back to the item it came from and a
-- carrier back to the account that posted it.
--
-- Access is service-role only (the Flask backend), matching
-- 20260829000001_xtag_persistence_core.sql: RLS enabled with NO permissive
-- policies, so the anon/publishable key can read nothing even if it leaks.
--
-- NOTHING IS EVER DELETED HERE. The noise gate marks an item removed and
-- records why; the row and its raw JSON stay. That is the evidence locker,
-- and it is what lets a report say "we saw 1,240 items, reported on 310, and
-- here is what went and why" instead of quietly reporting on a subset.
-- ═══════════════════════════════════════════════════════════════════════════

-- Claim embeddings are compared across languages, which is a vector search.
--
-- Installed into `extensions`, where this project already keeps pgcrypto and
-- uuid-ossp, rather than into public: Supabase's own convention, and it keeps
-- the extension out of the schema PostgREST exposes. The column type below is
-- schema-qualified for the same reason — `vector(512)` resolves only if
-- `extensions` happens to be on the search_path, and a migration that depends
-- on the caller's search_path works until the day it doesn't.
create extension if not exists vector with schema extensions;

-- ── Cases: one Scan or one investigation ───────────────────────────────────
-- A Scan today is a request that evaporates. A case is the same work with a
-- row behind it, so it can be re-opened, re-run from a stage, and costed.
create table if not exists public.cases (
    id                uuid primary key default gen_random_uuid(),
    query             text not null,
    mode              text not null default 'scan',       -- scan | investigate
    window_days       integer,
    -- The client, person or organisation this case protects. Risk scores are
    -- only meaningful when there is a subject to be at risk; without one they
    -- are a number with no referent ("reputational risk 75" — whose?), so the
    -- report withholds them rather than inventing a subject.
    protected_subject text,
    status            text not null default 'running',    -- running | done | failed
    credits_used      integer not null default 0,
    tokens_used       integer not null default 0,
    stats             jsonb  not null default '{}'::jsonb,
    created_at        timestamptz not null default now(),
    finished_at       timestamptz
);

create index if not exists cases_created_idx on public.cases (created_at desc);
create index if not exists cases_query_idx   on public.cases (lower(query), created_at desc);

-- ── Items: every collected document ────────────────────────────────────────
-- Including the ones the gate removes. `content_hash` is unique per case so a
-- re-run updates in place instead of doubling the corpus.
create table if not exists public.items (
    id           uuid primary key default gen_random_uuid(),
    case_id      uuid not null references public.cases(id) on delete cascade,
    platform     text not null,
    url          text,
    account_id   text,          -- handle or channel id, as the platform gives it
    author       text,
    posted_at    timestamptz,
    lang         text,
    text         text,
    engagement   integer not null default 0,
    raw          jsonb not null default '{}'::jsonb,
    content_hash text not null,
    created_at   timestamptz not null default now(),
    unique (case_id, content_hash)
);

create index if not exists items_case_idx     on public.items (case_id);
create index if not exists items_account_idx  on public.items (case_id, account_id);
create index if not exists items_posted_idx   on public.items (case_id, posted_at desc);

-- ── Item readings: stage 2 output, one row per item ────────────────────────
-- `model` and `prompt_version` are on every row on purpose. When a prompt
-- changes, old readings do not silently become comparable to new ones — they
-- are attributable, and re-readable, because the row says what produced it.
--
-- The stage 3 verdict lives here rather than in its own table: the gate reads
-- the reading, so its verdict belongs beside it, and a removed item is then
-- one row to explain rather than a join.
create table if not exists public.item_readings (
    id             uuid primary key default gen_random_uuid(),
    item_id        uuid not null references public.items(id) on delete cascade,
    case_id        uuid not null references public.cases(id) on delete cascade,
    -- original_claim | news_report | commentary | reaction | rebuttal | share
    -- | irrelevant. NULL means the read failed — which is a measurable gap,
    -- not a verdict about the item.
    item_type      text,
    stance         text,          -- supportive | critical | neutral | mixed
    techniques     jsonb not null default '[]'::jsonb,   -- SemEval-2023 labels
    hook           text,          -- the emotional hook, in a few words
    call_to_action text,
    audience       text,
    model          text,
    prompt_version text,
    read_error     text,          -- why this item has no reading
    gate_verdict   text,          -- keep | remove | unread
    gate_reason    text,
    created_at     timestamptz not null default now(),
    unique (item_id)
);

create index if not exists item_readings_case_idx    on public.item_readings (case_id);
create index if not exists item_readings_verdict_idx on public.item_readings (case_id, gate_verdict);

-- ── Claims: one assertion inside an item ───────────────────────────────────
-- actor / action / target, so "Hezbollah rearming through Syria" and
-- "حزب الله يعيد التسلح عبر سوريا" can be recognised as the same assertion
-- rather than two unrelated strings.
--
-- vector(512) matches voyage-3-lite. CHANGING THE EMBEDDINGS PROVIDER CHANGES
-- THIS NUMBER, and changing it after the table has rows means rewriting the
-- column — settle the provider before this migration is applied.
create table if not exists public.claims (
    id         uuid primary key default gen_random_uuid(),
    item_id    uuid not null references public.items(id) on delete cascade,
    case_id    uuid not null references public.cases(id) on delete cascade,
    actor      text,
    action     text,
    target     text,
    text       text not null,
    lang       text,
    embedding  extensions.vector(512),
    cluster_id uuid,
    created_at timestamptz not null default now()
);

create index if not exists claims_case_idx    on public.claims (case_id);
create index if not exists claims_cluster_idx on public.claims (cluster_id);

-- ── Claim clusters: the same claim across languages and wordings ───────────
-- `first_seen_at` is the earliest item IN OUR COLLECTION carrying this claim.
-- It is not "first ever", it is never rendered as "first ever", and the column
-- comment is here because that distinction is the difference between an
-- observation and a false attribution.
create table if not exists public.claim_clusters (
    id             uuid primary key default gen_random_uuid(),
    case_id        uuid not null references public.cases(id) on delete cascade,
    canonical_text text not null,
    claim_count    integer not null default 0,
    author_count   integer not null default 0,
    first_seen_at  timestamptz,
    -- Below the reporting floor (8 claims from 3 authors) a cluster is kept
    -- and counted but left out of the report. Stored, not dropped: the floor
    -- is a reporting decision, and the data behind it stays inspectable.
    reportable     boolean not null default true,
    floor_reason   text,
    created_at     timestamptz not null default now()
);

create index if not exists claim_clusters_case_idx on public.claim_clusters (case_id, claim_count desc);

-- ── Narratives: clusters that share a frame and a purpose ──────────────────
-- Distinct from the old `narratives.py` topic headings, which describe what
-- the coverage is about. This table records what is being asserted and to
-- what end, and files counter-narratives separately rather than averaging
-- them into the thing they oppose.
create table if not exists public.narratives (
    id          uuid primary key default gen_random_uuid(),
    case_id     uuid not null references public.cases(id) on delete cascade,
    frame       text not null,
    purpose     text,
    cluster_ids jsonb not null default '[]'::jsonb,
    is_counter  boolean not null default false,
    created_at  timestamptz not null default now()
);

create index if not exists narratives_case_idx on public.narratives (case_id);

-- ── Lock every table down ──────────────────────────────────────────────────
alter table public.cases          enable row level security;
alter table public.items          enable row level security;
alter table public.item_readings  enable row level security;
alter table public.claims         enable row level security;
alter table public.claim_clusters enable row level security;
alter table public.narratives     enable row level security;
