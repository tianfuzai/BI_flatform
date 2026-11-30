"""轻量检索器。

没上向量库：语料规模只有几十条，用字符二元组 + TF-IDF 余弦相似度就够，
好处是不用下载 embedding 模型、离线能跑，答辩机上也不会因为网络挂掉。
"""

import math
import re
from collections import Counter

from .corpus import build_documents


_WORD_RE = re.compile(r"[a-zA-Z0-9_.]+")
_CHAR_RE = re.compile(r"[\u4e00-\u9fa5]")


def tokenize(text: str) -> list[str]:
    """英文按词切，中文按单字 + 二元组切，覆盖面比单纯分词更稳。"""
    text = (text or "").lower()
    tokens = _WORD_RE.findall(text)
    chars = _CHAR_RE.findall(text)
    tokens.extend(chars)
    tokens.extend(chars[i] + chars[i + 1] for i in range(len(chars) - 1))
    return tokens


class Retriever:
    def __init__(self):
        self._docs: list[dict] = []
        self._vectors: list[dict[str, float]] = []
        self._idf: dict[str, float] = {}
        self._loaded = False

    def refresh(self) -> None:
        self._docs = build_documents()
        doc_tokens = [Counter(tokenize(d["title"] + " " + d["text"])) for d in self._docs]
        n = len(self._docs) or 1

        df: Counter = Counter()
        for tokens in doc_tokens:
            for token in tokens:
                df[token] += 1
        self._idf = {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}

        self._vectors = []
        for tokens in doc_tokens:
            vec = {t: (1 + math.log(c)) * self._idf.get(t, 1.0) for t, c in tokens.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self._vectors.append({t: v / norm for t, v in vec.items()})
        self._loaded = True

    def _ensure(self) -> None:
        if not self._loaded:
            self.refresh()

    def search(self, query: str, top_k: int = 3, kind: str | None = None) -> list[dict]:
        self._ensure()
        counts = Counter(tokenize(query))
        vec = {t: (1 + math.log(c)) * self._idf.get(t, 1.0) for t, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vec = {t: v / norm for t, v in vec.items()}

        scored = []
        for doc, dv in zip(self._docs, self._vectors):
            if kind and doc["kind"] != kind:
                continue
            score = sum(vec.get(t, 0.0) * w for t, w in dv.items())
            if score > 0:
                scored.append((score, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [dict(doc, score=round(score, 4)) for score, doc in scored[:top_k]]


retriever = Retriever()
