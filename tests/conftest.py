import hashlib

import numpy as np
import pytest

from ops_agent.guard import ApprovalStore
from ops_agent.rag import RunbookIndex


def bag_of_words(texts):
    """Small deterministic embedder, so unit tests need neither a model nor the network."""
    x = np.zeros((len(texts), 512), dtype="float32")
    for i, t in enumerate(texts):
        for w in t.lower().replace(".", " ").replace(",", " ").split():
            x[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % 512] += 1
        x[i, 0] += 0.01
    return x


@pytest.fixture(scope="session")
def index():
    return RunbookIndex(bag_of_words)


@pytest.fixture
def store():
    return ApprovalStore()
