# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module identity_resolver.py."""

import re
from typing import List, Optional, Set
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.email_identity_parser import EmailIdentityParser
from contact_normalizer.text_utils import ContactTextUtils


class ContactIdentityResolver:
    """
    Reconstruit l'identité canonique (Prénom Nom ou Organisation) à partir des
    champs bruts d'un contact et de ses adresses e-mail associées.
    """

    _RFC_MAIL_RE = re.compile(r'^"?[^"<]+?"?\s*\x3c[^\x3e]+@[^\x3e]+\x3e$')

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise le résolveur avec les référentiels lexicaux."""
        self.config: ContactsConfig = config
        self.known_first_names: Set[str] = {
            SharedCoreUtils.normalize_token(
                fn.replace("\u00a0", " ").replace("\ufeff", "")
            )
            for fn in config.known_first_names
            if fn.strip()
        }

    @staticmethod
    def _clean_text(value: Optional[str]) -> str:
        """Nettoie les espaces insécables, BOM et espaces multiples."""
        if not value:
            return ""
        cleaned: str = value.replace("\u00a0", " ").replace("\ufeff", "")
        return re.sub(r"\s+", " ", cleaned).strip()

    @classmethod
    def strip_glued_trailing_initial(cls, raw_name: str) -> str:
        """Supprime une initiale majuscule collée en fin de mot."""
        cleaned: str = cls._clean_text(raw_name)
        m_glued = re.match(
            r"^([A-ZÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ][a-zéèêëàâäîïôöùûüç]{2,})"
            r"([A-ZÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ])$",
            cleaned,
        )
        if m_glued:
            return m_glued.group(1)
        return cleaned

    @classmethod
    def sanitize_name_part(cls, raw_part: str) -> str:
        """Nettoie un segment de nom et rejette les e-mails bruts."""
        cleaned: str = cls._clean_text(raw_part).strip('"').strip()
        if not cleaned or "@" in cleaned:
            return ""
        cleaned = re.sub(r"\[[^\]]*\]", "", cleaned).strip()
        cleaned = re.sub(r"^[^\wÉÈÊËÀÂÄÎÏÔÖÙÛÜÇéèêëàâäîïôöùûüç]+", "", cleaned)
        cleaned = re.sub(r"[^\wÉÈÊËÀÂÄÎÏÔÖÙÛÜÇéèêëàâäîïôöùûüç\)\.]+$", "", cleaned)
        cleaned = cls._clean_text(cleaned)
        if not cleaned or not any(ch.isalpha() for ch in cleaned):
            return ""
        return cls.strip_glued_trailing_initial(cleaned)

    @classmethod
    def format_org_label(cls, raw_org: str) -> str:
        """Formate un nom d'organisation en préservant les acronymes."""
        cleaned: str = cls._clean_text(raw_org).strip('"').strip()
        if not cleaned:
            return ""
        words: List[str] = cleaned.split()
        formatted: List[str] = []
        for idx, word in enumerate(words):
            if word.isupper() and len(word) >= 2:
                formatted.append(word)
            elif idx == 0:
                formatted.append(f"{word[:1].upper()}{word[1:]}")
            else:
                formatted.append(word)
        return " ".join(formatted)

    def _is_org_like(self, text: str) -> bool:
        """Indique si un libellé correspond à une société ou enseigne."""
        cleaned: str = self._clean_text(text)
        if not cleaned:
            return False
        return ContactTextUtils.is_non_person_entity(
            cleaned,
            "",
            self.config.entity_prefixes,
            self.config.company_keywords,
            self.known_first_names,
        )

    def _is_known_first_name_token(self, token: str) -> bool:
        """Vérifie si le premier segment d'un champ est un prénom connu."""
        cleaned: str = self._clean_text(token)
        if not cleaned:
            return False
        first_seg: str = re.split(r"[\s\-]+", cleaned)[0]
        return SharedCoreUtils.normalize_token(first_seg) in self.known_first_names

    def _resolve_person_from_fields(
        self, first_clean: str, middle_clean: str, last_clean: str
    ) -> str:
        """Assemble (First, Middle, Last) en détectant les inversions."""
        if first_clean and last_clean:
            if not self._is_known_first_name_token(
                first_clean
            ) and self._is_known_first_name_token(last_clean):
                given: str = (
                    f"{last_clean}-{middle_clean}" if middle_clean else last_clean
                )
                return f"{given} {first_clean}".strip()
            given = f"{first_clean}-{middle_clean}" if middle_clean else first_clean
            return f"{given} {last_clean}".strip()

        if first_clean and middle_clean and not last_clean:
            if not self._is_known_first_name_token(
                first_clean
            ) and self._is_known_first_name_token(middle_clean):
                return f"{middle_clean} {first_clean}".strip()
            return f"{first_clean} {middle_clean}".strip()

        return first_clean or middle_clean or last_clean

    def _try_email_identity_with_org(
        self, emails: List[str], org_candidate: str
    ) -> Optional[str]:
        """Déduit 'Prénom Nom (Société)' depuis l'e-mail si pertinent."""
        email_person: Optional[str] = EmailIdentityParser.extract_identity_from_emails(
            emails, self.known_first_names
        )
        if not email_person:
            return None
        if org_candidate and ContactTextUtils.normalize_text(
            org_candidate
        ) != ContactTextUtils.normalize_text(email_person):
            return f"{email_person} ({self.format_org_label(org_candidate)})"
        return email_person

    def _resolve_org_or_email(self, org_candidate: str, emails: List[str]) -> str:
        """Tente d'associer un contact e-mail à une société ou la formate."""
        resolved: Optional[str] = self._try_email_identity_with_org(
            emails, org_candidate
        )
        return resolved if resolved else self.format_org_label(org_candidate)

    def extract_full_name(
        self,
        first_raw: str,
        middle_raw: str,
        last_raw: str,
        full_raw: str,
        org_raw: str,
        emails: List[str],
    ) -> str:
        """Reconstruit le nom complet ou l'organisation depuis les champs."""
        raw_full_clean: str = self._clean_text(full_raw)
        if raw_full_clean and self._RFC_MAIL_RE.match(raw_full_clean):
            return raw_full_clean

        first_clean: str = self.sanitize_name_part(first_raw)
        middle_clean: str = self.sanitize_name_part(middle_raw)
        last_clean: str = self.sanitize_name_part(last_raw)
        full_clean: str = self.sanitize_name_part(full_raw)
        org_clean: str = self.sanitize_name_part(org_raw)

        combined_fields: str = " ".join(
            p for p in (first_clean, middle_clean, last_clean) if p
        ).strip()
        if combined_fields:
            if self._is_org_like(combined_fields):
                return self._resolve_org_or_email(org_clean or combined_fields, emails)
            person: str = self._resolve_person_from_fields(
                first_clean, middle_clean, last_clean
            )
            if " " not in person and emails:
                email_id: Optional[str] = (
                    EmailIdentityParser.extract_identity_from_emails(
                        emails, self.known_first_names
                    )
                )
                if email_id and " " in email_id:
                    return f"{person} {email_id.split()[-1]}"
            return person

        if full_clean:
            if self._is_org_like(full_clean):
                return self._resolve_org_or_email(org_clean or full_clean, emails)
            return full_clean

        if org_clean:
            return self._resolve_org_or_email(org_clean, emails)

        fallback: Optional[str] = EmailIdentityParser.extract_identity_from_emails(
            emails, self.known_first_names
        )
        return fallback if fallback else ""
