# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Gestion de la fusion et de la défusion manuelle des fiches de contacts."""

import os
import re
from typing import Any, Dict, List, Set, Tuple
from contact_normalizer.core_utils import SharedCoreUtils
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
        clean: str = str(value or "").lstrip("* ").strip()
        if not clean:
            return ""
        if "@" in clean:
            return SharedCoreUtils.normalize_identifier(clean)
        phone_norm: str = SharedCoreUtils.normalize_phone_identifier(clean)
        return phone_norm if phone_norm else SharedCoreUtils.normalize_word(clean)

    @staticmethod
    def _build_split_label_and_alias(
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
        alias_val: str = f"{alias_root}-{index}" if index > 1 else f"{alias_root}-1"
        return f"{base_name} ({suffix})", alias_val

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
        splits = overrides["splits"]
        merges = overrides["merges"]
        merges.pop(str(item.get("display_name") or "").strip().lower(), None)
        base_name: str = re.sub(
            r"\s*\([^)]*\)\s*$", "", str(item.get("display_name") or "")
        ).strip()
        base_alias: str = str(item.get("alias") or base_name).strip()
        for idx, ident in enumerate(idents, start=1):
            nk: str = self._norm_key(ident)
            if nk:
                disp, al = self._build_split_label_and_alias(
                    base_name, base_alias, ident, idx
                )
                splits[nk] = {"display_name": disp, "alias": al, "identifier": ident}
        self.save_overrides(overrides)
        self._sync_contacts_txt_rules(all_items, overrides)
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
            if old_low in merges:
                for prev_id in merges.pop(old_low).get("identifiers", []):
                    nk: str = self._norm_key(prev_id)
                    if nk and nk not in seen_norms:
                        seen_norms.add(nk)
                        collected_ids.append(prev_id)
            for ident in it.get("identifiers", []):
                nk = self._norm_key(ident)
                splits.pop(nk, None)
                if nk and nk not in seen_norms:
                    seen_norms.add(nk)
                    collected_ids.append(str(ident).strip())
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
                nk: str = self._norm_key(ident)
                if nk in splits:
                    sp = splits[nk]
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
        id_to_merge: Dict[str, str] = {}
        for mk, mi in merges.items():
            for raw_id in mi.get("identifiers", []):
                nk: str = self._norm_key(raw_id)
                if nk:
                    id_to_merge[nk] = mk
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
        self, items: List[Dict[str, Any]], overrides: Dict[str, Any]
    ) -> None:
        """Met à jour contacts.txt avec les alias défusionnés ou fusionnés."""
        contacts_txt: str = self.paths.get("contacts_file", "")
        if not contacts_txt:
            return
        rules: Dict[str, str] = {}
        if os.path.isfile(contacts_txt):
            with open(contacts_txt, "r", encoding="utf-8", errors="ignore") as f_in:
                for raw_ln in f_in:
                    ln: str = raw_ln.strip()
                    if ln and not ln.startswith("#") and "=" in ln:
                        lk, rv = [x.strip() for x in ln.split("=", 1)]
                        if lk and rv:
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
        _ = items
        os.makedirs(os.path.dirname(contacts_txt), exist_ok=True)
        lines: List[str] = [
            f"{k} = {v}\n"
            for k, v in sorted(rules.items(), key=lambda x: next(iter(x)).lower())
        ]
        SharedCoreUtils.atomic_write_text(contacts_txt, "".join(lines))
