"""Tiny bilingual nearest-neighbour intent classifier, trained locally at startup.

This model is limited to selecting a read-only tool. Its vote is never a
probability, a compliance score, a number used for pricing or permission to act.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import json
import math
import re
import unicodedata

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_AR = str.maketrans("إأآىؤئـ", "ااايوي ")
_NOISE = set(("a an how is do does i we you of what my the our can be to it in on for by this me at if are "
              "that will would its please did with could as there tell should about was so and it s get "
              "ما ماذا لماذا هل كيف من ان في ما هي هذا هذه لو و التي علي عن الذي هو كم اذا لي يتم").split())


def normalize(text):
    raw = unicodedata.normalize("NFKC", text).lower().translate(_DIGITS).translate(_AR)
    raw = "".join(c for c in raw if unicodedata.category(c) not in {"Mn", "Cf"})
    return " ".join(re.findall(r"[a-z]+|[ء-ي]+|\d+", raw))


def _features(sentence):
    words = [w for w in normalize(sentence).split() if w not in _NOISE and not w.isdigit()]
    features = {}
    for w in words:
        features["=" + w] = 1.9
        token = "_" + w + "_"
        for size in (3, 4):
            for i in range(len(token) - size + 1):
                features[token[i:i+size]] = 1
    for a, b in zip(words, words[1:]):
        features[a + " " + b] = 1.15
    return features


class IntentModel:
    def __init__(self, examples):
        rows = [(k, _features(q)) for k, examples_for_k in examples.items() for q in examples_for_k]
        self.size = len(rows)
        documents = Counter(feature for _, row in rows for feature in row)
        self.idf = {t: math.log((self.size + 1) / (n + 1)) + 1 for t, n in documents.items()}
        self.rows = [(k, self.vector(x)) for k, x in rows]

    def vector(self, features):
        # Count unseen features in the norm. A long unrelated question with one
        # known token should not score like a short, exact question.
        weighted = {key: tf * self.idf.get(key, 4.3) for key, tf in features.items()}
        norm = math.sqrt(sum(v * v for v in weighted.values())) or 1
        return {key: val / norm for key, val in weighted.items() if key in self.idf}

    def predict(self, text):
        vector = self.vector(_features(text))
        votes = defaultdict(list)
        for intent, row in self.rows:
            smaller, bigger = (row, vector) if len(row) < len(vector) else (vector, row)
            score = sum(v * bigger.get(k, 0) for k, v in smaller.items())
            votes[intent].append(score)
        ranking = []
        for intent, sims in votes.items():
            a, b, c = sorted(sims, reverse=True)[:3]
            ranking.append((0.7*a + 0.2*b + 0.1*c, a, intent))
        ranking.sort(reverse=True)
        score, similarity, best = ranking[0]
        if similarity < 0.28 or score < 0.24 or score - ranking[1][0] < 0.027:
            best = "clarify"
        return {"intent": best, "nearest_similarity": round(min(similarity, 1), 3),
                "examples": self.size, "classifier": "bilingual-tfidf-knn-v1"}


MODEL = IntentModel(json.loads(Path(__file__).with_name("data").joinpath("intent_examples.json").read_text(encoding="utf-8")))
