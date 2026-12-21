# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module email_identity_parser.py."""

import re
from typing import Dict, List, Optional, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils


class EmailIdentityParser:
    """
    Déduit une identité 'Prénom Nom' à partir du préfixe d'une adresse e-mail
    lorsque les champs de nom du carnet de contacts sont absents ou représentent
    une société.
    """

    GENERIC_EMAIL_PREFIXES: Set[str] = {
        "contact",
        "info",
        "admin",
        "support",
        "accueil",
        "secretariat",
        "direction",
        "commercial",
        "service",
        "bonjour",
        "hello",
        "communication",
        "comptabilite",
        "facturation",
        "rh",
        "recrutement",
        "presse",
        "webmaster",
        "noreply",
        "no-reply",
    }

    NICKNAME_EXPANSIONS: Dict[str, str] = {
        "nico": "Nicolas",
        "seb": "Sébastien",
        "steph": "Stéphane",
        "alex": "Alexandre",
        "fred": "Frédéric",
        "chris": "Christophe",
        "greg": "Grégory",
        "manu": "Emmanuel",
        "mat": "Mathieu",
        "flo": "Florent",
        "ben": "Benjamin",
        "tom": "Thomas",
        "sam": "Samuel",
        "max": "Maxime",
        "guigui": "Guillaume",
    }

    @staticmethod
    def _clean_text(value: Optional[str]) -> str:
        """Nettoie les espaces insécables, BOM et espaces multiples."""
        if not value:
            return ""
        cleaned: str = value.replace("\u00a0", " ").replace("\ufeff", "")
        return re.sub(r"\s+", " ", cleaned).strip()

    @classmethod
    def _expand_first_name(cls, raw_first: str, norm_first: str) -> str:
        """Développe un diminutif courant ou capitalise le prénom."""
        if norm_first in cls.NICKNAME_EXPANSIONS:
            return cls.NICKNAME_EXPANSIONS[norm_first]
        return raw_first.capitalize()

    @classmethod
    def _is_known_or_nickname(cls, norm_tok: str, known_first_names: Set[str]) -> bool:
        """Vérifie si un jeton est un prénom connu ou un diminutif reconnu."""
        return norm_tok in known_first_names or norm_tok in cls.NICKNAME_EXPANSIONS

    @classmethod
    def _match_first_and_last_tokens(
        cls,
        tok1: str,
        tok2: str,
        norm1: str,
        norm2: str,
        known_first_names: Set[str],
    ) -> Optional[Tuple[str, str]]:
        """Identifie l'ordre (Prénom, Nom) parmi deux jetons alphabétiques."""
        is_fn1: bool = cls._is_known_or_nickname(norm1, known_first_names)
        is_fn2: bool = cls._is_known_or_nickname(norm2, known_first_names)
        if is_fn1 and not is_fn2 and len(norm2) >= 2:
            return (cls._expand_first_name(tok1, norm1), tok2.capitalize())
        if is_fn2 and not is_fn1 and len(norm1) >= 2:
            return (cls._expand_first_name(tok2, norm2), tok1.capitalize())
        return None

    @classmethod
    def _split_glued_local_part(
        cls, local_part: str, known_first_names: Set[str]
    ) -> Optional[Tuple[str, str]]:
        """Sépare un préfixe collé (ex. 'valmontcamille' ou 'camillevalmont')."""
        norm_local: str = SharedCoreUtils.normalize_token(local_part)
        candidates: Set[str] = set(known_first_names) | set(
            cls.NICKNAME_EXPANSIONS.keys()
        )
        for fn in sorted(candidates, key=len, reverse=True):
            if len(fn) < 4 or not norm_local.startswith(fn):
                continue
            rest: str = local_part[len(fn) :]
            if (
                len(rest) >= 3
                and SharedCoreUtils.normalize_token(rest) not in candidates
            ):
                return (cls._expand_first_name(fn, fn), rest.capitalize())
        for fn in sorted(candidates, key=len, reverse=True):
            if len(fn) < 4 or not norm_local.endswith(fn):
                continue
            prefix: str = local_part[: len(local_part) - len(fn)]
            if (
                len(prefix) >= 3
                and SharedCoreUtils.normalize_token(prefix) not in candidates
            ):
                return (cls._expand_first_name(fn, fn), prefix.capitalize())
        return None

    @classmethod
    def parse_single_email_pair(
        cls, email: str, known_first_names: Set[str]
    ) -> Optional[Tuple[str, str]]:
        """Analyse une adresse e-mail et retourne (Prénom, Nom) si détecté."""
        if "@" not in email:
            return None
        local_part: str = email.split("@", 1)[0].strip().lower()
        if not local_part or local_part in cls.GENERIC_EMAIL_PREFIXES:
            return None

        tokens: List[str] = [t for t in re.split(r"[\.\-_]+", local_part) if t]
        if len(tokens) == 2:
            t1, t2 = tokens
            if re.match(r"^[a-zéèêëàâäîïôöùûüç]{2,}$", t1) and re.match(
                r"^[a-zéèêëàâäîïôöùûüç]{2,}$", t2
            ):
                n1: str = SharedCoreUtils.normalize_token(t1)
                n2: str = SharedCoreUtils.normalize_token(t2)
                if (
                    n1 not in cls.GENERIC_EMAIL_PREFIXES
                    and n2 not in cls.GENERIC_EMAIL_PREFIXES
                ):
                    matched = cls._match_first_and_last_tokens(
                        t1, t2, n1, n2, known_first_names
                    )
                    if matched:
                        return matched

        if len(tokens) == 1 and re.match(r"^[a-zéèêëàâäîïôöùûüç]{4,}$", local_part):
            glued = cls._split_glued_local_part(local_part, known_first_names)
            if glued:
                return glued
            norm_local: str = SharedCoreUtils.normalize_token(local_part)
            if (
                norm_local in known_first_names
                and norm_local not in cls.GENERIC_EMAIL_PREFIXES
            ):
                return (cls._clean_text(local_part).capitalize(), "")

        return None

    @classmethod
    def extract_identity_pair_from_emails(
        cls, emails: List[str], known_first_names: Set[str]
    ) -> Optional[Tuple[str, str]]:
        """Retourne le premier couple (Prénom, Nom) déduit d'une liste d'e-mails."""
        for email in emails:
            pair = cls.parse_single_email_pair(email, known_first_names)
            if pair:
                return pair
        return None

    @classmethod
    def extract_identity_from_emails(
        cls, emails: List[str], known_first_names: Set[str]
    ) -> Optional[str]:
        """Tente de déduire 'Prénom Nom' depuis une liste d'e-mails."""
        pair = cls.extract_identity_pair_from_emails(emails, known_first_names)
        if not pair:
            return None
        first_n, last_n = pair
        return f"{first_n} {last_n}".strip()
