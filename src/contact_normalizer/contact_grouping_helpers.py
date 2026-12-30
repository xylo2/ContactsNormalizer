# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Primitives de normalisation et synchronisation contacts.txt pour les fusions."""

import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils


def normalize_grouping_key(value: str) -> str:
    """Normalise un identifiant (e-mail, téléphone ou nom) pour indexation."""
    clean: str = str(value or "").lstrip("* ").strip()
    if not clean:
        return ""
    if "@" in clean:
        return SharedCoreUtils.normalize_identifier(clean)
    phone_norm: str = SharedCoreUtils.normalize_phone_identifier(clean)
    return phone_norm if phone_norm else SharedCoreUtils.normalize_word(clean)


def build_split_label_and_alias(
    base_name: str, base_alias: str, ident: str, index: int
) -> Tuple[str, str]:
    """Génère un libellé et un alias distincts pour une coordonnée défusionnée."""
    clean_id: str = ident.strip()
    suffix: str = f"#{index}"
    if "@" in clean_id:
        suffix = clean_id.split("@", 1)[1].strip().lower() or suffix
    elif any(ch.isdigit() for ch in clean_id):
        digits: str = re.sub(r"\D", "", clean_id)
        suffix = f"fin {digits[-4:]}" if len(digits) >= 4 else clean_id
    alias_root: str = base_alias.rstrip(".").strip() or base_name
    return f"{base_name} ({suffix})", f"{alias_root}-{index}"


def sync_contacts_txt_rules(
    contacts_txt: str,
    overrides: Dict[str, Any],
    removed_keys: Optional[Set[str]] = None,
) -> None:
    """Met à jour contacts.txt avec les alias défusionnés ou fusionnés."""
    if not contacts_txt:
        return
    removed_low: Set[str] = {
        k.strip().lower() for k in (removed_keys or set()) if k.strip()
    }
    rules: Dict[str, str] = {}
    if os.path.isfile(contacts_txt):
        with open(contacts_txt, "r", encoding="utf-8", errors="ignore") as f_in:
            for raw_ln in f_in:
                ln: str = raw_ln.strip()
                if ln and not ln.startswith("#") and "=" in ln:
                    lk, rv = [x.strip() for x in ln.split("=", 1)]
                    if lk and rv and lk.lower() not in removed_low:
                        rules[lk] = rv
    for sp in overrides.get("splits", {}).values():
        iv: str = str(sp.get("identifier") or "").strip()
        av: str = str(sp.get("alias") or "").strip()
        if iv and av:
            rules[iv] = av
    for mi in overrides.get("merges", {}).values():
        av: str = str(mi.get("alias") or "").strip()
        dv: str = str(mi.get("display_name") or "").strip()
        if dv and av:
            rules[dv] = av
        for iv in mi.get("identifiers", []):
            if iv and av:
                rules[str(iv).strip()] = av
    os.makedirs(os.path.dirname(contacts_txt), exist_ok=True)
    lines: List[str] = [
        f"{k} = {v}\n"
        for k, v in sorted(rules.items(), key=lambda x: next(iter(x)).lower())
    ]
    SharedCoreUtils.atomic_write_text(contacts_txt, "".join(lines))
