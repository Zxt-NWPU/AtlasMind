"""Local BM25 ranking adapted from SkillsMap's personal memory retrieval."""

import re
from collections import Counter
from math import log1p
from unicodedata import normalize

_TOKEN = re.compile(r"[a-z0-9_]+|[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af]+")
_COMMON_TERMS = {
    "学习",
    "用户",
    "继续",
    "现在",
    "可以",
    "这个",
    "那个",
    "一下",
    "需要",
    "我想",
    "怎么",
}


def terms(text: str):
    for word in _TOKEN.findall(normalize("NFKC", text).casefold()):
        if word.isascii() or len(word) < 3:
            yield word
        else:
            for i in range(len(word) - 1):
                yield word[i : i + 2]


def rank_documents(query: str, documents: list[str]) -> list[int]:
    """Return document indexes by relevance, breaking ties by input order."""
    keywords = set(terms(query)) - _COMMON_TERMS
    if not keywords or not documents:
        return list(range(len(documents)))

    counts = [Counter(terms(doc)) for doc in documents]
    lengths = [sum(count.values()) for count in counts]
    mean = sum(lengths) / len(counts) or 1
    matches = [sorted(keywords.intersection(count)) for count in counts]
    document_frequency = Counter(term for matched in matches for term in matched)
    weights = {
        term: log1p((len(counts) - count + 0.5) / (count + 0.5))
        for term, count in document_frequency.items()
    }
    scores = []
    for count, length, matched in zip(counts, lengths, matches, strict=True):
        length_norm = 1.2 * (0.25 + 0.75 * length / mean)
        scores.append(
            sum(
                weights[term] * count[term] * 2.2 / (count[term] + length_norm)
                for term in matched
            )
        )
    return sorted(range(len(documents)), key=scores.__getitem__, reverse=True)


def history_context(history, query):
    rows = [
        {key: row[key][:1300] for key in ("user", "reply", "outcome") if key in row}
        for row in history[-80:]
    ]
    if len(rows) <= 10:
        return rows

    # Keep the last six turns intact and fill four slots with relevant earlier turns.
    earlier = rows[:-6][::-1]
    documents = [row.get("user", "") + "\n" + row.get("reply", "") for row in earlier]
    chosen = rank_documents(query, documents)[:4]
    recalled = [
        {**earlier[i], "older_context": True} if i >= 4 else earlier[i]
        for i in sorted(chosen, reverse=True)
    ]
    return recalled + rows[-6:]


def select_passages(text, query, budget):
    """Rank overlapping windows and reserve space for coverage outside the top cluster."""
    if len(text) <= budget:
        return text
    step = 720
    starts = list(range(0, len(text), step))
    chunks = [text[start : start + 800] for start in starts]
    limit = max(2, budget // 860)
    ranked = rank_documents(query, chunks)
    keys = set(terms(query)) - _COMMON_TERMS
    seen = set()
    selected = set()
    # Use at most 2/3 of the budget for distinct high-relevance passages.
    for index in ranked:
        part = chunks[index]
        if part in seen or keys.isdisjoint(terms(part)):
            continue
        selected.add(index)
        seen.add(part)
        if len(selected) >= limit * 2 // 3:
            break
    # Fill gaps by distance along the document. For generic queries include both ends.
    selected.add(0)
    while len(selected) < limit and len(selected) < len(starts):
        selected.add(
            max(range(len(starts)), key=lambda j: min(abs(j - k) for k in selected))
        )
    return "\n".join(
        f"〔第 {starts[i] + 1} 字起〕{chunks[i]}" for i in sorted(selected)
    )
