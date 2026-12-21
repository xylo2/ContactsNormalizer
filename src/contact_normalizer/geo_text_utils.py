# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module geo_text_utils.py."""

import re
from typing import List, Set
from contact_normalizer.geo_data import FrenchGeoCatalog


class GeoTextUtils:
    """
    Fournit le filtrage des suffixes de fournisseurs de messagerie et
    l'abréviation des mentions géographiques (villes, départements, régions).
    """

    @staticmethod
    def _normalize_geo_token(text: str) -> str:
        """Normalise un mot ou groupe de mots pour comparaison géographique."""
        stripped: str = text.strip("()[]{}.,;:!?\"' ")
        return FrenchGeoCatalog.normalize_geo_token(stripped)

    @classmethod
    def strip_provider_suffix(cls, name: str, ignored_domains: Set[str]) -> str:
        """Supprime un suffixe final de fournisseur de messagerie configuré."""
        tokens: List[str] = [t for t in name.strip().split() if t]
        if len(tokens) < 2:
            return name.strip()
        last_norm: str = cls._normalize_geo_token(tokens[-1])
        if last_norm in ignored_domains:
            return " ".join(tokens[:-1]).strip()
        return name.strip()

    @classmethod
    def _abbreviate_single_token(
        cls, token: str, excluded_locations_norm: Set[str]
    ) -> str:
        """Abrège un jeton (éventuellement entre parenthèses ou composé)."""
        m_wrap = re.match(r"^([(\[\{]*)(.*?)([)\]\}\.,;:!?]*)$", token)
        prefix: str = m_wrap.group(1) if m_wrap else ""
        core: str = m_wrap.group(2) if m_wrap else token
        suffix: str = m_wrap.group(3) if m_wrap else ""

        if "-" in core:
            parts: List[str] = core.split("-")
            new_parts: List[str] = []
            changed: bool = False
            for part in parts:
                if (
                    len(part) >= 3
                    and cls._normalize_geo_token(part) in excluded_locations_norm
                ):
                    first_c: str = next((c for c in part if c.isalpha()), "")
                    new_parts.append(f"{first_c.upper()}." if first_c else part)
                    changed = True
                else:
                    new_parts.append(part)
            if changed:
                return f"{prefix}{'-'.join(new_parts)}{suffix}"
            return token

        if cls._normalize_geo_token(core) in excluded_locations_norm:
            first_c = next((c for c in core if c.isalpha()), "")
            if first_c:
                if prefix == "(" and suffix.startswith(")"):
                    return f"{first_c.upper()}.{suffix[1:]}"
                return f"{prefix}{first_c.upper()}.{suffix}"
        return token

    @classmethod
    def abbreviate_locations_in_text(
        cls, text: str, excluded_locations_norm: Set[str]
    ) -> str:
        """Remplace toute mention d'un lieu géographique par son initiale."""
        cleaned: str = text.strip()
        if not cleaned or not excluded_locations_norm:
            return cleaned

        if cls._normalize_geo_token(cleaned) in excluded_locations_norm:
            first_alpha: str = next((c for c in cleaned if c.isalpha()), "")
            return f"{first_alpha.upper()}." if first_alpha else cleaned

        words: List[str] = cleaned.split()
        result_words: List[str] = []
        idx: int = 0
        total: int = len(words)

        while idx < total:
            matched_len: int = 0
            for span in range(min(4, total - idx), 1, -1):
                candidate_phrase: str = " ".join(words[idx : idx + span])
                if (
                    cls._normalize_geo_token(candidate_phrase)
                    in excluded_locations_norm
                ):
                    matched_len = span
                    break

            if matched_len > 0:
                first_char: str = next((c for c in words[idx] if c.isalpha()), "")
                if first_char:
                    result_words.append(f"{first_char.upper()}.")
                idx += matched_len
                continue

            result_words.append(
                cls._abbreviate_single_token(words[idx], excluded_locations_norm)
            )
            idx += 1

        return " ".join(result_words)
