# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Formatage des noms anonymisés, suffixes de domaines et résolution d'homonymes."""

import re
from typing import Dict, List, Optional, Set, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.text_utils import ContactTextUtils


class ContactAliasFormatter:
    """Formate les alias de personnes et résout les collisions d'homonymes."""

    def __init__(
        self,
        config: ContactsConfig,
        known_last_names_norm: Set[str],
        name_to_last_name: Dict[str, str],
    ) -> None:
        """Initialise le formateur d'alias avec les référentiels actifs."""
        self.config: ContactsConfig = config
        self.known_last_names_norm: Set[str] = known_last_names_norm
        self.name_to_last_name: Dict[str, str] = name_to_last_name

    def format_domain_display(self, domain_root: str) -> str:
        """Formate l'affichage d'un nom de domaine."""
        lower_root: str = domain_root.strip().lower()
        if lower_root in self.config.domain_aliases:
            display_val: str = self.config.domain_aliases[lower_root]
        elif "-" in lower_root:
            display_val = " ".join(w.capitalize() for w in lower_root.split("-") if w)
        else:
            display_val = domain_root
        return ContactTextUtils.abbreviate_locations_in_text(
            display_val, self.config.all_excluded_locations_norm
        )

    def get_domain_suffix(
        self, email: str, contact_last_name: str, base_name: str = ""
    ) -> str:
        """Retourne ' (domaine)' sans extension si le domaine n'est pas redondant."""
        domain_root: str = ContactTextUtils.extract_domain_root(email)
        if not domain_root or domain_root in self.config.ignored_domains:
            return ""
        norm_domain: str = ContactTextUtils.normalize_text(domain_root)
        if (
            norm_domain in self.known_last_names_norm
            or norm_domain in self.config.all_excluded_locations_norm
        ):
            return ""
        if contact_last_name and norm_domain == ContactTextUtils.normalize_text(
            contact_last_name
        ):
            return ""
        if base_name:
            norm_base: str = ContactTextUtils.normalize_text(base_name)
            if norm_domain == norm_base or (
                len(norm_domain) >= 4 and norm_domain in norm_base
            ):
                return ""
        return f" ({self.format_domain_display(domain_root)})"

    def anonymize_full_name(
        self, base_name: str, extra_chars: int = 0
    ) -> Tuple[str, str]:
        """Formate le prénom et remplace le nom de famille par ses initiales."""
        couple_match: Optional[re.Match[str]] = re.match(
            r"^(.+?)\s+(et|&)\s+(.+)", base_name, flags=re.IGNORECASE
        )
        if couple_match:
            anon_l, last_l = self.anonymize_full_name(
                couple_match.group(1).strip(), extra_chars=extra_chars
            )
            anon_r, last_r = self.anonymize_full_name(
                couple_match.group(3).strip(), extra_chars=extra_chars
            )
            return (
                f"{anon_l} {couple_match.group(2)} {anon_r}",
                f"{last_l} {last_r}".strip(),
            )

        last_name: Optional[str] = self.name_to_last_name.get(base_name)
        if last_name and base_name.endswith(last_name):
            first_part: str = ContactTextUtils.format_first_name(
                base_name[: -len(last_name)].strip()
            )
            initials: str = ContactTextUtils.format_initials(
                last_name, extra_chars=extra_chars
            )
            return (
                f"{first_part} {initials}".strip() if first_part else initials
            ), last_name

        tokens: List[str] = [t for t in base_name.split() if t]
        if len(tokens) >= 2:
            split_idx: int = len(tokens) - 1
            while (
                split_idx > 1
                and tokens[split_idx - 1].lower().rstrip("'\u2019")
                in ContactTextUtils.NAME_PARTICLES
            ):
                split_idx -= 1
            first_raw: str = " ".join(tokens[:split_idx])
            guessed_last: str = " ".join(tokens[split_idx:])
            fmt_first: str = ContactTextUtils.format_first_name(first_raw)
            fmt_init: str = ContactTextUtils.format_initials(
                guessed_last, extra_chars=extra_chars
            )
            return f"{fmt_first} {fmt_init}".strip(), guessed_last

        return ContactTextUtils.format_first_name(base_name), ""

    def resolve_homonym_collision(
        self,
        base_name: str,
        initial_name: str,
        last_name: str,
        suffix: str,
        assigned_owners: Dict[str, str],
        identity_to_display: Dict[str, str],
    ) -> str:
        """Résout les collisions d'homonymes par 2 lettres ou compteur (-2, -3)."""
        norm_id: str = ContactTextUtils.normalize_text(base_name)
        if norm_id in identity_to_display:
            return identity_to_display[norm_id]

        initial_disp: str = ContactTextUtils.sanitize_final_line(
            f"{initial_name}{suffix}"
        )
        if assigned_owners.get(initial_disp) in (None, norm_id):
            assigned_owners[initial_disp] = norm_id
            identity_to_display[norm_id] = initial_disp
            return initial_disp

        base_counter: str = initial_name
        if last_name and len("".join(c for c in last_name if c.isalpha())) >= 2:
            alt_name, _ = self.anonymize_full_name(base_name, extra_chars=1)
            cand: str = ContactTextUtils.sanitize_final_line(f"{alt_name}{suffix}")
            if assigned_owners.get(cand) in (None, norm_id):
                assigned_owners[cand] = norm_id
                identity_to_display[norm_id] = cand
                return cand
            base_counter = alt_name

        stem: str = base_counter.rstrip(".")
        counter: int = 2
        while True:
            fallback: str = ContactTextUtils.sanitize_final_line(
                f"{stem}-{counter}{suffix}"
            )
            if assigned_owners.get(fallback) in (None, norm_id):
                assigned_owners[fallback] = norm_id
                identity_to_display[norm_id] = fallback
                return fallback
            counter += 1
