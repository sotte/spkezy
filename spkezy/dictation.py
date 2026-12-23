"""Dictation settings and final-text corrections shared by all models."""

from dataclasses import dataclass, field, replace
from typing import Any

import regex

MODELS = ("parakeet", "nemotron", "parakeet-ultra", "cohere-nano")
STYLES = ("clean", "verbatim")


@dataclass
class DictationConfig:
    model: str = "parakeet"
    style: str = "clean"
    vocabulary: list[str] = field(default_factory=list)
    boost: dict[str, float] = field(default_factory=dict)
    replacements: dict[str, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"{self.model} {self.style}" if self.model == "cohere-nano" else self.model

    def select(self, model: str, style: str | None = None) -> "DictationConfig":
        if model not in MODELS:
            raise ValueError(f"Unknown dictation model: {model}. Choose from {', '.join(MODELS)}")
        if style is not None and (model != "cohere-nano" or style not in STYLES):
            raise ValueError("Only cohere-nano accepts a style: clean or verbatim")
        return replace(self, model=model, style=style or self.style)

    def correct(self, text: str) -> str:
        if not self.replacements:
            return text
        # Longest first, in one pass so replacements cannot trigger more replacements.
        phrases = list(self.replacements)
        phrases.sort(key=len, reverse=True)
        pattern = r"(?<!\w)(?:" + "|".join(regex.escape(p) for p in phrases) + r")(?!\w)"
        return regex.sub(
            pattern,
            lambda m: self.replacements.get(m[0].casefold(), m[0]),
            text,
            flags=regex.IGNORECASE | regex.FULLCASE,
        )


def load_dictation_config(data: dict[str, Any]) -> DictationConfig:
    section = _table(data, "dictation")
    model = section.get("model", section.get("backend", "parakeet"))
    style = _table(section, "cohere-nano").get("style", "clean")
    if style not in STYLES:
        raise ValueError("dictation.cohere-nano.style must be clean or verbatim")
    vocabulary = _phrases(_table(section, "parakeet-ultra"), "vocabulary")
    boost = {p: 1.0 for p in _phrases(section, "phrases")}
    weights = section.get("boost", {})
    aliases = section.get("replacements", {})
    for name, table in (("boost", weights), ("replacements", aliases)):
        if not isinstance(table, dict) or not all(key.strip() for key in table):
            raise ValueError(f"dictation.{name} must be a table with non-empty keys")
    for phrase, weight in weights.items():
        if type(weight) not in (int, float) or not 0 < weight <= 5:
            raise ValueError(f"dictation.boost.{phrase} must be greater than 0 and at most 5")
        boost[phrase.strip()] = weight
    if not all(isinstance(value, str) and value.strip() for value in aliases.values()):
        raise ValueError("dictation.replacements values must be non-empty strings")
    return DictationConfig(
        style=style,
        vocabulary=vocabulary,
        boost=boost,
        replacements={k.strip().casefold(): v for k, v in aliases.items()},
    ).select(model)


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    table = data.get(key, {})
    if not isinstance(table, dict):
        raise ValueError(f"Expected a table for {key}")
    return table


def _phrases(data: dict[str, Any], key: str) -> list[str]:
    phrases = data.get(key, [])
    if not isinstance(phrases, list) or not all(isinstance(p, str) and p.strip() for p in phrases):
        raise ValueError(f"{key} must be a list of non-empty strings")
    return [p.strip() for p in phrases]
