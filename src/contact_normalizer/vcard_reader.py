# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module vcard_reader.py."""

import os
import quopri
import re
from typing import Any, Dict, List, Tuple
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.csv_reader import GoogleContactsReader


class VCardContactsReader:
    """
    Lit les fichiers vCard (.vcf 2.1 / 3.0 / 4.0) exportés depuis Apple / iCloud,
    Android ou Thunderbird et convertit chaque fiche en lignes normalisées
    compatibles avec GoogleContactsReader.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise le lecteur vCard avec la configuration active."""
        self.config: ContactsConfig = config
        self._csv_helper: GoogleContactsReader = GoogleContactsReader(config=config)

    @staticmethod
    def _unfold_vcard_lines(raw_text: str) -> List[str]:
        """Déplie les lignes continuées (RFC 6350 : saut de ligne suivi d'un espace ou tabulation)."""
        normalized: str = raw_text.replace("\r\n", "\n").replace("\r", "\n")
        unfolded: str = re.sub(r"\n[ \t]", "", normalized)
        return [ln.strip() for ln in unfolded.split("\n") if ln.strip()]

    @staticmethod
    def _decode_vcard_value(params_str: str, raw_val: str) -> str:
        """Décode une valeur vCard (QUOTED-PRINTABLE et échappements \\, \\; \\n)."""
        val: str = raw_val
        upper_params: str = params_str.upper()
        if "QUOTED-PRINTABLE" in upper_params:
            charset_m = re.search(r"CHARSET=([A-Za-z0-9_\-]+)", upper_params)
            charset: str = charset_m.group(1) if charset_m else "utf-8"
            try:
                val = quopri.decodestring(val.encode("ascii", errors="ignore")).decode(
                    charset, errors="ignore"
                )
            except Exception:
                pass
        val = val.replace("\\n", " ").replace("\\N", " ")
        val = val.replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
        return val.strip()

    @staticmethod
    def _split_unescaped_semicolons(text: str) -> List[str]:
        """Découpe un champ N ou ADR sur ';' non échappés."""
        parts: List[str] = re.split(r"(?<!\\);", text)
        return [p.replace("\\;", ";").replace("\\,", ",").strip() for p in parts]

    @staticmethod
    def _read_vcard_text(file_path: str) -> str:
        """Lit un fichier .vcf en UTF-8 (avec BOM) ou en repli Windows-1252."""
        with open(file_path, mode="rb") as f_bin:
            raw_bytes: bytes = f_bin.read()
        for enc in ("utf-8-sig", "cp1252"):
            try:
                return raw_bytes.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw_bytes.decode("utf-8", errors="replace")
    @staticmethod
    def _new_card_state() -> Dict[str, Any]:
        """Crée un dictionnaire d'état vierge pour l'analyse d'une fiche vCard."""
        return {
            "first_name": "", "middle_name": "", "last_name": "",
            "full_name": "", "org_name": "", "title": "",
            "birthday": "", "address": "", "notes": "",
            "url": "", "emails": [], "phones": [],
        }

    def _apply_vcard_property(
        self, state: Dict[str, Any], prop_name: str, params_str: str, raw_val: str
    ) -> None:
        """Met à jour l'état d'une fiche vCard à partir d'une propriété décodée."""
        decoded_val: str = self._decode_vcard_value(params_str, raw_val)
        if not decoded_val:
            return
        if prop_name == "N":
            n_parts: List[str] = self._split_unescaped_semicolons(raw_val)
            state["last_name"] = self._decode_vcard_value(params_str, n_parts[0]) if len(n_parts) > 0 else ""
            state["first_name"] = self._decode_vcard_value(params_str, n_parts[1]) if len(n_parts) > 1 else ""
            state["middle_name"] = self._decode_vcard_value(params_str, n_parts[2]) if len(n_parts) > 2 else ""
        elif prop_name == "FN":
            state["full_name"] = decoded_val
        elif prop_name == "ORG" and not state["org_name"]:
            state["org_name"] = decoded_val.replace(";", " ").strip()
        elif prop_name == "TITLE" and not state["title"]:
            state["title"] = decoded_val
        elif prop_name == "BDAY" and not state["birthday"]:
            state["birthday"] = decoded_val
        elif prop_name == "ADR" and not state["address"]:
            adr_parts = [p for p in self._split_unescaped_semicolons(raw_val) if p]
            state["address"] = self._decode_vcard_value(params_str, ", ".join(adr_parts))
        elif prop_name == "NOTE" and not state["notes"]:
            state["notes"] = decoded_val
        elif prop_name == "URL" and not state["url"]:
            state["url"] = decoded_val
        elif prop_name == "EMAIL":
            state["emails"].append(decoded_val)
        elif prop_name == "TEL":
            state["phones"].append(decoded_val)

    @staticmethod
    def _finalize_card_row(state: Dict[str, Any]) -> Dict[str, str]:
        """Convertit l'état accumulé d'une fiche vCard en ligne compatible CSV."""
        first_name: str = str(state["first_name"])
        last_name: str = str(state["last_name"])
        effective_full: str = str(state["full_name"] or state["org_name"])
        return {
            "First Name": first_name,
            "Middle Name": str(state["middle_name"]),
            "Last Name": last_name,
            "Name": effective_full if not (first_name or last_name) else "",
            "E-mail 1 - Value": ":::".join(state["emails"]),
            "Phone 1 - Value": ":::".join(state["phones"]),
            "Organization 1 - Name": str(state["org_name"]),
            "Organization 1 - Title": str(state["title"]),
            "Birthday": str(state["birthday"]),
            "Address 1 - Formatted": str(state["address"]),
            "Notes": str(state["notes"]),
            "Website 1 - Value": str(state["url"]),
        }
    def parse_file_rows(self, file_path: str) -> List[Dict[str, str]]:
        """Retourne les fiches d'un fichier .vcf sous forme de dictionnaires compatibles CSV."""
        if not os.path.exists(file_path):
            return []
        lines: List[str] = self._unfold_vcard_lines(self._read_vcard_text(file_path))
        rows: List[Dict[str, str]] = []
        in_card: bool = False
        state: Dict[str, Any] = self._new_card_state()

        for line in lines:
            upper_line: str = line.upper()
            if upper_line == "BEGIN:VCARD":
                in_card = True
                state = self._new_card_state()
                continue
            if upper_line == "END:VCARD":
                if in_card and (state["emails"] or state["phones"]):
                    rows.append(self._finalize_card_row(state))
                in_card = False
                continue
            if not in_card or ":" not in line:
                continue
            prop_head, raw_val = line.split(":", 1)
            prop_parts: List[str] = prop_head.split(";")
            prop_name: str = prop_parts[0].split(".")[-1].upper().strip()
            self._apply_vcard_property(state, prop_name, ";".join(prop_parts[1:]), raw_val)
        return rows

    def parse_file(self, file_path: str) -> List[Tuple[str, str]]:
        """Extrait toutes les paires (coordonnée, identité) depuis un fichier .vcf."""
        rows: List[Dict[str, str]] = self.parse_file_rows(file_path)
        results: List[Tuple[str, str]] = []
        for row in rows:
            row_values: List[str] = []
            row_emails: List[str] = []
            for raw_mail in (row.get("E-mail 1 - Value") or "").split(":::"):
                norm_m: str = self._csv_helper._normalize_value(raw_mail, is_phone=False, is_email=True)
                if norm_m:
                    row_values.append(norm_m)
                    row_emails.append(norm_m)
            for raw_tel in (row.get("Phone 1 - Value") or "").split(":::"):
                norm_t: str = self._csv_helper._normalize_value(raw_tel, is_phone=True, is_email=False)
                if norm_t:
                    row_values.append(norm_t)

            identity: str = self._csv_helper._extract_full_name(row, row_emails)
            if identity:
                for val in row_values:
                    results.append((val, identity))

        print(f"[INFO] {len(results)} entrée(s) extraite(s) depuis '{file_path}' (vCard .vcf).")
        return results
