"""Offline conditional hypotheses. Rules describe tests, never observed outcomes."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    title: str
    terms: str
    outcome: str
    check: str
    follow_up: str
    topic: str = ""


SECURITY = (
    Rule("Scope permissions", "privilege privileges permissions access agents roles",
         "Restricting each agent to its task could reduce unrelated actions it can take.",
         "Compare allowed actions and successful tasks before and after narrowing one role.", "Shorten key lifetime", "least-privilege"),
    Rule("Shorten key lifetime", "identity credentials keys tokens authentication",
         "Short-lived identities could shorten the window for reusing leaked credentials.",
         "Compare expiration windows and renewal failures on one test workload.", "Scope permissions", "identity"),
    Rule("Isolate retrieved text", "injection rag retrieved retrieval prompts prompt",
         "Separating retrieved text from instructions could reduce unintended tool choices.",
         "Replay the same synthetic documents with and without isolation and count unexpected choices.", "Gate sensitive actions", "injection"),
    Rule("Limit outbound traffic", "egress outbound network traffic connections",
         "Restricting outbound destinations could reduce unexpected connections.",
         "Compare unexpected destinations and blocked legitimate calls on a test workload.", "Block metadata access", "egress"),
    Rule("Block metadata access", "metadata imds cloud",
         "Isolating cloud metadata could reduce unintended credential exposure.",
         "Compare policy decisions for mock metadata requests and ordinary service traffic.", "Limit outbound traffic", "metadata"),
    Rule("Review package installs", "supply chain packages dependencies install software",
         "Reviewing install hooks could catch unexpected code before deployment.",
         "Compare flagged hooks against a manually reviewed package list.", "Test recovery", "supply"),
    Rule("Verify audit records", "audit logs logging trace tamper",
         "Chaining audit records could make changes to past actions easier to detect.",
         "Compare detection of edits in two copies of a synthetic event log.", "Reduce alert noise", "audit"),
    Rule("Gate sensitive actions", "approval tools agents actions automation",
         "A review step could reduce unintended actions but slow completion.",
         "Compare unintended actions and completion times on the same simulated tasks.", "Verify audit records"),
    Rule("Test recovery", "recovery rollback outage failures availability",
         "A rehearsed rollback could shorten recovery after a policy change.",
         "Time a simulated recovery with and without the rollback checklist.", "Verify audit records"),
    Rule("Reduce alert noise", "alerts monitoring detection triage",
         "Grouping duplicate alerts could shorten triage but hide distinct events.",
         "Compare review time and missed events on a labeled sample.", "Verify audit records"),
)

GENERAL = (
    Rule("Test a smaller scope", "plan project scope schedule deadline time",
         "Reducing the first milestone could shorten time to completion.",
         "Compare elapsed time and omitted requirements for two scopes.", "Reduce handoffs"),
    Rule("Simplify sign-up", "signup registration attendance event workshop",
         "Fewer registration steps could increase completed sign-ups.",
         "Compare completion rates for short and long forms with similar audiences.", "Send a reminder"),
    Rule("Send a reminder", "attendance workshop event participants community",
         "A reminder could reduce missed commitments.",
         "Compare attendance among invited groups with and without a reminder.", "Simplify sign-up"),
    Rule("Clarify the first step", "onboarding adoption users beginners learning",
         "A worked example could increase first-attempt success.",
         "Compare unaided completions with and without the example.", "Add early feedback"),
    Rule("Check capacity", "capacity demand growth load traffic queue",
         "Higher demand could increase waiting time if capacity stays fixed.",
         "Compare wait times at two demand levels with the same staffing.", "Reduce handoffs"),
    Rule("Reduce handoffs", "team teams coordination delay workflow",
         "Fewer handoffs could reduce delays between steps.",
         "Compare time spent waiting between owners on similar tasks.", "Test a smaller scope"),
    Rule("Try a lower cost", "budget cost price pricing sales",
         "A cheaper option could increase uptake while reducing revenue per user.",
         "Compare uptake and total revenue across comparable offers.", "Check capacity"),
    Rule("Add early feedback", "quality errors mistakes feedback accuracy",
         "An early review could reduce rework later.",
         "Compare hours of rework with and without an early review.", "Clarify the first step"),
)


# Domain triggers are narrower than the rank signals. "Access" or "agents"
# alone should not turn an unrelated question into a cloud-security prompt.
SECURITY_TERMS = frozenset("""
    security cybersecurity injection rag egress imds malware credentials
    identity authentication privilege permissions metadata dependencies
    audit tamper rollback alerts tokens
""".split())


def choose_rules(words):
    if (words & SECURITY_TERMS or {"supply", "chain"} <= words
            or {"cloud", "agents"} <= words):
        return SECURITY
    return GENERAL
