"""Five clearly separate topics, six cards each: vectors near one axis, own words."""

import numpy as np

TOPICS = {
    "notes": "lecture notes students sync notebook",
    "budget": "budget money expenses family savings",
    "fitness": "workout gym running fitness training",
    "music": "music playlist guitar songs audio",
    "travel": "travel flights hotels trips booking",
}
DIM = 384


def cards() -> tuple[list[str], np.ndarray, list[str]]:
    rng = np.random.default_rng(7)
    ids, vectors, texts = [], [], []
    for axis, (topic, words) in enumerate(TOPICS.items()):
        for n in range(6):
            vector = np.zeros(DIM)
            vector[axis] = 1.0
            vector += rng.normal(0, 0.05, DIM)
            ids.append(f"card_{topic}{n}")
            vectors.append(vector / np.linalg.norm(vector))
            texts.append(f"{words} app number {n}")
    return ids, np.array(vectors), texts
