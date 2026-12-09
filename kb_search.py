"""Tiny RAG retriever: TF-IDF over the knowledge base. Returns top passages WITH sources."""
import json, os
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

_PATH = os.path.join(os.path.dirname(__file__), "data", "knowledge_base.json")
_KB = json.load(open(_PATH, encoding="utf-8"))
_DOCS = [f'{e["topic"]} {e["tags"]} {e["text"]}' for e in _KB]
_VEC = TfidfVectorizer(ngram_range=(1, 2), stop_words="english").fit(_DOCS)
_MAT = _VEC.transform(_DOCS)


def search(query: str, k: int = 3, min_score: float = 0.05) -> list[dict]:
    sims = cosine_similarity(_VEC.transform([query]), _MAT)[0]
    top = sims.argsort()[::-1][:k]
    return [{**_KB[i], "score": round(float(sims[i]), 3)} for i in top if sims[i] >= min_score]


def get_by_ids(ids: list[str]) -> list[dict]:
    """Fetch reviewed entries by id (used for the fixed 'after a scam' steps)."""
    by_id = {e["id"]: e for e in _KB}
    return [by_id[i] for i in ids if i in by_id]
