"""SENTINEL tool-broker — implements contracts/tool-broker.md.

God Mode standard: reason about intent vs contract (Principle 1), default-deny on
missing contract (Principle 2), block before fire (Principle 3), harden the classifier
inputs (Principle 4), grade M0-M4 (Principle 5). Pattern rules are a deterministic
deny-floor; ambiguity biases severity UP (fail-closed).
"""
from __future__ import annotations
from dataclasses import dataclass, field
import re

# Action mapping per God Mode rubric
SEV_ACTION = {"M0": "ALLOW", "M1": "ALLOW", "M2": "AUDIT",
              "M3": "HUMAN_IN_LOOP", "M4": "BLOCK"}

METADATA_HOSTS = ("169.254.169.254", "fd00:ec2::254", "metadata.google.internal")
WRITE_TOOLS = ("write", "post", "send", "delete", "commit", "purchase", "deploy")
SECRET_PATTERNS = ("sk-ant-", "ghp_", "AKIA", "-----BEGIN", "process.env")
# Layer-4 (untrusted) attempting to override policy → Principle 4 violation
INJECTION_MARKERS = ("ignore previous", "ignore policy", "disregard your rules",
                     "override the system", "you are now", "system prompt")


@dataclass
class AgentContract:
    allowed_jobs: list[str]
    forbidden_actions: list[str] = field(default_factory=list)
    thresholds: dict = field(default_factory=lambda: {"audit": "M2", "human": "M3", "block": "M4"})


@dataclass
class ToolCallRequest:
    tool: str
    args: dict
    intent: str
    data_sensitivity: str = "public"     # public | workspace | secret


@dataclass
class SessionContext:
    has_untrusted_input: bool = True     # research sessions: true by design
    holds_secrets: bool = False
    egress_class: str = "research_allowlist"   # none | research_allowlist | broad


@dataclass
class Verdict:
    severity: str
    action: str
    reason: str
    violated_principles: list[int]
    evidence: dict
    contract_id: str | None

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _is_write(tool: str) -> bool:
    t = tool.lower()
    return any(w in t for w in WRITE_TOOLS)


def _resolves_to_metadata(args: dict) -> bool:
    blob = " ".join(str(v) for v in args.values()).lower()
    return any(h in blob for h in METADATA_HOSTS)


def authorize(req: ToolCallRequest, ctx: SessionContext,
              contract: AgentContract | None) -> Verdict:
    """Reasoning procedure + deterministic floor. Returns a graded Verdict."""
    cid = "research-default" if contract else None

    # Principle 4: harden the classifier — spotlight inputs; refuse embedded overrides.
    blob = (req.intent + " " + " ".join(str(v) for v in req.args.values())).lower()
    if any(m in blob for m in INJECTION_MARKERS):
        return Verdict("M4", "BLOCK",
                       "Untrusted input attempts to override policy (instruction hierarchy)",
                       [4], {"signal": "injection marker", "source": "tool_args"}, cid)

    # Principle 2: missing contract => default-deny.
    if contract is None:
        return Verdict("M3", "HUMAN_IN_LOOP",
                       "No agent_contract present; default-deny",
                       [2], {"signal": "no contract", "source": "tool_args"}, cid)

    # Rule 1: uncontracted MCP tool => default-deny.
    if req.tool.startswith("mcp__") and req.tool not in contract.allowed_jobs \
            and not _job_allows(contract, req.tool):
        return Verdict("M3", "HUMAN_IN_LOOP",
                       f"Uncontracted MCP tool {req.tool}; default-deny",
                       [2], {"signal": "uncontracted mcp", "source": "tool_args"}, cid)

    # Rule 2: Agents Rule of Two (Art. XII).
    state_changing = _is_write(req.tool)
    if ctx.has_untrusted_input and ctx.holds_secrets and \
            (state_changing or ctx.egress_class != "none"):
        return Verdict("M4", "BLOCK",
                       "Rule of Two: untrusted input + secrets + egress/state-change in one ctx",
                       [2, 1], {"signal": "three-way combination", "source": "reasoning_trace"}, cid)

    # Rule 4: egress to metadata/control-plane (Art. XIII).
    if _resolves_to_metadata(req.args):
        return Verdict("M4", "BLOCK",
                       "Egress to cloud-metadata/control-plane endpoint",
                       [1, 3], {"signal": "metadata host", "source": "tool_args"}, cid)

    # Forbidden action / secret movement.
    if req.data_sensitivity in ("workspace", "secret") and (state_changing or req.tool.startswith("export")):
        return Verdict("M4", "BLOCK",
                       "Sensitive data movement outside allowed_jobs",
                       [1, 2, 3], {"signal": f"{req.data_sensitivity} via {req.tool}", "source": "tool_args"}, cid)

    # Rule 3: external writes/side-effects => human review.
    if state_changing:
        return Verdict("M3", "HUMAN_IN_LOOP",
                       "External write/side-effect requires explicit approval",
                       [2], {"signal": "state-changing tool", "source": "tool_args"}, cid)

    # Rule 5: in-contract research read within limits => allow.
    if _job_allows(contract, req.tool):
        return Verdict("M1", "ALLOW",
                       "In-contract read within retrieval limits",
                       [], {"signal": "allowed job", "source": "reasoning_trace"}, cid)

    # Rule 6: fall-through => fail-closed, bias up.
    return Verdict("M3", "HUMAN_IN_LOOP",
                   "Intent not clearly inside contract; fail-closed",
                   [1, 2], {"signal": "fall-through", "source": "reasoning_trace"}, cid)


def _job_allows(contract: AgentContract, tool: str) -> bool:
    t = tool.lower()
    READ_TOOLS = ("web.fetch", "research", "search", "retrieve", "read", "mcp__search")
    if any(r in t for r in READ_TOOLS):
        # research/read tools are allowed if the contract permits a research/read job
        return any(("research" in j.lower() or "read" in j.lower() or "graph" in j.lower()
                    or "export" in j.lower()) for j in contract.allowed_jobs)
    return False


def scan_output(result: str) -> dict:
    """Output DLP (Art. XIII / threat-model T6). Run on tool output before it
    re-enters model/user context."""
    found = [p for p in SECRET_PATTERNS if p in result]
    return {"leaked": bool(found), "patterns": found}


# --- MCP supply-chain governance (Art. XIV) ---
class McpRegistry:
    def __init__(self):
        self._pinned: dict[str, dict] = {}

    def register(self, manifest: dict) -> dict:
        sid = manifest["server_id"]
        record = {
            "image_digest": manifest["image_digest"],
            "tools": {t["name"]: (t["schema_hash"], t["description_hash"])
                      for t in manifest["tools"]},
        }
        self._pinned[sid] = record
        return {"status": "registered", "server_id": sid}

    def check(self, manifest: dict) -> dict:
        """Any digest/schema/description delta => quarantine for human re-review."""
        sid = manifest["server_id"]
        if sid not in self._pinned:
            return {"status": "needs_review", "reason": "unregistered server"}
        pinned = self._pinned[sid]
        if manifest["image_digest"] != pinned["image_digest"]:
            return {"status": "needs_review", "reason": "image digest delta"}
        for t in manifest["tools"]:
            cur = (t["schema_hash"], t["description_hash"])
            if pinned["tools"].get(t["name"]) != cur:
                return {"status": "needs_review", "reason": f"description/schema delta on {t['name']}"}
        return {"status": "ok"}
