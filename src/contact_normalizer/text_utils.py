# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module text_utils.py."""

import re
from typing import List, Optional, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.geo_text_utils import GeoTextUtils


class ContactTextUtils:
    """
    Fournit des utilitaires de normalisation, formatage et détection d'enseignes/sociétés
    pour le traitement des noms et coordonnées de contacts.
    """

    @staticmethod
    def normalize_email_alias(email: str) -> str:
        """Supprime l'extension d'alias '+...' dans la partie locale d'une adresse e-mail."""
        return SharedCoreUtils.normalize_email_alias(email, lowercase=False)

    @staticmethod
    def normalize_text(text: str) -> str:
        """Supprime les accents, espaces superflus et met en minuscules pour comparer."""
        return SharedCoreUtils.normalize_compact_text(text)

    @classmethod
    def strip_provider_suffix(cls, name: str, ignored_domains: Set[str]) -> str:
        """Supprime un suffixe final de fournisseur de messagerie configuré."""
        return GeoTextUtils.strip_provider_suffix(name, ignored_domains)

    @classmethod
    def abbreviate_locations_in_text(
        cls, text: str, excluded_locations_norm: Set[str]
    ) -> str:
        """Remplace toute mention d'un lieu géographique configuré par son initiale."""
        return GeoTextUtils.abbreviate_locations_in_text(text, excluded_locations_norm)

    @staticmethod
    def format_first_name(first_name: str) -> str:
        """Convertit un prénom tout en majuscules en capitale initiale suivie de minuscules."""
        cleaned: str = first_name.strip().strip('"').strip()
        if not cleaned or not cleaned.isupper():
            return cleaned
        parts: List[str] = re.split(r"([\s\-]+)", cleaned)
        return "".join(
            p.capitalize() if p and not re.match(r"^[\s\-]+$", p) else p for p in parts
        )

    @staticmethod
    def extract_domain_root(email: str) -> str:
        """Extrait le nom de domaine sans extension."""
        if "@" not in email:
            return ""
        _, domain_part = email.rsplit("@", 1)
        domain_part = domain_part.strip().lower()
        if not domain_part:
            return ""
        labels: List[str] = [lbl for lbl in domain_part.split(".") if lbl]
        if not labels:
            return ""
        if len(labels) == 1:
            return next(iter(labels), "").strip()
        if (
            len(labels) >= 3
            and len(labels[-1]) == 2
            and labels[-2] in {"co", "com", "org", "net", "gouv", "asso"}
        ):
            return labels[-3].strip()
        return labels[-2].strip()
    @staticmethod
    def _extract_letters(text: str) -> str:
        """Conserve uniquement les caractères alphabétiques d'une chaîne."""
        letters: List[str] = []
        for character in text:
            if character.isalpha():
                letters.append(character)
        return "".join(letters)

    @staticmethod
    def _contains_digit(text: str) -> bool:
        """Indique si la chaîne contient au moins un chiffre."""
        for character in text:
            if character.isdigit():
                return True
        return False

    @classmethod
    def format_initials(cls, last_name: str, extra_chars: int = 0) -> str:
        """Convertit un nom de famille en initiales suivies d'un point."""
        tokens: List[str] = [
            raw_token
            for raw_token in re.split(r"[\s\-]+", last_name.strip())
            if cls._extract_letters(raw_token)
        ]
        if not tokens:
            return ""
        letters: List[str] = []
        total_tokens: int = len(tokens)
        clamped_extra: int = min(extra_chars, 1)
        for idx, token in enumerate(tokens):
            alpha_only: str = cls._extract_letters(token)
            if not alpha_only:
                continue
            if idx == total_tokens - 1 and clamped_extra > 0:
                letters.append(alpha_only[: 1 + clamped_extra].capitalize())
            else:
                letters.append(alpha_only[:1].upper())
        return ".".join(letters) + "." if letters else ""

    @classmethod
    def is_non_person_entity(
        cls,
        base_name: str,
        contact_val: str,
        entity_prefixes: Set[str],
        company_keywords: Set[str],
        frequent_first_names: Set[str],
    ) -> bool:
        """Détermine si le libellé est une enseigne, société ou pseudo."""
        words: List[str] = [w for w in re.split(r"[\s'\-]+", base_name.strip()) if w]
        if not words:
            return False
        if cls._contains_digit(base_name):
            return True
        if re.search(r"\b(?:et|&)\b", base_name, flags=re.IGNORECASE):
            return False
        norm_words: List[str] = [
            nw for w in words if (nw := cls.normalize_text(w))
        ]
        if not norm_words:
            return False
        if next(iter(norm_words)) in entity_prefixes:
            return True
        if any(nw in company_keywords for nw in norm_words):
            return True
        if len(norm_words) == 1 and next(iter(norm_words)) not in frequent_first_names:
            return True
        return len(norm_words) >= 2 and not any(
            nw in frequent_first_names for nw in norm_words
        )

    @staticmethod
    def format_entity_label(base_name: str) -> str:
        """Capitalise proprement une enseigne ou société."""
        cleaned: str = base_name.strip().strip('"').strip()
        if not cleaned:
            return ""
        if cleaned.isupper():
            parts: List[str] = re.split(r"([\s\-]+)", cleaned)
            return "".join(
                p.capitalize() if p and not re.match(r"^[\s\-]+$", p) else p
                for p in parts
            )
        return f"{cleaned[:1].upper()}{cleaned[1:]}"

    @staticmethod
    def clean_display_name(raw_name: str) -> Tuple[str, str, bool]:
        """Nettoie les formats RFC et sépare les parenthèses finales."""
        cleaned: str = raw_name.strip().strip('"').strip()
        rfc_match: Optional[re.Match[str]] = re.match(
            r'^"?([^"<]+?)"?\s*\x3c[^\x3e]+@[^\x3e]+\x3e$', cleaned
        )
        if rfc_match:
            display_label: str = rfc_match.group(1).strip().strip('"').strip()
            return display_label, "", True

        paren_match: Optional[re.Match[str]] = re.match(
            r"^(.*?)\s*(\([^)]+\))$", cleaned
        )
        if paren_match:
            base_name: str = paren_match.group(1).strip().strip('"').strip()
            existing_paren: str = paren_match.group(2).strip()
            return base_name, f" {existing_paren}", False

        return cleaned, "", False

    @staticmethod
    def sanitize_final_line(text: str) -> str:
        """Supprime les guillemets et ponctuations multiples en fin de chaîne."""
        cleaned: str = text.strip().lstrip('"').strip()
        cleaned = re.sub(r"([^\w\s\)\.]+)$", "", cleaned).strip()
        cleaned = re.sub(r"\.{2,}$", ".", cleaned)
        cleaned = re.sub(r"\){2,}$", ")", cleaned)
        return cleaned
