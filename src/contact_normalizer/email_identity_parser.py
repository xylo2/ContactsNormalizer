# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module email_identity_parser.py."""

import re
from typing import Callable, List, Optional, Set, Tuple
from contact_normalizer.text_utils import ContactTextUtils


class EmailIdentityParser:
    """
    Déduit un prénom et un nom de famille à partir d'adresses e-mail
    nominatives ('prenom.nom', 'surnom.nom' ou 'prenomnom').
    """

    def __init__(
        self,
        frequent_first_names: Set[str],
        common_nicknames: Set[str],
        normalize_fn: Callable[[str], str],
        capitalize_fn: Callable[[str], str],
        resolve_first_fn: Callable[[str], Optional[str]],
    ) -> None:
        """Initialise l'analyseur d'identités e-mail avec les référentiels."""
        self.frequent_first_names: Set[str] = frequent_first_names
        self.common_nicknames: Set[str] = common_nicknames
        self._normalize = normalize_fn
        self._capitalize = capitalize_fn
        self._resolve_first = resolve_first_fn

    def _split_glued_local_email(
        self, local_part: str, all_known: Set[str], sorted_names: List[str]
    ) -> Optional[Tuple[str, str]]:
        """Sépare une partie locale collée ('valmontcamille') en (Prénom, Nom)."""
        if any(ch.isdigit() for ch in local_part):
            return None
        norm_local: str = self._normalize(local_part)
        if norm_local in all_known:
            return None
        for fname in sorted_names:
            if not (len(fname) >= 4) or not (len(norm_local) >= len(fname) + 3):
                continue
            if norm_local.endswith(fname):
                raw_last: str = local_part[: len(local_part) - len(fname)]
                disp: str = self._resolve_first(fname) or self._capitalize(fname)
                return disp, self._capitalize(raw_last)
            if norm_local.startswith(fname):
                raw_last = local_part[len(fname) :]
                disp = self._resolve_first(fname) or self._capitalize(fname)
                return disp, self._capitalize(raw_last)
        return None
    def extract_identity_from_email(
        self, emails: List[str]
    ) -> Optional[Tuple[str, str]]:
        """Cherche une adresse nominative contenant un prénom fréquent ou diminutif."""
        if not self.frequent_first_names and not self.common_nicknames:
            return None
        all_known: Set[str] = set(self.frequent_first_names) | set(self.common_nicknames)
        sorted_names: List[str] = sorted(all_known, key=len, reverse=True)
        for email in emails:
            canonical: str = ContactTextUtils.normalize_email_alias(email)
            if "@" not in canonical:
                continue
            local_part: str = canonical.rsplit("@", 1)[0].strip()
            tokens: List[str] = [t for t in re.split(r"[\.\-_]+", local_part) if t]
            if len(tokens) == 2 and not any(ch.isdigit() for ch in tokens[0] + tokens[1]):
                disp1 = self._resolve_first(tokens[0])
                disp2 = self._resolve_first(tokens[1])
                if disp1 and not disp2 and len(tokens[1]) >= 2:
                    return disp1, self._capitalize(tokens[1])
                if disp2 and not disp1 and len(tokens[0]) >= 2:
                    return disp2, self._capitalize(tokens[0])
            elif len(tokens) == 1:
                glued = self._split_glued_local_email(local_part, all_known, sorted_names)
                if glued:
                    return glued
        return None

    def _infer_from_dotted_local(self, norm_first: str, local_part: str) -> str:
        """Déduit le nom de famille depuis une partie locale avec point ('prenom.nom')."""
        prefix, candidate_last = local_part.split(".", 1)
        norm_prefix: str = self._normalize(prefix)
        is_exact: bool = norm_prefix == norm_first
        is_nick: bool = (
            len(norm_first) >= 3
            and len(norm_prefix) >= 3
            and norm_first[:3] == norm_prefix[:3]
            and (norm_prefix in self.frequent_first_names or norm_first in self.frequent_first_names)
        )
        if (is_exact or is_nick) and len(candidate_last) >= 2 and not any(ch.isdigit() for ch in candidate_last):
            return self._capitalize(candidate_last.replace(".", " "))
        return ""

    def infer_last_name_from_emails(self, first_name: str, emails: List[str]) -> str:
        """Déduit un nom de famille si un e-mail est au format 'prenom.nom' ou 'prenomnom'."""
        norm_first: str = self._normalize(first_name)
        if not norm_first:
            return ""
        for email in emails:
            canonical: str = ContactTextUtils.normalize_email_alias(email)
            if "@" not in canonical:
                continue
            local_part: str = canonical.rsplit("@", 1)[0].strip()
            if "." in local_part:
                inferred = self._infer_from_dotted_local(norm_first, local_part)
                if inferred:
                    return inferred
            else:
                norm_local: str = self._normalize(local_part)
                if (
                    norm_local.startswith(norm_first)
                    and len(norm_local) >= len(norm_first) + 2
                    and norm_local not in self.frequent_first_names
                ):
                    cand_last: str = local_part[len(norm_first) :].lstrip("_-")
                    if len(cand_last) >= 2 and not any(ch.isdigit() for ch in cand_last):
                        return self._capitalize(cand_last)
        return ""
