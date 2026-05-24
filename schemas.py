from pydantic import BaseModel, Field
from typing import List


# ---------- 1. CLAIM LEVEL FOCUS ----------
class Claim(BaseModel):
    claim: str
    actors: List[str] = Field(default_factory=list)
    evidence: str = ""


class ClaimLevelFocus(BaseModel):
    claims: List[Claim] = Field(default_factory=list)


# ---------- 2. MULTI SOURCE COMPARISON ----------
class SourceComparison(BaseModel):
    source: str
    stance: str = ""
    key_points: List[str] = Field(default_factory=list)


class MultiSourceComparison(BaseModel):
    consensus_points: List[str] = Field(default_factory=list)
    disagreement_points: List[str] = Field(default_factory=list)
    sources: List[SourceComparison] = Field(default_factory=list)


# ---------- 3. EVIDENCE TRACEABILITY ----------
class EvidenceTrace(BaseModel):
    statement: str
    supporting_passage: str = ""
    source: str = ""
    link: str = ""


class EvidenceTraceability(BaseModel):
    evidence: List[EvidenceTrace] = Field(default_factory=list)


# ---------- 4. CREDIBILITY SIGNALS ----------
class CredibilitySignals(BaseModel):
    source_reliability: str = ""
    confidence_level: str = ""
    bias_notes: str = ""
    verified_facts: List[str] = Field(default_factory=list)
    uncertain_claims: List[str] = Field(default_factory=list)


# ---------- 5. HISTORICAL CONTEXT ----------
class TimelineEvent(BaseModel):
    date: str = ""
    event: str = ""


class HistoricalContext(BaseModel):
    background: str = ""
    timeline: List[TimelineEvent] = Field(default_factory=list)


# ---------- 6. PERSPECTIVES ----------
class Perspective(BaseModel):
    stakeholder: str
    viewpoint: str = ""
    reasoning: str = ""


class Perspectives(BaseModel):
    perspectives: List[Perspective] = Field(default_factory=list)


# ---------- 7. EXPLORATORY QUESTIONS ----------
class ExploratoryQuestions(BaseModel):
    questions: List[str] = Field(default_factory=list)
    related_topics: List[str] = Field(default_factory=list)


# ---------- CONTEXT LAYERS (Diggi extended framing) ----------
class ContextLayers(BaseModel):
    """Eight context dimensions from the Diggi context framework."""
    historical: str = ""
    political_institutional: str = ""
    economic: str = ""
    social_cultural: str = ""
    geographic_local: str = ""
    stakeholder_human: str = ""
    media_narrative: str = ""
    temporal: str = ""


# ---------- PER-ARTICLE ANALYSIS ----------
class ArticleAnalysis(BaseModel):
    claim_level_focus: ClaimLevelFocus = Field(default_factory=ClaimLevelFocus)
    multi_source_comparison: MultiSourceComparison = Field(default_factory=MultiSourceComparison)
    evidence_traceability: EvidenceTraceability = Field(default_factory=EvidenceTraceability)
    credibility_signals: CredibilitySignals = Field(default_factory=CredibilitySignals)
    historical_context: HistoricalContext = Field(default_factory=HistoricalContext)
    perspectives: Perspectives = Field(default_factory=Perspectives)
    exploratory_questions: ExploratoryQuestions = Field(default_factory=ExploratoryQuestions)
    context_layers: ContextLayers = Field(default_factory=ContextLayers)


# ---------- CROSS-SOURCE SYNTHESIS (LLM output) ----------
class CrossSourceSynthesis(BaseModel):
    """Cross-outlet comparison for the user's search topic."""
    synthesis_summary: str = ""
    topic_alignment_note: str = ""
    consensus_points: List[str] = Field(default_factory=list)
    disagreement_points: List[str] = Field(default_factory=list)
    sources: List[SourceComparison] = Field(default_factory=list)
    questions: List[str] = Field(default_factory=list)
    related_topics: List[str] = Field(default_factory=list)


# ---------- FULL DIGGI REPORT ----------
class DiggiReport(BaseModel):
    """One structured report: per-article analyses + cross-source synthesis."""
    articles: List[ArticleAnalysis] = Field(default_factory=list)
    cross_source_synthesis: MultiSourceComparison = Field(default_factory=MultiSourceComparison)
    synthesis_summary: str = ""
    topic_alignment_note: str = ""
    synthesis_questions: List[str] = Field(default_factory=list)
    synthesis_related_topics: List[str] = Field(default_factory=list)
