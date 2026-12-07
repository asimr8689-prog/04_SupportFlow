"""Offline BM25 retrieval over published knowledge-base articles."""

import math
from collections import Counter

from .text import sentences, tokens, truncate

K1, B = 1.4, 0.7


def search(
    articles: list[dict],
    query: str,
    category: str | None = None,
    limit: int = 5,
    min_matches: int = 1,
) -> list[dict]:
    terms = set(tokens(query))
    if not terms or not articles:
        return []
    docs = [
        Counter(tokens(a["title"]) * 3 + tokens(" ".join(a["tags"])) * 2 + tokens(a["body"]))
        for a in articles
    ]
    average = sum(sum(d.values()) for d in docs) / len(docs) or 1
    frequency = Counter(term for d in docs for term in d)
    results = []
    for article, doc in zip(articles, docs, strict=True):
        matched = sorted(t for t in terms if doc[t])
        if len(matched) < min(min_matches, len(terms)):
            continue
        length = sum(doc.values())
        score = 0.0
        for term in matched:
            idf = math.log(1 + (len(docs) - frequency[term] + 0.5) / (frequency[term] + 0.5))
            score += idf * doc[term] * (K1 + 1) / (doc[term] + K1 * (1 - B + B * length / average))
        if category and article["category"] == category:
            score *= 1.25
        results.append(
            {
                "article_id": article["id"],
                "title": article["title"],
                "category": article["category"],
                "score": round(score, 3),
                "matched_terms": matched,
                "excerpt": excerpt(article["body"], terms),
                "source": "knowledge_base",
            }
        )
    results.sort(key=lambda r: (-r["score"], r["article_id"]))
    return results[:limit]


def excerpt(body: str, terms: set[str], limit: int = 320) -> str:
    """Best-matching sentences, verbatim, in their original order."""
    parts = sentences(body)
    ranked = sorted(range(len(parts)), key=lambda i: (-len(terms & set(tokens(parts[i]))), i))
    return truncate(" ".join(parts[i] for i in sorted(ranked[:2])), limit)
