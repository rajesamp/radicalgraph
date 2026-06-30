"""Append-only, HMAC hash-chained audit log — Constitution Article X.

Each entry stores HMAC(prev_hash || entry_json). Any deletion/edit of a single entry
breaks the chain and is detectable via verify_chain(). No raw secrets are stored.
WORM backing (object-lock) is a deployment concern; this is the in-process writer.
"""
from __future__ import annotations
import hmac
import hashlib
import json
import os
from typing import Optional
from .models import now_iso

_SECRET_PATTERNS = ("sk-ant-", "ghp_", "AKIA", "-----BEGIN")


def _redact(obj):
    """Never log raw secrets (Art. X)."""
    s = json.dumps(obj, sort_keys=True)
    for p in _SECRET_PATTERNS:
        if p in s:
            return {"_redacted": True}
    return obj


class AuditLog:
    GENESIS = "0" * 64

    def __init__(self, key: bytes | None = None):
        # In production the key lives in a KMS/HSM; here it is per-process.
        self._key = key or os.urandom(32)
        self.entries: list[dict] = []
        self._prev = self.GENESIS

    def record(self, *, actor: str, user_action: str,
               tool_call_intent: Optional[str] = None,
               contract_decision: Optional[str] = None,
               data_source_refs: Optional[list[str]] = None,
               export_action: Optional[str] = None,
               policy_verdict: Optional[str] = None) -> dict:
        body = {
            "occurred_at": now_iso(),
            "actor": actor,
            "user_action": user_action,
            "tool_call_intent": tool_call_intent,
            "contract_decision": contract_decision,
            "data_source_refs": data_source_refs or [],
            "export_action": export_action,
            "policy_verdict": policy_verdict,
        }
        body = _redact(body)
        payload = json.dumps(body, sort_keys=True).encode()
        chained = hmac.new(self._key, self._prev.encode() + payload,
                           hashlib.sha256).hexdigest()
        entry = {**body, "prev_hash": self._prev, "hash": chained}
        self.entries.append(entry)
        self._prev = chained
        return entry

    def verify_chain(self) -> bool:
        prev = self.GENESIS
        for e in self.entries:
            body = {k: v for k, v in e.items() if k not in ("prev_hash", "hash")}
            payload = json.dumps(body, sort_keys=True).encode()
            expect = hmac.new(self._key, prev.encode() + payload,
                              hashlib.sha256).hexdigest()
            if e.get("prev_hash") != prev or e.get("hash") != expect:
                return False
            prev = e["hash"]
        return True
