# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module geo_text_utils.py."""

import re
from typing import List, Optional, Set
from contact_normalizer.core_utils import SharedCoreUtils


class GeoTextUtils:
    """
    Utilitaires de suppression des suffixes de fournisseurs de messagerie
    et d'abréviation des mentions géographiques dans les libellés.
    """

    @staticmethod
    def strip_provider_suffix(name: str, ignored_domains: Set[str]) -> str:
        """
        Supprime un suffixe final de fournisseur de messagerie (ex: ' - Gmail', ' (Yahoo)')
        lorsqu'il correspond à l'un des domaines ignorés configurés.
        """
        cleaned: str = name.strip()
        if not cleaned or not ignored_domains:
            return cleaned

        sep_match: Optional[re.Match[str]] = re.match(
            r"^(.*?)\s*(?:-|/|–|—)\s*([^\s\-/]+)$", cleaned
        )
        if sep_match:
            prefix_part: str = sep_match.group(1).strip()
            suffix_token: str = sep_match.group(2).strip().lower()
            suffix_root: str = next(iter(suffix_token.split(".", 1)), "")
            if prefix_part and (
                suffix_token in ignored_domains or suffix_root in ignored_domains
            ):
                return prefix_part

        paren_match: Optional[re.Match[str]] = re.match(
            r"^(.*?)\s*\(([^)]+)\)$", cleaned
        )
        if paren_match:
            prefix_part = paren_match.group(1).strip()
            paren_token: str = paren_match.group(2).strip().lower()
            paren_root: str = next(iter(paren_token.split(".", 1)), "")
            if prefix_part and (
                paren_token in ignored_domains or paren_root in ignored_domains
            ):
                return prefix_part

        return cleaned

    @staticmethod
    def abbreviate_geo_label(location_text: str) -> str:
        """Remplace un nom géographique par sa première lettre majuscule suivie d'un point."""
        for character in location_text.strip():
            if character.isalpha():
                return f"{character.upper()}."
        return ""
    @classmethod
    def abbreviate_hyphenated_word(
        cls, word: str, excluded_locations_norm: Set[str]
    ) -> str:
        """Abrège tout sous-segment géographique à l'intérieur d'un mot composé avec tiret."""
        if "-" not in word:
            return word
        parts: List[str] = word.split("-")
        replaced: bool = False
        new_parts: List[str] = []
        for part in parts:
            if part and SharedCoreUtils.normalize_compact_text(part) in excluded_locations_norm:
                abbr: str = cls.abbreviate_geo_label(part)
                new_parts.append(abbr if abbr else part)
                replaced = True
            else:
                new_parts.append(part)
        return "-".join(new_parts) if replaced else word

    @classmethod
    def _strip_trailing_geo_markers(
        cls, text: str, excluded_locations_norm: Set[str]
    ) -> str:
        """Abrège les mentions géographiques finales entre parenthèses ou après séparateur."""
        cleaned: str = text
        paren_match: Optional[re.Match[str]] = re.match(
            r"^(.*?)\s*\(([^)]+)\)$", cleaned
        )
        if paren_match:
            prefix_part: str = paren_match.group(1).strip()
            inside_paren: str = paren_match.group(2).strip()
            if (
                prefix_part
                and SharedCoreUtils.normalize_compact_text(inside_paren)
                in excluded_locations_norm
            ):
                cleaned = f"{prefix_part} {cls.abbreviate_geo_label(inside_paren)}".strip()

        sep_match: Optional[re.Match[str]] = re.match(
            r"^(.*?)\s*(?:-|/|–|—|,)\s*(.+)$", cleaned
        )
        if sep_match:
            prefix_part = sep_match.group(1).strip()
            tail_part: str = sep_match.group(2).strip()
            if (
                prefix_part
                and SharedCoreUtils.normalize_compact_text(tail_part)
                in excluded_locations_norm
            ):
                cleaned = f"{prefix_part} {cls.abbreviate_geo_label(tail_part)}".strip()
        return cleaned

    @classmethod
    def abbreviate_locations_in_text(
        cls, text: str, excluded_locations_norm: Set[str]
    ) -> str:
        """Remplace toute mention d'un lieu géographique configuré par son initiale."""
        cleaned: str = text.strip()
        if not cleaned or not excluded_locations_norm:
            return cleaned
        cleaned = cls._strip_trailing_geo_markers(cleaned, excluded_locations_norm)
        words: List[str] = cleaned.split()
        idx: int = 0
        output_tokens: List[str] = []
        while idx < len(words):
            matched: bool = False
            for span in range(min(len(words) - idx, 4), 0, -1):
                candidate: str = " ".join(words[idx : idx + span])
                if SharedCoreUtils.normalize_compact_text(candidate) in excluded_locations_norm:
                    abbr: str = cls.abbreviate_geo_label(candidate)
                    if abbr:
                        output_tokens.append(abbr)
                    idx += span
                    matched = True
                    break
            if not matched:
                output_tokens.append(
                    cls.abbreviate_hyphenated_word(words[idx], excluded_locations_norm)
                )
                idx += 1
        return " ".join(output_tokens)
