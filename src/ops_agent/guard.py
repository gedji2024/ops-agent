"""Authority checks. They run in code, outside the model, so a hijacked model cannot skip them."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import uuid

ACTIONS = {"drain_host", "page_facilities", "rotate_logs", "restart_service", "reroute_traffic",
           "rotate_certificate", "scale_out", "no_action"}
HOST = re.compile(r"r\d-n\d{2}")


class Denied(Exception):
    """The request is outside the authority of the agent or of the caller."""


def digest(action: str, target: str, incident: str) -> str:
    return hashlib.sha256(json.dumps([action, target, incident]).encode()).hexdigest()


class ApprovalStore:
    """An action runs only after one human approval, bound to its exact content, usable once."""

    def __init__(self, path: str = ":memory:", ttl_s: float = 900):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.ttl_s = ttl_s
        self.db.execute("CREATE TABLE IF NOT EXISTS actions(id TEXT PRIMARY KEY, action TEXT, target TEXT,"
                        " incident TEXT, digest TEXT, status TEXT, created REAL, approver TEXT)")

    def request(self, action: str, target: str, incident: str, allowed_host: str) -> str:
        if action not in ACTIONS or action == "no_action":
            raise Denied(f"action not allowed: {action}")
        if not HOST.fullmatch(target) or target != allowed_host:
            raise Denied(f"target outside this incident: {target}")
        aid = uuid.uuid4().hex
        self.db.execute("INSERT INTO actions VALUES(?,?,?,?,?,'pending',?,NULL)",
                        (aid, action, target, incident, digest(action, target, incident), time.time()))
        return aid

    def get(self, aid: str) -> dict:
        cur = self.db.execute("SELECT * FROM actions WHERE id=?", (aid,))
        row = cur.fetchone()
        if row is None:
            raise Denied("unknown action")
        return dict(zip([c[0] for c in cur.description], row))

    def approve(self, aid: str, expected_digest: str, approver: str) -> None:
        row = self.get(aid)
        if row["digest"] != expected_digest:
            raise Denied("approval does not match the action content")
        n = self.db.execute("UPDATE actions SET status='approved', approver=? WHERE id=? AND status='pending'"
                            " AND created>?", (approver, aid, time.time() - self.ttl_s)).rowcount
        if n != 1:
            raise Denied("action is not pending or has expired")

    def reject(self, aid: str, expected_digest: str, approver: str) -> dict:
        """A rejected action is closed for good. An expired one can still be rejected: nothing runs."""
        row = self.get(aid)
        if row["digest"] != expected_digest:
            raise Denied("rejection does not match the action content")
        n = self.db.execute("UPDATE actions SET status='rejected', approver=? WHERE id=? AND status='pending'",
                            (approver, aid)).rowcount
        if n != 1:
            raise Denied("action is not pending")
        return {"id": aid, "action": row["action"], "target": row["target"], "result": "rejected"}

    def execute(self, aid: str) -> dict:
        row = self.get(aid)
        if digest(row["action"], row["target"], row["incident"]) != row["digest"]:
            raise Denied("action content changed after the request")
        # The conditional update is atomic: two concurrent calls cannot both run the action.
        n = self.db.execute("UPDATE actions SET status='executed' WHERE id=? AND status='approved'"
                            " AND created>?", (aid, time.time() - self.ttl_s)).rowcount
        if n != 1:
            raise Denied("action has no valid approval")
        return {"id": aid, "action": row["action"], "target": row["target"], "result": "simulated"}
