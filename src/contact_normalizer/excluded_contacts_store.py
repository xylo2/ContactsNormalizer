# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Chargement et vérification des contacts exclus depuis excluded_contacts.txt."""

import os
from typing import List, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils


class ExcludedContactsStore:
    """Charge et indexe les coordonnées et libellés de liste noire."""

    def __init__(self, excluded_file: str, separator: str = "=") -> None:
        """Initialise le magasin d'exclusions sur le fichier cible."""
        self.excluded_file: str = excluded_file
        self.separator: str = separator

    def load(self) -> Tuple[Set[str], Set[str]]:
        """Retourne (identifiants_normalisés, libellés_normalisés) exclus."""
        ids: Set[str] = set()
        labels: Set[str] = set()
        if not self.excluded_file or not os.path.exists(self.excluded_file):
            return ids, labels
        with open(self.excluded_file, "r", encoding="utf-8", errors="ignore") as f_in:
            for raw_line in f_in:
                line: str = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                parts: List[str] = (
                    [p.strip() for p in line.split(self.separator, 1)]
                    if self.separator in line
                    else [line]
                )
                for part in parts:
                    if not part:
                        continue
                    norm_id: str = SharedCoreUtils.normalize_identifier(part)
                    if "@" in part or SharedCoreUtils.normalize_phone_identifier(part):
                        if norm_id:
                            ids.add(norm_id)
                    else:
                        norm_lbl: str = SharedCoreUtils.normalize_compact_text(part)
                        if norm_lbl:
                            labels.add(norm_lbl)
        return ids, labels
