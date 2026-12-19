"""Tính năng 6: truy xuất chính sách có trích dẫn.

Ingest: mỗi mục "## ..." của một tài liệu là một chunk, id dạng doi_tra#2, kèm metadata.
Tìm:    BM25 (khớp từ) + vector n-gram ký tự (chịu được khác dấu, khác dạng từ), gộp bằng RRF k = 60.
Lọc:    chỉ tài liệu status = active; bản cũ (superseded) không vào kết quả.

Vector n-gram chạy offline, KHÔNG phải embedding ngữ nghĩa: API FIT-AI không có model embedding.
"""

from __future__ import annotations

import math
import re
import zlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .text import fold

CITATION_RE = re.compile(r"\[([a-z0-9_]+#\d+(?:\s*[,;]\s*[a-z0-9_]+#\d+)*)\]")
STOP = set("""shop minh em anh chi ban cho voi la co khong duoc bao nhieu nao the thi va hay o cua
a ah vay nhe oi muon hoi biet ve sao mai gi neu nhu de trong mot cac nhung""".split())


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    title: str
    heading: str
    text: str
    version: str
    status: str

    @property
    def indexed(self) -> str:
        return f"{self.title}. {self.heading}. {self.text}"  # gắn ngữ cảnh tài liệu vào chunk


def load_chunks(dirs: list[Path]) -> list[Chunk]:
    chunks = []
    for path in sorted(p for d in dirs for p in d.glob("*.md")):
        _, front, body = path.read_text(encoding="utf-8").split("---", 2)
        meta = dict(re.findall(r"^(\w+): (.+)$", front, re.M))
        for n, section in enumerate(re.split(r"^## ", body, flags=re.M)[1:], 1):
            heading, _, text = section.partition("\n")
            chunks.append(Chunk(f"{meta['doc_id']}#{n}", meta["doc_id"], meta["title"], heading.strip(),
                                " ".join(text.split()), meta["version"], meta["status"]))
    return chunks


def words(text: str) -> list[str]:
    """Âm tiết không dấu + cặp âm tiết liền nhau ("tra gop"), vì từ tiếng Việt thường có 2 âm tiết."""
    syl = re.findall(r"[a-z0-9]+", fold(text))
    return [s for s in syl if s not in STOP] + [f"{a}_{b}" for a, b in zip(syl, syl[1:])
                                                if a not in STOP and b not in STOP]


def _ngram_vector(text: str, dim: int = 1024) -> dict[int, float]:
    v: Counter[int] = Counter()
    for w in re.findall(r"[a-z0-9]+", fold(text)):
        if w not in STOP:
            w = f"#{w}#"
            for i in range(len(w) - 2):
                v[zlib.crc32(w[i:i + 3].encode()) % dim] += 1
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {k: x / norm for k, x in v.items()}


def rrf(rankings: list[list[int]], k: int = 60) -> list[int]:
    """Gộp theo thứ hạng, không cộng điểm vì hai thang điểm khác nhau."""
    score: Counter[int] = Counter()
    for ranking in rankings:
        for rank, i in enumerate(ranking, 1):
            score[i] += 1 / (k + rank)
    return [i for i, _ in score.most_common()]


class PolicyIndex:
    def __init__(self, dirs: list[Path]):
        self.chunks = [c for c in load_chunks(dirs) if c.status == "active"]
        self.docs = [Counter(words(c.indexed)) for c in self.chunks]
        self.avg_len = sum(sum(d.values()) for d in self.docs) / max(1, len(self.docs))
        self.df = Counter(t for d in self.docs for t in d)
        self.vectors = [_ngram_vector(c.indexed) for c in self.chunks]

    def _bm25(self, query: str, k1: float = 1.5, b: float = 0.75) -> list[int]:
        n, scores = len(self.docs), []
        for d in self.docs:
            length = sum(d.values())
            scores.append(sum(
                math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5)) * d[t] * (k1 + 1)
                / (d[t] + k1 * (1 - b + b * length / self.avg_len))
                for t in set(words(query)) if t in d))
        return [i for i in sorted(range(n), key=lambda i: -scores[i]) if scores[i] > 0]

    def _dense(self, query: str) -> list[int]:
        q = _ngram_vector(query)
        scores = [sum(x * v.get(k, 0.0) for k, x in q.items()) for v in self.vectors]
        return [i for i in sorted(range(len(scores)), key=lambda i: -scores[i]) if scores[i] > 0.05]

    def search(self, query: str, k: int = 3, mode: str = "hybrid") -> list[Chunk]:
        bm25 = self._bm25(query)
        if not bm25:  # không trùng từ nào có nghĩa: coi như kho không có
            return []
        order = {"bm25": lambda: bm25, "dense": lambda: self._dense(query),
                 "hybrid": lambda: rrf([bm25, self._dense(query)])}[mode]()
        return [self.chunks[i] for i in order[:k]]


def citations(text: str) -> list[str]:
    """Các mã nguồn được trích trong câu trả lời, theo thứ tự xuất hiện."""
    return [c for group in CITATION_RE.findall(text) for c in re.split(r"\s*[,;]\s*", group)]
