"""Entities — mirrors specs/001-research-to-graph/data-model.md.

Enums and dataclasses for the session-local MVP. Field-level invariants (e.g. 3..7
keywords, every edge sourced-or-hypothesis) are enforced in the engines/synthesizer,
not here, so this module stays a plain data layer.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional
import uuid
import time


def new_id() -> str:
    return str(uuid.uuid4())


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class TrustTag(str, Enum):
    USER = "user_untrusted"
    RESEARCH = "research_untrusted"
    SYSTEM = "system_trusted"


class NodeType(str, Enum):
    CENTER = "center"
    ADJACENT = "adjacent"
    UNKNOWN = "unknown"
    HYPOTHESIS = "hypothesis"
    SPEC_CANDIDATE = "spec_candidate"


class NodeStatus(str, Enum):
    SOURCED = "sourced"
    HYPOTHESIS = "hypothesis"
    NEEDS_REVIEW = "needs_review"


class NoveltyClass(str, Enum):
    OBVIOUS = "obvious"
    ADJACENT = "adjacent"
    SURPRISING = "surprising"
    CONTRARIAN = "contrarian"
    SPECULATIVE = "speculative"


class Relationship(str, Enum):
    EXPANDS = "expands"
    CONTRASTS = "contrasts"
    DEPENDS_ON = "depends_on"
    INSPIRES = "inspires"
    RISKS = "risks"


class ClaimType(str, Enum):
    FACT = "fact"
    INTERPRETATION = "interpretation"
    ANALOGY = "analogy"
    HYPOTHESIS = "hypothesis"


class ArtifactType(str, Enum):
    RESEARCH_BRIEF = "research_brief"
    FEATURE_SPEC = "feature_spec"
    PRODUCT_EPIC = "product_epic"
    EXPERIMENT_PLAN = "experiment_plan"
    READING_LIST = "reading_list"
    IMPLEMENTATION_BACKLOG = "implementation_backlog"


@dataclass
class User:
    """Authenticated identity (Firebase/Google OAuth `uid`). uid is the natural key."""
    uid: str
    email: Optional[str] = None
    created_at: str = field(default_factory=now_iso)
    last_login_at: str = field(default_factory=now_iso)


@dataclass
class PromptSession:
    raw_prompt: str                      # FR-002: stored verbatim
    id: str = field(default_factory=new_id)
    project_id: Optional[str] = None
    owner_id: Optional[str] = None       # Firebase uid of the creating user
    detected_domain: Optional[str] = None
    risk_markers: list[str] = field(default_factory=list)
    trust_tag: TrustTag = TrustTag.USER
    status: str = "intake"
    # FR-034: private workspace notes — NEVER sent to research unless user opts in.
    workspace_notes: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=now_iso)


@dataclass
class AnchoredIntent:
    session_id: str
    summary: str
    keywords: list[str]                  # FR-005: 3..7 (enforced in engine)
    id: str = field(default_factory=new_id)
    assumptions: list[str] = field(default_factory=list)
    ambiguities: list[str] = field(default_factory=list)
    confidence: float = 0.0
    clarifying_question: Optional[str] = None
    approved_by_user: bool = False
    edited_by_user: bool = False


@dataclass
class ResearchSource:
    title: str
    id: str = field(default_factory=new_id)
    url: Optional[str] = None
    origin: str = "web"                  # web | user_document
    quality_score: Optional[float] = None
    trust_tag: TrustTag = TrustTag.RESEARCH
    injection_flag: bool = False


@dataclass
class EvidenceCard:
    source_id: str
    summary: str
    claim_type: ClaimType
    id: str = field(default_factory=new_id)
    supports: str = ""
    confidence: float = 0.0


@dataclass
class GraphNode:
    label: str
    type: NodeType
    ring: int                            # 0 center, 1 first ring, 2 second ring
    id: str = field(default_factory=new_id)
    novelty_class: Optional[NoveltyClass] = None
    confidence: float = 0.0
    status: NodeStatus = NodeStatus.NEEDS_REVIEW


@dataclass
class GraphEdge:
    source: str
    target: str
    relationship: Relationship
    rationale: str                       # FR-013: required, non-empty
    why_pursue: str                      # FR-013: required, non-empty
    confidence: float                    # FR-013: required
    id: str = field(default_factory=new_id)
    evidence_ids: list[str] = field(default_factory=list)
    conflict_flag: bool = False


@dataclass
class Graph:
    session_id: str
    id: str = field(default_factory=new_id)
    version: int = 1
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    evidence: list[EvidenceCard] = field(default_factory=list)
    sources: list[ResearchSource] = field(default_factory=list)
    parent_graph_id: Optional[str] = None    # set when produced by pursue (lineage)
    created_at: str = field(default_factory=now_iso)

    @property
    def node_count(self) -> int:
        return len(self.nodes)


@dataclass
class Project:
    owner_id: Optional[str] = None
    id: str = field(default_factory=new_id)
    title: str = ""
    train_opt_in: bool = False               # Art. XI: no training without explicit opt-in
    created_at: str = field(default_factory=now_iso)
    deleted_at: Optional[str] = None


@dataclass
class Comment:
    target_id: str                           # node id / path id
    body: str
    author: str = "user"
    id: str = field(default_factory=new_id)
    created_at: str = field(default_factory=now_iso)


@dataclass
class SavedPath:
    graph_id: str
    node_sequence: list[str]
    id: str = field(default_factory=new_id)
    note: Optional[str] = None
    created_at: str = field(default_factory=now_iso)


@dataclass
class ExportArtifact:
    artifact_type: ArtifactType
    path_ids: list[str]
    content: str
    output_contract: dict
    id: str = field(default_factory=new_id)
    fmt: str = "markdown"
    approved_by_user: bool = False
    created_at: str = field(default_factory=now_iso)


def to_dict(obj) -> dict:
    """asdict with Enum -> value coercion for JSON serialization."""
    def coerce(v):
        if isinstance(v, Enum):
            return v.value
        if isinstance(v, list):
            return [coerce(x) for x in v]
        if isinstance(v, dict):
            return {k: coerce(x) for k, x in v.items()}
        return v
    return {k: coerce(v) for k, v in asdict(obj).items()}
