# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Persistance JSON et synchronisation des règles de fusion/défusion."""

import json
import os
from typing import Any, Dict, List
from contact_normalizer.core_utils import SharedCoreUtils


class ContactOverridesStore:
    """Lit, sauvegarde et synchronise contacts_overrides.json avec contacts.txt."""

    def __init__(self, overrides_file: str, contacts_file: str = "") -> None:
        """Initialise le magasin sur les chemins cibles."""
        self.overrides_file: str = overrides_file
        self.contacts_file: str = contacts_file

    def load(self) -> Dict[str, Any]:
        """Charge les règles depuis contacts_overrides.json."""
        default_data: Dict[str, Any] = {"merges": {}, "splits": {}}
        if not self.overrides_file or not os.path.isfile(self.overrides_file):
            return default_data
        try:
            with open(self.overrides_file, "r", encoding="utf-8") as f_in:
                raw = json.load(f_in)
            if isinstance(raw, dict):
                merges = raw.get("merges")
                splits = raw.get("splits")
                return {
                    "merges": dict(merges) if isinstance(merges, dict) else {},
                    "splits": dict(splits) if isinstance(splits, dict) else {},
                }
        except (OSError, json.JSONDecodeError):
            pass
        return default_data

    def save(self, data: Dict[str, Any]) -> None:
        """Sauvegarde atomiquement les règles de fusion et de défusion."""
        parent_dir: str = os.path.dirname(os.path.abspath(self.overrides_file))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        payload: Dict[str, Any] = {
            "merges": data.get("merges", {}),
            "splits": data.get("splits", {}),
        }
        SharedCoreUtils.atomic_write_text(
            self.overrides_file, json.dumps(payload, ensure_ascii=False, indent=2)
        )
