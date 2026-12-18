"""Small offline text classifier. Predictions are hints, never URL or access grants."""
from functools import lru_cache
import json
import math
from pathlib import Path
from .contextual_intent import normalize


def tokens(text):
    words = normalize(text).split()[:80]
    return sorted(set(words + [a + "_" + b for a, b in zip(words, words[1:])]))


@lru_cache(maxsize=1)
def load():
    try:
        data = json.loads(Path(__file__).with_name("intent_weights.json").read_text("utf8"))
        if data["version"] == 1:
            return data["labels"], data["weights"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return [], {}


def predict(text):
    labels, weights = load()
    if not labels:
        return "", 0.0
    scores = [0.0] * len(labels)
    for token in tokens(text):
        for idx, weight in enumerate(weights.get(token, ())):
            scores[idx] += weight / 1000
    top = max(scores)
    return labels[scores.index(top)], 1 / sum(math.exp(x - top) for x in scores)

