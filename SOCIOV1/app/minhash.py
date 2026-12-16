"""MinHash local, sans dépendance : similarité entre textes, dedup post-hoc."""
from __future__ import annotations

import hashlib
import re

SHINGLE_K = 5
SIGNATURE_SIZE = 64


def _hash(seed: int, shingle: str) -> int:
    data = f"{seed}:{shingle}".encode("utf-8")
    return int.from_bytes(hashlib.md5(data).digest()[:8], "big")


def shingles(text: str, k: int = SHINGLE_K) -> set[str]:
    words = re.findall(r"[a-zà-ÿ0-9']+", text.lower())
    return {" ".join(words[i:i + k]) for i in range(max(1, len(words) - k + 1))}


def signature(text: str) -> list[int]:
    shs = shingles(text)
    if not shs:
        return []
    return [min(_hash(seed, s) for s in shs) for seed in range(SIGNATURE_SIZE)]


def similarity(sig_a: list[int], sig_b: list[int]) -> float:
    if not sig_a or not sig_b:
        return 0.0
    same = sum(1 for a, b in zip(sig_a, sig_b) if a == b)
    return same / len(sig_a)
