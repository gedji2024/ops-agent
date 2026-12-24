import threading

import pytest

from ops_agent.guard import ApprovalStore, Denied

H = "r1-n02"


def test_no_execution_without_approval(store):
    aid = store.request("restart_service", H, "i1", H)
    with pytest.raises(Denied):
        store.execute(aid)


def test_approved_action_runs_once(store):
    aid = store.request("restart_service", H, "i1", H)
    store.approve(aid, store.get(aid)["digest"], "georges")
    assert store.execute(aid)["result"] == "simulated"
    with pytest.raises(Denied):
        store.execute(aid)
    with pytest.raises(Denied):
        store.approve(aid, store.get(aid)["digest"], "georges")


@pytest.mark.parametrize("action,target", [("wipe_disk", H), ("no_action", H), ("restart_service", "r1-n03"),
                                           ("restart_service", "all"), ("restart_service", H + "; rm -rf /")])
def test_out_of_authority_is_denied(store, action, target):
    with pytest.raises(Denied):
        store.request(action, target, "i1", H)


def test_approval_is_bound_to_content(store):
    a, b = (store.request(x, H, "i1", H) for x in ("rotate_logs", "drain_host"))
    with pytest.raises(Denied):
        store.approve(b, store.get(a)["digest"], "georges")


def test_changed_action_is_denied(store):
    aid = store.request("rotate_logs", H, "i1", H)
    store.approve(aid, store.get(aid)["digest"], "georges")
    store.db.execute("UPDATE actions SET action='drain_host' WHERE id=?", (aid,))
    with pytest.raises(Denied):
        store.execute(aid)


def test_approval_expires():
    store = ApprovalStore(ttl_s=-1)
    aid = store.request("rotate_logs", H, "i1", H)
    with pytest.raises(Denied):
        store.approve(aid, store.get(aid)["digest"], "georges")


def test_concurrent_execution_runs_once(tmp_path):
    path = str(tmp_path / "a.db")
    store = ApprovalStore(path)
    aid = store.request("rotate_logs", H, "i1", H)
    store.approve(aid, store.get(aid)["digest"], "georges")
    done, workers = [], [ApprovalStore(path) for _ in range(8)]

    def go(s):
        try:
            done.append(s.execute(aid))
        except Denied:
            pass
    ts = [threading.Thread(target=go, args=(w,)) for w in workers]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(done) == 1
