# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Génération et enrichissement de discovered_email_contacts.txt."""

import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.email_identity_parser import EmailIdentityParser


def _resolve_contact_pair(left: str, right: str) -> Tuple[str, str]:
    """Ordonne une règle en (cible, alias) selon qu'elle contient un identifiant."""
    l_c, r_c = left.strip(), right.strip()
    l_id: bool = ("@" in l_c) or bool(SharedCoreUtils.normalize_phone_identifier(l_c))
    r_id: bool = ("@" in r_c) or bool(SharedCoreUtils.normalize_phone_identifier(r_c))
    return (r_c, l_c) if (r_id and not l_id) else (l_c, r_c)


class DiscoveredEmailContactsBuilder:
    """Enrichit discovered_email_contacts.txt depuis tous_emails_trouves.txt."""

    TECHNICAL_EMAIL_SUFFIXES: Tuple[str, ...] = (
        "@chat.google" + ".com",
        "@bot.chat.google" + ".com",
        "chat.google" + ".com",
    )
    TECHNICAL_LOCAL_PREFIXES: Tuple[str, ...] = (
        "bot",
        "noreply",
        "no-reply",
        "mailer-daemon",
        "postmaster",
    )

    def __init__(self, config: Any) -> None:
        """Initialise le générateur avec ContactsConfig ou PipelineConfig."""
        self.config: Any = config

    @classmethod
    def is_valid_discoverable_email(cls, email: str) -> bool:
        """Vérifie qu'une adresse e-mail n'est ni technique ni corrompue."""
        low: str = email.strip().lower()
        if not low or "=" in low or low.count("@") != 1:
            return False
        local_p, domain_p = low.split("@", 1)
        if not local_p or "." not in domain_p:
            return False
        if local_p in cls.TECHNICAL_LOCAL_PREFIXES:
            return False
        return not any(low.endswith(suf) for suf in cls.TECHNICAL_EMAIL_SUFFIXES)

    def _collect_existing_targets(self) -> Set[str]:
        """Recense toutes les cibles déjà définies dans contacts.txt et manuels."""
        covered: Set[str] = set()
        contacts_p: str = getattr(
            self.config,
            "contacts_file",
            getattr(self.config, "inverted_output_file", ""),
        )
        for path in (contacts_p, getattr(self.config, "manual_contacts_file", "")):
            if not path or not os.path.exists(path):
                continue
            with open(path, "r", encoding="utf-8") as f_in:
                for raw_line in f_in:
                    line: str = raw_line.strip()
                    if not line or line.startswith("#") or line.count("=") > 1:
                        continue
                    for sep in ("=", ";", ","):
                        if sep in line:
                            left_p, right_p = line.split(sep, 1)
                            target, alias = _resolve_contact_pair(left_p, right_p)
                            if target and alias:
                                covered.add(
                                    SharedCoreUtils.normalize_identifier(target)
                                )
                                covered.add(
                                    SharedCoreUtils.normalize_compact_text(target)
                                )
                            break
        return covered

    def _load_existing_discovered(self) -> Dict[str, str]:
        """Charge les règles valides existantes de discovered_contacts_file."""
        existing: Dict[str, str] = {}
        disc_path: str = getattr(self.config, "discovered_contacts_file", "")
        if not disc_path or not os.path.exists(disc_path):
            return existing
        with open(disc_path, "r", encoding="utf-8") as f_in:
            for raw_line in f_in:
                line: str = raw_line.strip()
                if not line or line.startswith("#") or line.count("=") > 1:
                    continue
                left_p, right_p = line.split("=", 1)
                target, alias = _resolve_contact_pair(left_p, right_p)
                if not target or not alias:
                    continue
                if "@" in target and not self.is_valid_discoverable_email(target):
                    continue
                existing[target] = alias
        return existing

    def _validate_display_name(self, raw_disp: str) -> Optional[str]:
        """Vérifie si un nom MIME contient un prénom connu et un nom valide."""
        tokens: List[str] = [t for t in raw_disp.strip().split() if t]
        if len(tokens) != 2:
            return None
        t1, t2 = tokens
        if any(ch.isdigit() for ch in t1 + t2):
            return None
        n1: str = SharedCoreUtils.normalize_compact_text(t1)
        n2: str = SharedCoreUtils.normalize_compact_text(t2)
        masked_locs: Set[str] = getattr(self.config, "masked_locations", set())
        known_fn: Set[str] = getattr(self.config, "known_first_names", set())
        if n1 in masked_locs or n2 in masked_locs:
            return None
        is_fn1, is_fn2 = (n1 in known_fn), (n2 in known_fn)
        if is_fn1 and not is_fn2 and len(n2) >= 3:
            return f"{t1.capitalize()} {t2.capitalize()}"
        if is_fn2 and not is_fn1 and len(n1) >= 3:
            return f"{t2.capitalize()} {t1.capitalize()}"
        return None

    def _infer_full_name_from_email(self, email: str) -> Optional[str]:
        """Déduit 'Prénom Nom' via EmailIdentityParser (jamais un prénom seul)."""
        known_fn: Set[str] = getattr(self.config, "known_first_names", set())
        candidate: Optional[str] = EmailIdentityParser.extract_identity_from_emails(
            [email], known_fn
        )
        if not candidate or len(candidate.split()) < 2:
            return None
        return candidate

    @staticmethod
    def _next_alias_index(existing_rules: Dict[str, str]) -> int:
        """Détermine le prochain numéro disponible pour Contact_Mail_XXX."""
        max_idx: int = 0
        for alias in existing_rules.values():
            match = re.match(r"^Contact_Mail_(\d+)$", alias.strip())
            if match:
                max_idx = max(max_idx, int(match.group(1)))
        return max_idx + 1

    @staticmethod
    def _sort_discovered_item(item: Tuple[str, str]) -> Tuple[str, str]:
        """Calcule la clé de tri alphabétique pour une entrée découverte."""
        target_key, _ = item
        return (SharedCoreUtils.normalize_compact_text(target_key), target_key.lower())

    def _read_discovered_emails_pool(self, emails_path: str) -> Dict[str, str]:
        """Lit tous_emails_trouves.txt et associe chaque e-mail à son libellé MIME."""
        email_to_display: Dict[str, str] = {}
        with open(emails_path, "r", encoding="utf-8") as f_mail:
            for raw_ln in f_mail:
                ln: str = raw_ln.strip()
                if "@" not in ln:
                    continue
                if "|" in ln:
                    raw_em, raw_disp = ln.split("|", 1)
                    norm_em: str = SharedCoreUtils.normalize_identifier(raw_em)
                    valid_disp: Optional[str] = self._validate_display_name(raw_disp)
                    if self.is_valid_discoverable_email(norm_em):
                        email_to_display.setdefault(norm_em, valid_disp or "")
                        if valid_disp and not email_to_display[norm_em]:
                            email_to_display[norm_em] = valid_disp
                else:
                    norm_em = SharedCoreUtils.normalize_identifier(ln)
                    if self.is_valid_discoverable_email(norm_em):
                        email_to_display.setdefault(norm_em, "")
        return email_to_display

    def build_or_update(self) -> Tuple[int, int]:
        """Enrichit discovered_contacts_file et purge all_emails_file."""
        emails_path: str = getattr(self.config, "all_emails_file", "")
        if not emails_path or not os.path.exists(emails_path):
            return 0, 0
        covered_targets: Set[str] = self._collect_existing_targets()
        discovered_rules: Dict[str, str] = self._load_existing_discovered()
        existing_norm_keys: Set[str] = {
            SharedCoreUtils.normalize_identifier(k) for k in discovered_rules
        } | {SharedCoreUtils.normalize_compact_text(k) for k in discovered_rules}
        email_to_display = self._read_discovered_emails_pool(emails_path)
        next_idx: int = self._next_alias_index(discovered_rules)
        added_count: int = 0
        for email, header_name in sorted(email_to_display.items()):
            if email not in covered_targets and email not in existing_norm_keys:
                alias: str = f"Contact_Mail_{next_idx:03d}"
                next_idx += 1
                discovered_rules[email] = alias
                existing_norm_keys.add(email)
                added_count += 1
            else:
                alias = discovered_rules.get(email, "")
            inferred_name: Optional[str] = (
                header_name or self._infer_full_name_from_email(email)
            )
            if inferred_name and len(inferred_name.split()) >= 2 and alias:
                norm_name: str = SharedCoreUtils.normalize_compact_text(inferred_name)
                if (
                    norm_name not in covered_targets
                    and norm_name not in existing_norm_keys
                ):
                    discovered_rules[inferred_name] = alias
                    existing_norm_keys.add(norm_name)
                    added_count += 1
        out_path: str = getattr(self.config, "discovered_contacts_file", "")
        if out_path and (added_count > 0 or os.path.exists(out_path)):
            sorted_items = sorted(
                discovered_rules.items(), key=self._sort_discovered_item
            )
            out_lines: List[str] = [
                "# CONTACTS DÉCOUVERTS DEPUIS tous_emails_trouves.txt\n",
                "# Complète contacts.txt et contacts_manuels.txt.\n\n",
            ] + [f"{tk} = {av}\n" for tk, av in sorted_items]
            SharedCoreUtils.atomic_write_text(out_path, "".join(out_lines))
        SharedCoreUtils.atomic_write_text(emails_path, "")
        return added_count, len(discovered_rules)
