"""Regra de palavras completas reaproveitada do Projeto 3."""
import re


def normalize_keywords(raw: str) -> list[str]:
    result = []
    seen = set()
    for part in raw.split(","):
        word = part.strip()
        if word and word.casefold() not in seen:
            result.append(word)
            seen.add(word.casefold())
    return result


def count_keywords(line: str, keywords: list[str]) -> dict[str, int]:
    return {
        keyword: sum(
            1 for _ in re.finditer(
                rf"(?<!\w){re.escape(keyword)}(?!\w)", line, flags=re.IGNORECASE
            )
        )
        for keyword in keywords
    }
