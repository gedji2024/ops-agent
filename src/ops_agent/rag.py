"""Runbook retrieval: section chunks, dense embeddings, FAISS inner-product index."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import faiss
import numpy as np

RUNBOOKS = Path(__file__).resolve().parents[2] / "runbooks"
Embedder = Callable[[list[str]], np.ndarray]


@dataclass(frozen=True)
class Chunk:
    runbook: str
    title: str
    section: str
    text: str


def load_chunks(folder: Path = RUNBOOKS) -> list[Chunk]:
    chunks = []
    for path in sorted(folder.glob("*.md")):
        head, *sections = re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
        rid, title = re.match(r"# (\S+) (.+)", head).groups()
        for s in sections:
            name, _, body = s.partition("\n")
            chunks.append(Chunk(rid, title, name.strip(), body.strip()))
    if not chunks:
        raise FileNotFoundError(f"no runbooks in {folder}")
    return chunks


def fastembed_embedder(model: str = "BAAI/bge-small-en-v1.5") -> Embedder:
    from fastembed import TextEmbedding

    m = TextEmbedding(model)
    return lambda texts: np.array(list(m.embed(texts)), dtype="float32")


class RunbookIndex:
    def __init__(self, embed: Embedder, folder: Path = RUNBOOKS):
        self.embed, self.chunks = embed, load_chunks(folder)
        self.full = {p.name.split("_")[0]: p.read_text(encoding="utf-8") for p in folder.glob("*.md")}
        x = self._norm(embed([f"{c.title}. {c.section}. {c.text}" for c in self.chunks]))
        self.index = faiss.IndexFlatIP(x.shape[1])
        self.index.add(x)

    @staticmethod
    def _norm(x: np.ndarray) -> np.ndarray:
        return (x / np.linalg.norm(x, axis=1, keepdims=True)).astype("float32")

    def search(self, query: str, k: int = 3) -> list[tuple[str, float]]:
        """Return the k best runbooks. A runbook scores as its best chunk."""
        scores, idx = self.index.search(self._norm(self.embed([query])), len(self.chunks))
        best: dict[str, float] = {}
        for s, i in zip(scores[0], idx[0]):
            best.setdefault(self.chunks[i].runbook, float(s))
        return list(best.items())[:k]
