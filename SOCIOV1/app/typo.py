"""Typographie française, rule-based, 0 appel API."""
from __future__ import annotations

import re

NBSP = "\u00a0"


def fix(text: str) -> str:
    text = re.sub(r"[ \t]+([;:!?%»])", NBSP + r"\1", text)
    text = re.sub(r"«[ \t]+", "«" + NBSP, text)
    text = re.sub(r"([;:!?])(?=[A-Za-zÀ-ÿ])", r"\1 ", text)
    text = re.sub(r"[ ]{2,}", " ", text)
    return text
