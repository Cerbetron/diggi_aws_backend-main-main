"""Serialize Diggi analysis models for the React frontend."""

import re
from typing import List, Optional

from schemas import ArticleAnalysis, DiggiReport, MultiSourceComparison


def _model_to_dict(obj) -> dict:
    if obj is None:
        return {}
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    return dict(obj)


def _dedupe_strings(items: List[str], min_len: int = 12) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for item in items:
        text = (item or "").strip()
        if len(text) < min_len:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _similar(a: str, b: str, threshold: float = 0.82) -> bool:
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    shorter, longer = (na, nb) if len(na) <= len(nb) else (nb, na)
    if shorter in longer and len(shorter) / max(len(longer), 1) >= threshold:
        return True
    wa, wb = set(shorter.split()), set(longer.split())
    if not wa:
        return False
    return len(wa & wb) / len(wa) >= threshold


def _prune_analysis_payload(data: dict) -> dict:
    claims = (data.get("claim_level_focus") or {}).get("claims") or []
    claim_texts = [c.get("claim", "") for c in claims if c.get("claim")]
    claim_evidence = [c.get("evidence", "") for c in claims if c.get("evidence")]

    hist = dict(data.get("historical_context") or {})
    bg = hist.get("background", "") or ""

    cs = dict(data.get("credibility_signals") or {})
    cs["verified_facts"] = _dedupe_strings([
        f for f in (cs.get("verified_facts") or [])
        if not any(_similar(f, ct) for ct in claim_texts)
    ])
    cs["uncertain_claims"] = _dedupe_strings(cs.get("uncertain_claims") or [])
    data["credibility_signals"] = cs

    known = [bg] + claim_texts + claim_evidence
    layers = data.get("context_layers") or {}
    pruned_layers = {}
    for key, val in layers.items():
        text = str(val or "").strip()
        if not text or len(text) < 18:
            continue
        if any(_similar(text, ref) for ref in known if ref):
            continue
        pruned_layers[key] = text
    data["context_layers"] = pruned_layers

    ev_list = (data.get("evidence_traceability") or {}).get("evidence") or []
    unique_ev = []
    for ev in ev_list:
        passage = ev.get("supporting_passage") or ""
        stmt = ev.get("statement") or ""
        if any(_similar(passage, ce) or _similar(stmt, ct) for ce, ct in zip(claim_evidence, claim_texts)):
            continue
        if any(_similar(passage, stmt) for ct in claim_texts):
            continue
        unique_ev.append(ev)
    data["evidence_traceability"] = {"evidence": unique_ev}
    data["show_evidence_traceability"] = len(unique_ev) > 0

    first_claim = claim_texts[0] if claim_texts else ""
    if first_claim and _similar(bg, first_claim):
        hist["background"] = ""
        data["historical_context"] = hist

    data["show_overall_summary"] = bool(bg.strip()) and not _similar(bg, first_claim)
    data["show_key_insight"] = bool(first_claim) and not _similar(first_claim, bg)

    return data


def enrich_multi_source_comparison(msc: dict) -> dict:
    """Add field aliases the frontend already reads."""
    if not msc:
        return msc
    consensus = (
        msc.get("consensus_points")
        or msc.get("consensus")
        or msc.get("alignment")
        or []
    )
    disagreement = (
        msc.get("disagreement_points")
        or msc.get("disagreement")
        or msc.get("divergence")
        or []
    )
    msc = dict(msc)
    msc["consensus_points"] = _dedupe_strings(
        consensus if isinstance(consensus, list) else [str(consensus)]
    )
    msc["disagreement_points"] = _dedupe_strings(
        disagreement if isinstance(disagreement, list) else [str(disagreement)]
    )
    msc["consensus"] = msc["consensus_points"]
    msc["disagreement"] = msc["disagreement_points"]
    return msc


def serialize_analysis(
    analysis: ArticleAnalysis,
    article: Optional[dict] = None,
) -> dict:
    data = _prune_analysis_payload(_model_to_dict(analysis))
    data["multi_source_comparison"] = {
        "consensus_points": [],
        "disagreement_points": [],
        "sources": [],
        "consensus": [],
        "disagreement": [],
    }
    if article:
        data["article"] = {
            "title": article.get("title", ""),
            "source": article.get("source", ""),
            "link": article.get("link", ""),
            "date": article.get("date", ""),
            "thumbnail": article.get("thumbnail", ""),
        }
    return data


def serialize_synthesis_card(report: DiggiReport, query: str, articles: List[dict]) -> dict:
    """Lean cross-source card — no duplicate claims/credibility/history blocks."""
    msc = enrich_multi_source_comparison(_model_to_dict(report.cross_source_synthesis))
    source_names = [a.get("source", "Unknown") for a in articles]
    questions = _dedupe_strings(report.synthesis_questions or [])
    related = _dedupe_strings(report.synthesis_related_topics or [])

    alignment = (report.topic_alignment_note or "").strip()
    if len(articles) < 2:
        single_note = "Only one on-topic article was analyzed; cross-outlet comparison is limited."
        if single_note.lower() not in alignment.lower():
            alignment = f"{alignment} {single_note}".strip() if alignment else single_note

    return {
        "is_synthesis": True,
        "query": query,
        "synthesis_summary": (report.synthesis_summary or "").strip(),
        "topic_alignment_note": alignment,
        "article": {
            "title": f"Multi-source context: {query}",
            "source": ", ".join(source_names[:6]) if source_names else "No sources",
            "link": "",
            "date": "",
            "thumbnail": "",
        },
        "multi_source_comparison": msc,
        "exploratory_questions": {
            "questions": questions,
            "related_topics": related,
        },
    }


def build_response_payload(report: DiggiReport, articles: List[dict], query: str) -> List[dict]:
    payload = [serialize_synthesis_card(report, query, articles)]
    for i, analysis in enumerate(report.articles):
        article = articles[i] if i < len(articles) else None
        payload.append(serialize_analysis(analysis, article))
    return payload
