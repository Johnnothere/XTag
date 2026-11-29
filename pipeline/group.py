"""Stage 4 — group claims into clusters, and clusters into narratives.

Two steps with deliberately different standards.

Claim clusters are STRICT: the same assertion, in any language and any
wording. "Hezbollah is rearming through Syria" and the Arabic saying the
same thing are one cluster, and two different assertions about Hezbollah
are not. Strictness is what makes a claim count mean anything.

Narratives are LOOSE: clusters that share a frame and a purpose. That is a
judgement, so Claude makes it, over cluster texts rather than raw posts —
a few dozen canonical claims instead of hundreds of documents.

Counter-narratives are filed separately by stance rather than mixed in.
A narrative and its rebuttal averaged together produce the "81% negative
sentiment on a war topic" non-finding that this whole funnel exists to
replace.

Degrading without an embeddings key
-----------------------------------
Cross-language clustering needs embeddings (VOYAGE_API_KEY). Without one
this stage still runs, but it can only match claims whose normalised text
is identical, which within one language is useful and across languages is
nothing. It says so: stats["semantic"] is False and stats["note"] names
the missing key. It does not quietly return monolingual clusters as though
they were the real thing.

A CONFIGURED BACKEND THAT FAILS IS NOT AN ABSENT ONE. embeddings.embed()
never raises — it returns (None, "voyage:failed") — so the first version of
this file landed in the same branch either way and told the analyst to set
a key that was already set. On the first live run that advice was exactly
wrong: the key was present and Voyage answered HTTP 429 because the account
had no payment method (3 RPM / 10K TPM). A gap the report misdescribes is
worse than one it admits, so the two cases are now separate, the failure
goes into errors[] as well as the note, and the note carries the reason.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata

# Cosine distance under which two claims are the same assertion. A starting
# value, to be set from a hand-labelled sample on "gaza ceasefire" — the
# variable exists so that calibration does not need a deploy.
THRESHOLD = float(os.environ.get("PIPELINE_CLUSTER_THRESHOLD", "0.18"))

# The reporting floor from the master plan: a minority cluster survives on
# 8 claims from 3 authors. Below it the cluster is kept and counted, and
# left out of the report.
MIN_CLAIMS = int(os.environ.get("PIPELINE_MIN_CLUSTER_CLAIMS", "8"))
MIN_AUTHORS = int(os.environ.get("PIPELINE_MIN_CLUSTER_AUTHORS", "3"))

NARRATIVE_MAX_TOKENS = int(os.environ.get("PIPELINE_NARRATIVE_MAX_TOKENS", "2000"))

_NARRATIVE_PROMPT = """You are grouping claim clusters into narratives for an
intelligence analyst.

A narrative is a set of claim clusters that share a FRAME (how the subject is
being cast) and a PURPOSE (what believing it is meant to achieve). Clusters
that oppose or rebut a narrative are a narrative of their own, marked as a
counter-narrative — never folded into the thing they argue against.

Return a JSON array. One object per narrative:

  "frame"       how the subject is cast, under 12 words
  "purpose"     what believing this is meant to achieve, under 15 words
  "clusters"    array of cluster numbers, exactly as given below
  "is_counter"  true if this narrative rebuts or opposes another one here

Rules:
- Every cluster number appears in at most one narrative. A cluster that fits
  nowhere is left out — do not invent a narrative to house it.
- Do not merge opposing claims to make a tidier set.
- Frame and purpose describe what is ASSERTED, not what the coverage is
  about. "Hezbollah military capabilities" is a topic heading and is wrong
  here; "Hezbollah is rearming in violation of the ceasefire" is a frame.

Output the JSON array and nothing else."""


def _norm(text: str) -> str:
    s = unicodedata.normalize("NFKC", text or "").casefold()
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def _cluster_lexical(claims):
    """Exact-text clustering, used when no embeddings backend is configured."""
    buckets: dict[str, list[int]] = {}
    for i, c in enumerate(claims):
        buckets.setdefault(_norm(c.get("text")), []).append(i)
    return list(buckets.values())


def _cluster_semantic(claims, vectors, cosine, threshold):
    """Greedy agglomerative clustering on cosine distance.

    Greedy rather than full linkage: the corpus is a few hundred claims at
    Scan size, the clusters are small and well separated when the threshold
    is right, and a deterministic single pass is far easier to explain to an
    analyst asking why two claims were merged.
    """
    members: list[list[int]] = []
    centroids: list[list[float]] = []
    for i, vec in enumerate(vectors):
        best, best_sim = None, -1.0
        for j, cen in enumerate(centroids):
            sim = cosine(vec, cen)
            if sim > best_sim:
                best, best_sim = j, sim
        if best is not None and (1.0 - best_sim) <= threshold:
            members[best].append(i)
            n = len(members[best])
            centroids[best] = [(c * (n - 1) + v) / n
                               for c, v in zip(centroids[best], vec)]
        else:
            members.append([i])
            centroids.append(list(vec))
    return members


def _canonical(group, claims):
    """The cluster's label: its most common wording, longest as tiebreak.

    Not a Claude call and not a translation — a claim the cluster actually
    contains, so the label is always something somebody really said.
    """
    counts: dict[str, int] = {}
    for i in group:
        counts[claims[i]["text"]] = counts.get(claims[i]["text"], 0) + 1
    return max(counts.items(), key=lambda kv: (kv[1], len(kv[0])))[0]


LEXICAL_NOTE = ("claims were matched on identical text only, so the same "
                "claim in two languages is counted as two")


def _short_reason(why: str | None) -> str | None:
    """A reason an analyst can read, out of whatever the vendor returned.

    stats["note"] is rendered in the claims block, which is client-facing, and
    the master plan's rule is that client-facing views never show raw
    internals. Naming the real cause (the previous fix) is not licence to
    paste a vendor's JSON body into the report: the first live run of that fix
    printed `voyage HTTP 429: {"detail":"You have not yet added your payment
    method ... To unlock our standard rate li` — a severed JSON string, mid
    sentence, above the claims. The untouched text stays in errors[], which is
    payload-only and never rendered.

    The body is often truncated before it gets here, so it frequently will not
    parse; the regex is the fallback that keeps the one clause worth reading.
    """
    if not why:
        return None
    s = re.sub(r"\s+", " ", str(why)).strip()
    brace = s.find("{")
    if brace != -1:
        head = s[:brace].strip().rstrip(":").strip()
        body, detail = s[brace:], None
        try:
            parsed = json.loads(body)
            if isinstance(parsed, dict):
                for k in ("detail", "message", "error", "error_message"):
                    v = parsed.get(k)
                    if isinstance(v, str) and v.strip():
                        detail = v.strip()
                        break
        except Exception:
            detail = None
        if detail is None:
            m = re.search(r'"(?:detail|message|error)"\s*:\s*"([^"]*)', body)
            detail = m.group(1).strip() if m else None
        s = f"{head} — {detail}" if (head and detail) else (detail or head or s)
    # First sentence only. Vendors append instructions ("To unlock our standard
    # rate limits, ...") which are advice to whoever owns the account, not
    # information about this scan.
    s = s.split(". ")[0].strip().rstrip(".")
    return (s[:150].rstrip() + "…") if len(s) > 151 else s


def _fallback_note(backend: str | None, why: str | None) -> str:
    """Why this run is lexical, in the words that lead to the right fix.

    "unavailable" means nothing is configured, and the fix is a key.
    "<name>:failed" means the key is there and the call did not work, and the
    fix is whatever `why` says — never "set VOYAGE_API_KEY", which on a
    configured deployment sends the analyst to look at the one thing that is
    not the problem.
    """
    if not backend or backend in ("unavailable", "empty"):
        return "no embeddings backend (set VOYAGE_API_KEY) — " + LEXICAL_NOTE
    name = (backend.split(":")[0] or "the embeddings backend").strip()
    head = f"{name} is configured but the call failed"
    reason = _short_reason(why)
    if reason:
        head += f": {reason}"
    return head + " — " + LEXICAL_NOTE


def run(claims, *, embed=None, cosine=None, threshold=None,
        call=None, parse=None, min_claims=None, min_authors=None,
        embed_error=None, log=None) -> dict:
    """Cluster `claims`, then group the clusters into narratives.

    `embed(texts) -> (vectors, backend)` and `cosine(a, b)` are
    embeddings.py's. `call`/`parse` are app.py's Claude helpers; without
    them clustering still runs and narratives come back empty with a reason.
    """
    claims = list(claims or [])
    threshold = THRESHOLD if threshold is None else threshold
    min_claims = MIN_CLAIMS if min_claims is None else min_claims
    min_authors = MIN_AUTHORS if min_authors is None else min_authors

    out = {
        "clusters": [], "narratives": [],
        "stats": {"claims": len(claims), "clusters": 0, "reportable": 0,
                  "semantic": False, "backend": None, "note": None},
        "errors": [],
    }
    if not claims:
        return out

    vectors, backend = (None, "unavailable")
    if embed:
        try:
            vectors, backend = embed([c["text"] for c in claims])
        except Exception as e:
            out["errors"].append(f"embeddings failed: {str(e)[:120]}")
            vectors, backend = None, "failed"

    if vectors and cosine:
        groups = _cluster_semantic(claims, vectors, cosine, threshold)
        out["stats"].update(semantic=True, backend=backend)
    else:
        groups = _cluster_lexical(claims)
        why = None
        if embed_error:
            try:
                why = (embed_error() or {}).get("message")
            except Exception:
                why = None
        configured = bool(backend) and backend not in ("unavailable", "empty")
        out["stats"].update(semantic=False, backend=backend,
                            note=_fallback_note(backend, why))
        # An absent backend is a configuration state. A configured one that
        # fails is a fault, and belongs where the report lists faults.
        if configured:
            out["errors"].append(
                "semantic clustering unavailable — " +
                (f"{backend}: {str(why)[:160]}" if why else f"{backend}"))

    clusters = []
    for n, g in enumerate(sorted(groups, key=len, reverse=True)):
        authors = {claims[i].get("author") for i in g if claims[i].get("author")}
        stamps = sorted(s for s in (claims[i].get("timestamp") for i in g) if s)
        reportable = len(g) >= min_claims and len(authors) >= min_authors
        clusters.append({
            "n": n,
            "canonical_text": _canonical(g, claims),
            "claim_count": len(g),
            "author_count": len(authors),
            # "First seen in our collection" — never "first ever". The whole
            # origin claim downstream rests on this field meaning only that.
            "first_seen_at": stamps[0] if stamps else None,
            "claim_indexes": g,
            "item_ids": sorted({claims[i].get("item_id") for i in g
                                if claims[i].get("item_id")}),
            "reportable": reportable,
            "floor_reason": None if reportable else (
                f"below the reporting floor: {len(g)} claims from "
                f"{len(authors)} authors, needs {min_claims} from {min_authors}"),
        })

    out["clusters"] = clusters
    out["stats"]["clusters"] = len(clusters)
    out["stats"]["reportable"] = sum(1 for c in clusters if c["reportable"])

    reportable = [c for c in clusters if c["reportable"]]
    if not reportable:
        out["errors"].append("no cluster reached the reporting floor")
        return out
    if not (call and parse):
        out["errors"].append("no Claude call available — narratives not built")
        return out

    listing = "\n".join(f"[{c['n']}] {c['canonical_text']}  "
                        f"({c['claim_count']} claims, {c['author_count']} authors)"
                        for c in reportable)
    try:
        raw = call(f"{_NARRATIVE_PROMPT}\n\nClusters:\n\n{listing}",
                   NARRATIVE_MAX_TOKENS)
    except Exception as e:
        out["errors"].append(f"narrative call failed: {str(e)[:120]}")
        return out
    parsed = parse(raw, "pipeline.group") if raw else None
    if not isinstance(parsed, list):
        out["errors"].append("narrative reply was not a JSON array")
        return out

    valid = {c["n"] for c in reportable}
    used: set[int] = set()
    for o in parsed:
        if not isinstance(o, dict):
            continue
        frame = (o.get("frame") or "").strip()
        if not frame:
            continue
        # A cluster number the model invented, or used twice, is dropped
        # rather than trusted: a narrative citing a cluster that does not
        # exist would render as a finding with no evidence under it.
        ids = [n for n in (o.get("clusters") or [])
               if isinstance(n, int) and n in valid and n not in used]
        if not ids:
            continue
        used.update(ids)
        out["narratives"].append({
            "frame": frame[:160],
            "purpose": ((o.get("purpose") or "").strip() or None),
            "clusters": ids,
            "is_counter": bool(o.get("is_counter")),
        })

    orphans = sorted(valid - used)
    if orphans:
        out["stats"]["unassigned_clusters"] = len(orphans)

    if log:
        log("pipeline.group: %d claims -> %d clusters (%d reportable) -> %d narratives",
            len(claims), len(clusters), len(reportable), len(out["narratives"]))
    return out
