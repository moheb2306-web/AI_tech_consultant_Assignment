"""Search over all chunks.

Why TF-IDF first: it needs no extra service, runs in milliseconds and is easy to explain.
It rebuilds itself automatically whenever the chunks in the database change.

🔴 YOUR WORK: add embedding search (for example sentence-transformers + Chroma) and compare
   both with evaluation/run_evals.py. Keep the one that wins on your numbers.
"""
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer

from app import db


@dataclass
class Hit:
    title: str
    url: str
    text: str
    kind: str
    image_url: str | None
    score: float


class Index:
    def __init__(self) -> None:
        self.fingerprint: tuple | None = None
        self.rows: list = []
        self.vectorizer: TfidfVectorizer | None = None
        self.matrix = None

    def _rebuild(self) -> None:
        self.rows = db.all_chunks()
        self.vectorizer, self.matrix = None, None
        if not self.rows:
            return
        documents = [f"{row['title']} {row['text']}" for row in self.rows]
        try:
            vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
            self.matrix = vectorizer.fit_transform(documents)
            self.vectorizer = vectorizer
        except ValueError:  # nothing but stop words
            self.rows = []

    def search(self, query: str, k: int = 5) -> list[Hit]:
        fingerprint = db.chunk_fingerprint()
        if fingerprint != self.fingerprint:
            self._rebuild()
            self.fingerprint = fingerprint
        if self.vectorizer is None:
            return []
        # TF-IDF rows are normalised, so a dot product is the cosine similarity.
        scores = (self.matrix @ self.vectorizer.transform([query]).T).toarray().ravel()
        best = scores.argsort()[::-1][:k]
        return [
            Hit(
                title=self.rows[i]["title"],
                url=self.rows[i]["url"],
                text=self.rows[i]["text"],
                kind=self.rows[i]["kind"],
                image_url=self.rows[i]["image_url"],
                score=float(scores[i]),
            )
            for i in best
            if scores[i] > 0
        ]


_index = Index()


def search(query: str, k: int = 5) -> list[Hit]:
    return _index.search(query, k)
