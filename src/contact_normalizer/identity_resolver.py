# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module identity_resolver.py."""

import re
import unicodedata
from typing import Dict, List, Optional, Set, Tuple
from contact_normalizer.email_identity_parser import EmailIdentityParser


class ContactIdentityResolver:
    """
    Résout l'identité complète d'un contact à partir de ses champs CSV/vCard
    et de ses adresses e-mail (diminutifs, couples, enseignes, inversions).
    """

    COMMON_NICKNAMES: Dict[str, str] = {
        "nico": "Nicolas", "steph": "Stéphanie", "seb": "Sébastien",
        "alex": "Alexandre", "fred": "Frédéric", "greg": "Grégory",
        "chris": "Christophe", "flo": "Florence", "caro": "Caroline",
        "ben": "Benjamin", "guigui": "Guillaume", "math": "Mathieu",
        "tom": "Thomas", "sam": "Samuel", "max": "Maxime",
        "val": "Valérie", "nat": "Nathalie", "nath": "Nathalie",
        "pat": "Patrick", "phil": "Philippe", "dom": "Dominique",
        "jp": "Jean-Pierre", "jc": "Jean-Claude", "jl": "Jean-Luc",
        "jm": "Jean-Marc",
    }

    def __init__(
        self,
        frequent_first_names: Set[str],
        norm_to_display_first_name: Dict[str, str],
    ) -> None:
        """Initialise le résolveur avec les référentiels de prénoms."""
        self.frequent_first_names: Set[str] = frequent_first_names
        self.norm_to_display_first_name: Dict[str, str] = norm_to_display_first_name
        self._email_parser: EmailIdentityParser = EmailIdentityParser(
            frequent_first_names=frequent_first_names,
            common_nicknames=set(self.COMMON_NICKNAMES.keys()),
            normalize_fn=self.normalize_name_token,
            capitalize_fn=self.capitalize_word_segment,
            resolve_first_fn=self.resolve_first_name_display,
        )
    @staticmethod
    def normalize_name_token(text: str) -> str:
        """Normalise un prénom ou nom (minuscules, sans accents ni espaces)."""
        nfkd: str = unicodedata.normalize("NFKD", text.strip().lower())
        return "".join(c for c in nfkd if not unicodedata.combining(c))

    @staticmethod
    def capitalize_word_segment(raw_text: str) -> str:
        """Capitalise chaque segment tout en préservant les casses mixtes volontaires."""
        parts: List[str] = re.split(r"([\s\-\.']+)", raw_text.strip())
        formatted: List[str] = []
        for part in parts:
            if not part or re.match(r"^[\s\-\.']+$", part):
                formatted.append(part)
            elif part.isupper() or part.islower():
                formatted.append(part.capitalize())
            else:
                formatted.append(f"{part[:1].upper()}{part[1:]}")
        return "".join(formatted)

    def resolve_first_name_display(self, token: str) -> Optional[str]:
        """Vérifie si un jeton est un prénom connu ou un diminutif courant."""
        norm: str = self.normalize_name_token(token)
        if norm in self.COMMON_NICKNAMES:
            return self.COMMON_NICKNAMES[norm]
        if norm in self.frequent_first_names:
            return self.norm_to_display_first_name.get(
                norm, self.capitalize_word_segment(token)
            )
        return None

    def format_org_label(self, raw_org: str) -> str:
        """Capitalise la première lettre de l'enseigne et les prénoms qu'elle contient."""
        words: List[str] = raw_org.strip().split()
        if not words:
            return ""
        formatted: List[str] = []
        for idx, word in enumerate(words):
            norm_w: str = self.normalize_name_token(word)
            if norm_w in self.norm_to_display_first_name:
                formatted.append(self.norm_to_display_first_name[norm_w])
            elif idx == 0:
                formatted.append(self.capitalize_word_segment(word))
            else:
                formatted.append(word)
        return " ".join(formatted)

    def extract_identity_from_email(
        self, emails: List[str]
    ) -> Optional[Tuple[str, str]]:
        """Cherche une adresse nominative contenant un prénom fréquent ou diminutif."""
        return self._email_parser.extract_identity_from_email(emails)

    def infer_last_name_from_emails(self, first_name: str, emails: List[str]) -> str:
        """Déduit un nom de famille depuis les adresses e-mail associées."""
        return self._email_parser.infer_last_name_from_emails(first_name, emails)
    def format_couple_from_paired_fields(
        self, clean_first: str, clean_last: str
    ) -> Optional[str]:
        """Associe chaque prénom à son nom dans un couple 'Prénom1 - Prénom2' / 'Nom1 - Nom2'."""
        if not (clean_first and clean_last):
            return None
        sep_pat: str = r"^(.+?)\s*(?:-|/|–|—|\bet\b|&)\s*(.+)$"
        f_match = re.match(sep_pat, clean_first, flags=re.IGNORECASE)
        l_match = re.match(sep_pat, clean_last, flags=re.IGNORECASE)
        if not (f_match and l_match):
            return None
        f1_r, f2_r = f_match.group(1).strip(), f_match.group(2).strip()
        l1_r, l2_r = l_match.group(1).strip(), l_match.group(2).strip()
        if (
            self.normalize_name_token(f1_r) in self.frequent_first_names
            and self.normalize_name_token(f2_r) in self.frequent_first_names
        ):
            f1 = self.capitalize_word_segment(f1_r) if f1_r.isupper() else f1_r
            f2 = self.capitalize_word_segment(f2_r) if f2_r.isupper() else f2_r
            l1 = self.capitalize_word_segment(l1_r) if l1_r.isupper() else l1_r
            l2 = self.capitalize_word_segment(l2_r) if l2_r.isupper() else l2_r
            return f"{f1} {l1} et {f2} {l2}"
        return None

    def try_resolve_org_with_email(
        self, org_candidate: str, row_emails: List[str]
    ) -> Optional[str]:
        """Associe un contact identifié par son e-mail à une enseigne sans prénom."""
        words = org_candidate.split()
        if not (words and row_emails and self.frequent_first_names):
            return None
        first_tok = self.normalize_name_token(next(iter(re.split(r"[\s\-]+", words[0])), ""))
        last_tok = self.normalize_name_token(next(iter(re.split(r"[\s\-]+", words[-1])), ""))
        if first_tok not in self.frequent_first_names and last_tok not in self.frequent_first_names:
            email_id = self.extract_identity_from_email(row_emails)
            if email_id:
                clean_org = self.format_org_label(org_candidate)
                print(f"[ENSEIGNE + MAIL] '{org_candidate}' + {row_emails} -> '{email_id[0]} {email_id[1]} ({clean_org})'")
                return f"{email_id[0]} {email_id[1]} ({clean_org})"
        return None

    def assemble_person_name(
        self, clean_first: str, clean_middle: str, clean_last: str, row_emails: List[str]
    ) -> str:
        """Assemble Prénom et Nom, déduit le nom depuis l'e-mail et corrige les inversions."""
        if clean_first and clean_middle and not clean_last:
            norm_f = self.normalize_name_token(clean_first)
            if self.normalize_name_token(clean_middle) in self.frequent_first_names and norm_f not in self.frequent_first_names:
                first_name, last_name = clean_middle, clean_first
            else:
                sep = "-" if norm_f in self.frequent_first_names else " "
                first_name, last_name = f"{clean_first}{sep}{clean_middle}", ""
        elif clean_first and clean_middle:
            sep = "-" if self.normalize_name_token(clean_first) in self.frequent_first_names else " "
            first_name, last_name = f"{clean_first}{sep}{clean_middle}", clean_last
        else:
            first_name, last_name = (clean_first or clean_middle), clean_last

        if first_name and not last_name and row_emails:
            inferred = self.infer_last_name_from_emails(first_name, row_emails)
            if inferred:
                last_name = inferred
                print(f"[NOM DÉDUIT] '{first_name}' + {row_emails} -> '{first_name} {last_name}'")

        if first_name and last_name and self.frequent_first_names:
            first_w = next(iter(re.split(r"[\s\-]+", first_name)), "")
            last_w = next(iter(re.split(r"[\s\-]+", last_name)), "")
            if self.normalize_name_token(last_w) in self.frequent_first_names and self.normalize_name_token(first_w) not in self.frequent_first_names:
                print(f"[INVERSION] '{first_name} {last_name}' -> '{last_name} {first_name}'")
                first_name, last_name = last_name, first_name

        if first_name.isupper():
            first_name = self.capitalize_word_segment(first_name)
        if last_name.isupper():
            last_name = self.capitalize_word_segment(last_name)
        return f"{first_name} {last_name}".strip()
