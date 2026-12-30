# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Gestion de la fusion et de la défusion manuelle des fiches de contacts."""

import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from contact_normalizer.contact_grouping_helpers import (
    build_split_label_and_alias,
    normalize_grouping_key,
    sync_contacts_txt_rules,
)
from contact_normalizer.overrides_store import ContactOverridesStore


class ContactGroupingService:
    """Persiste et applique les fusions et défusions dans contacts_overrides.json."""

    def __init__(self, paths: Dict[str, str]) -> None:
        """Initialise le service avec les chemins du dossier actif."""
        self.paths: Dict[str, str] = paths
        self.overrides_file: str = os.path.join(
            paths["contacts_dir"], "contacts_overrides.json"
        )
        self._store: ContactOverridesStore = ContactOverridesStore(
            overrides_file=self.overrides_file,
            contacts_file=paths.get("contacts_file", ""),
        )

    def load_overrides(self) -> Dict[str, Any]:
        """Charge les règles depuis contacts_overrides.json."""
        return self._store.load()

    def save_overrides(self, data: Dict[str, Any]) -> None:
        """Sauvegarde atomiquement les règles de fusion et de défusion."""
        self._store.save(data)

    @staticmethod
    def _norm_key(value: str) -> str:
        """Normalise un identifiant (e-mail, téléphone ou nom) pour indexation."""
        return normalize_grouping_key(value)

    @staticmethod
    def _build_split_label_and_alias(
        base_name: str, base_alias: str, ident: str, index: int
    ) -> Tuple[str, str]:
        """Génère un libellé et un alias distincts pour une coordonnée défusionnée."""
        return build_split_label_and_alias(base_name, base_alias, ident, index)

    def split_contact_item(
        self, item: Dict[str, Any], all_items: List[Dict[str, Any]]
    ) -> int:
        """Éclate un contact multi-coordonnées en fiches individuelles distinctes."""
        idents: List[str] = [
            str(x).strip() for x in item.get("identifiers", []) if str(x).strip()
        ]
        if len(idents) < 2:
            return 0
        overrides = self.load_overrides()
        old_disp: str = str(item.get("display_name") or "").strip()
        overrides["merges"].pop(old_disp.lower(), None)
        base_name: str = re.sub(r"\s*\([^)]*\)\s*$", "", old_disp).strip()
        base_alias: str = str(item.get("alias") or base_name).strip()
        for idx, ident in enumerate(idents, start=1):
            nk: str = self._norm_key(ident)
            if nk:
                disp, al = self._build_split_label_and_alias(
                    base_name, base_alias, ident, idx
                )
                overrides["splits"][nk] = {
                    "display_name": disp,
                    "alias": al,
                    "identifier": ident,
                }
        self.save_overrides(overrides)
        self._sync_contacts_txt_rules(all_items, overrides, removed_keys={old_disp})
        return len(idents)

    @staticmethod
    def is_grouped_contact(item: Dict[str, Any]) -> bool:
        """Indique si une fiche regroupe plusieurs coordonnées ou une fusion."""
        if item.get("is_merged"):
            return True
        non_empty = [x for x in item.get("identifiers", []) if str(x).strip()]
        return len(non_empty) >= 2

    def _collect_merged_identifiers(
        self,
        selected_items: List[Dict[str, Any]],
        merges: Dict[str, Any],
        splits: Dict[str, Any],
    ) -> List[str]:
        """Agrège sans doublon les coordonnées et libellés des fiches fusionnées."""
        collected_ids: List[str] = []
        seen_norms: Set[str] = set()
        for it in selected_items:
            old_low: str = str(it.get("display_name") or "").strip().lower()
            raw_pool: List[str] = list(
                merges.pop(old_low, {}).get("identifiers", [])
            ) + [str(x).strip() for x in it.get("identifiers", [])]
            for ident in raw_pool:
                nk: str = self._norm_key(ident)
                splits.pop(nk, None)
                if nk and nk not in seen_norms:
                    seen_norms.add(nk)
                    collected_ids.append(ident)
            name_val: str = str(it.get("display_name") or "").strip()
            name_nk: str = self._norm_key(name_val)
            if name_nk and name_nk not in seen_norms:
                seen_norms.add(name_nk)
                collected_ids.append(name_val)
        return collected_ids

    def merge_contact_items(
        self,
        selected_items: List[Dict[str, Any]],
        target_name: str,
        all_items: List[Dict[str, Any]],
    ) -> str:
        """Fusionne plusieurs fiches contacts sous un même nom et alias unifié."""
        if len(selected_items) < 2:
            return ""
        clean_name: str = (
            target_name.strip()
            or str(next(iter(selected_items)).get("display_name") or "").strip()
        )
        if not clean_name:
            return ""
        from contact_normalizer.catalog_parser import build_person_initial_alias

        alias_val: str = build_person_initial_alias("", "", fallback=clean_name)
        overrides = self.load_overrides()
        collected_ids = self._collect_merged_identifiers(
            selected_items, overrides["merges"], overrides["splits"]
        )
        overrides["merges"][clean_name.lower()] = {
            "display_name": clean_name,
            "alias": alias_val,
            "identifiers": collected_ids,
        }
        self.save_overrides(overrides)
        self._sync_contacts_txt_rules(all_items, overrides)
        return clean_name

    def _apply_splits(
        self, items: List[Dict[str, Any]], splits: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Applique les règles de défusion sur chaque contact brut."""
        working: List[Dict[str, Any]] = []
        for it in items:
            rem_idents: List[str] = []
            for ident in it.get("identifiers", []):
                sp = splits.get(self._norm_key(ident))
                if sp is not None:
                    working.append(
                        {
                            **it,
                            "display_name": str(
                                sp.get("display_name") or it["display_name"]
                            ),
                            "alias": str(sp.get("alias") or it["alias"]),
                            "identifiers": [str(sp.get("identifier") or ident)],
                            "is_merged": False,
                        }
                    )
                else:
                    rem_idents.append(ident)
            if rem_idents or not it.get("identifiers"):
                working.append({**it, "identifiers": rem_idents})
        return working

    def _find_merge_target(
        self, item: Dict[str, Any], id_to_merge: Dict[str, str]
    ) -> str:
        """Recherche la clé de fusion correspondant au nom ou aux identifiants."""
        cands: List[str] = [str(item.get("display_name") or "")] + list(
            item.get("identifiers", [])
        )
        for cand in cands:
            nk: str = self._norm_key(cand)
            if nk in id_to_merge:
                return id_to_merge[nk]
        return ""

    def _build_merge_index(self, merges: Dict[str, Any]) -> Dict[str, str]:
        """Construit l'index identifiant normalisé -> clé de fusion."""
        id_to_merge: Dict[str, str] = {}
        for mk, mi in merges.items():
            for raw_id in mi.get("identifiers", []):
                nk: str = self._norm_key(raw_id)
                if nk:
                    id_to_merge[nk] = mk
        return id_to_merge

    def apply_overrides_to_items(
        self, items: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Applique les défusions puis les fusions sur la liste brute des contacts."""
        overrides = self.load_overrides()
        working = self._apply_splits(items, overrides.get("splits", {}))
        merges: Dict[str, Any] = overrides.get("merges", {})
        if not merges:
            return sorted(
                working, key=lambda x: str(x.get("display_name") or "").lower()
            )
        id_to_merge: Dict[str, str] = self._build_merge_index(merges)
        buckets: Dict[str, Dict[str, Any]] = {}
        final_list: List[Dict[str, Any]] = []
        for it in working:
            matched_m: str = self._find_merge_target(it, id_to_merge)
            if not matched_m:
                final_list.append(it)
                continue
            m_info = merges[matched_m]
            b = buckets.setdefault(
                matched_m,
                {
                    "display_name": str(
                        m_info.get("display_name") or it["display_name"]
                    ),
                    "alias": str(m_info.get("alias") or it["alias"]),
                    "identifiers": [],
                    "count": 0,
                    "is_merged": True,
                    "decision": it.get("decision", "undecided"),
                    "selected": bool(it.get("selected", True)),
                },
            )
            b["count"] = int(b["count"]) + int(it.get("count", 0))
            for ident in it.get("identifiers", []):
                if ident not in b["identifiers"]:
                    b["identifiers"].append(ident)
        return sorted(
            final_list + list(buckets.values()),
            key=lambda x: str(x.get("display_name") or "").lower(),
        )

    def _sync_contacts_txt_rules(
        self,
        items: List[Dict[str, Any]],
        overrides: Dict[str, Any],
        removed_keys: Optional[Set[str]] = None,
    ) -> None:
        """Met à jour contacts.txt avec les alias défusionnés ou fusionnés."""
        _ = items
        sync_contacts_txt_rules(
            self.paths.get("contacts_file", ""), overrides, removed_keys
        )
