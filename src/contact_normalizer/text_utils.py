# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Utilitaires de normalisation et formatage de contacts."""

import re
from typing import List, Optional, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.geo_text_utils import GeoTextUtils


class ContactTextUtils:
    """
    Fournit des utilitaires de normalisation, formatage et détection d'entités
    pour le traitement des noms et coordonnées de contacts.
    """

    NAME_PARTICLES: Set[str] = {
        "de",
        "du",
        "des",
        "d",
        "le",
        "la",
        "les",
        "van",
        "von",
        "ben",
        "el",
        "al",
        "dos",
        "da",
        "di",
    }
    LOWERCASE_LEADING_PARTICLES: Set[str] = {
        "de",
        "du",
        "des",
        "d",
        "van",
        "von",
        "ben",
        "el",
        "al",
        "dos",
        "da",
        "di",
    }

    @staticmethod
    def normalize_email_alias(email: str) -> str:
        """Supprime l'extension d'alias '+...' dans une adresse e-mail."""
        return SharedCoreUtils.normalize_email_alias(email, lowercase=False)

    @staticmethod
    def normalize_text(text: str) -> str:
        """Supprime les accents, espaces superflus et met en minuscules."""
        return SharedCoreUtils.normalize_compact_text(text)

    @classmethod
    def strip_provider_suffix(cls, name: str, ignored_domains: Set[str]) -> str:
        """Supprime un suffixe final de fournisseur de messagerie configuré."""
        return GeoTextUtils.strip_provider_suffix(name, ignored_domains)

    @classmethod
    def abbreviate_locations_in_text(
        cls, text: str, excluded_locations_norm: Set[str]
    ) -> str:
        """Remplace toute mention d'un lieu géographique par son initiale."""
        return GeoTextUtils.abbreviate_locations_in_text(text, excluded_locations_norm)

    @staticmethod
    def format_first_name(first_name: str) -> str:
        """Convertit un prénom tout en majuscules en capitale initiale."""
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
        return "".join(ch for ch in text if ch.isalpha())

    @staticmethod
    def _contains_digit(text: str) -> bool:
        """Indique si la chaîne contient au moins un chiffre."""
        return any(ch.isdigit() for ch in text)

    @classmethod
    def _format_single_surname_part(
        cls, token: str, is_leading: bool, has_following: bool, extra_chars: int
    ) -> str:
        """Formate un segment de nom de famille (particule, apostrophe ou initiale)."""
        low_tok: str = token.lower().rstrip("'\u2019")
        if (
            is_leading
            and has_following
            and low_tok in cls.LOWERCASE_LEADING_PARTICLES
            and token.islower()
        ):
            return token.lower()
        m_apos = re.match(
            r"^([A-Za-zÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ])(['\u2019])([A-Za-zÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ].*)$",
            token,
        )
        if m_apos:
            head_l: str = m_apos.group(1).upper()
            apos: str = m_apos.group(2)
            tail_alpha: str = cls._extract_letters(m_apos.group(3))
            tail_fmt: str = (
                tail_alpha[: 1 + extra_chars].capitalize()
                if extra_chars > 0
                else tail_alpha[:1].upper()
            )
            return f"{head_l}{apos}{tail_fmt}."
        alpha_only: str = cls._extract_letters(token)
        if not alpha_only:
            return ""
        if extra_chars > 0:
            return f"{alpha_only[: 1 + extra_chars].capitalize()}."
        return f"{alpha_only[:1].upper()}."

    @classmethod
    def format_initials(
        cls, last_name: str, extra_chars: int = 0, space_separated: bool = False
    ) -> str:
        """Convertit un nom de famille en initiales avec gestion des particules."""
        tokens: List[str] = [
            raw_token
            for raw_token in re.split(r"[\s\-]+", last_name.strip())
            if cls._extract_letters(raw_token)
        ]
        if not tokens:
            return ""
        formatted_parts: List[str] = []
        total_tokens: int = len(tokens)
        clamped_extra: int = min(extra_chars, 1)
        for idx, token in enumerate(tokens):
            extra: int = clamped_extra if idx == total_tokens - 1 else 0
            part_str: str = cls._format_single_surname_part(
                token,
                is_leading=(idx == 0),
                has_following=(total_tokens > 1),
                extra_chars=extra,
            )
            if part_str:
                formatted_parts.append(part_str)
        if not formatted_parts:
            return ""
        if space_separated:
            return " ".join(formatted_parts)
        if (
            formatted_parts[0] in cls.LOWERCASE_LEADING_PARTICLES
            and len(formatted_parts) > 1
        ):
            return f"{formatted_parts[0]} {''.join(formatted_parts[1:])}"
        return "".join(formatted_parts)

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
        norm_words: List[str] = [nw for w in words if (nw := cls.normalize_text(w))]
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
