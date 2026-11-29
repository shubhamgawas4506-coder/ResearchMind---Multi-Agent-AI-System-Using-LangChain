import numpy as np

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def reciprocal_rank_fusion(rankings, k=60):

    scores = {}

    for ranking in rankings:

        for rank, index in enumerate(ranking, 1):
            scores[index] = scores.get(index, 0) + (
                1 / (k + rank)
            )

    return sorted(scores, key=scores.get, reverse=True)


class HybridRetriever:

    def __init__(self, embedder=None):

        self.embedder = embedder
        self.documents = []
        self.vectorizer = None
        self.matrix = None
        self.embeddings = None

    def fit(self, documents):

        self.documents = [
            dict(document)
            for document in documents
            if document.get("content", "").strip()
        ]

        self.vectorizer = None
        self.matrix = None
        self.embeddings = None

        if not self.documents:
            return self

        texts = [
            document["content"]
            for document in self.documents
        ]

        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=30000
        )

        try:
            self.matrix = self.vectorizer.fit_transform(texts)
        except ValueError:
            self.vectorizer = None

        if self.embedder is not None:
            self.embeddings = np.asarray(
                self.embedder.encode(texts)
            )

        return self

    def search(self, query, limit=5):

        if not self.documents or limit <= 0:
            return []

        rankings = []

        if self.matrix is not None:

            vector = self.vectorizer.transform([query])

            scores = cosine_similarity(
                vector, self.matrix
            )[0]

            rankings.append([
                int(index)
                for index in np.argsort(-scores)
                if scores[index] > 0
            ][:limit * 3])

        if self.embeddings is not None:

            vector = np.asarray(
                self.embedder.encode([query])
            )

            scores = cosine_similarity(
                vector, self.embeddings
            )[0]

            rankings.append([
                int(index)
                for index in np.argsort(-scores)
                if scores[index] > 0
            ][:limit * 3])

        indices = reciprocal_rank_fusion(rankings)

        return [
            self.documents[index]
            for index in indices[:limit]
        ]
