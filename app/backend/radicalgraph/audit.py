"""Append-only, HMAC hash-chained audit log — Constitution Article X.

Each entry stores HMAC(prev_hash || entry_json). Any deletion/edit of a single entry
breaks the chain and is detectable via verify_chain(). No raw secrets are stored.
This is tamper-EVIDENT, not write-once: nothing here prevents the log file being
truncated, rewritten or deleted. Real WORM means storage-layer object lock (S3 Object
Lock / GCS Bucket Lock), which is a deployment concern and is not implemented.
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


class ChainedAuditLog:
    """Append-only, HMAC hash-chained file sink (T076, Art. X / clarify Q10).

    Entries are appended as JSONL via O_APPEND and never rewritten in place by this
    class, so an out-of-band edit breaks the hash chain and is detectable on replay.
    That makes the log tamper-EVIDENT, not write-once: anything with filesystem access
    can still truncate, rewrite or delete the file, and this class cannot stop it or
    recover from it. Write-once (WORM) semantics require storage-layer object lock
    (S3 Object Lock / GCS Bucket Lock) at deploy time and are NOT provided here.
    The retention horizon stamped into the sidecar manifest on first write is a record
    of intent only; nothing enforces it.
    """

    def __init__(self, path: str, retention_days: int = 365):
        self.path = path
        self.retention_days = retention_days
        manifest = path + ".manifest.json"
        if not os.path.exists(manifest):
            with open(manifest, "w") as f:
                json.dump({"created_at": now_iso(), "retention_days": retention_days,
                           "mode": "append-only"}, f)

    def append(self, entry: dict) -> None:
        line = (json.dumps(entry, sort_keys=True) + "\n").encode()
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)

    def load_entries(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        with open(self.path) as f:
            return [json.loads(line) for line in f if line.strip()]


# Deprecated alias: the old name claimed WORM, the mechanism is append-only.
WormFileSink = ChainedAuditLog


class AuditLog:
    """In-process HMAC hash-chained audit trail.

    When no key is supplied the HMAC key is os.urandom(32) and is never persisted, so
    it is process-ephemeral: entries written by an earlier process CANNOT be verified
    after a restart, and verification therefore attests only to this process's own
    writes. Persistent key management (KMS/HSM) is not implemented.
    """

    GENESIS = "0" * 64

    def __init__(self, key: bytes | None = None, sink: ChainedAuditLog | None = None):
        # In production the key lives in a KMS/HSM; here it is per-process.
        self._key = key or os.urandom(32)
        self.entries: list[dict] = []
        self._prev = self.GENESIS
        self._sink = sink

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
        if self._sink is not None:
            self._sink.append(entry)
        return entry

    def verify_sink(self) -> bool:
        """Replay the persisted file against the in-memory chain (tamper check)."""
        if self._sink is None:
            return True
        persisted = self._sink.load_entries()
        return persisted == self.entries and self.verify_chain()

    def verify_chain(self) -> bool:
        """Recompute the chain over self.entries.

        Only attests to entries this process wrote: with the default ephemeral key
        there is no way to re-derive the HMAC for entries persisted by a previous
        process, so a restart makes older entries unverifiable rather than valid.
        """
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
