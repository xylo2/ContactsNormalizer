# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module clean_formats_writer.py."""

import csv
import os
from typing import Dict, List, Tuple
from contact_normalizer.core_utils import SharedCoreUtils


class CleanFormatsWriter:
    """
    Sérialise les fiches contacts normalisées vers CSV Google Contacts,
    CSV Outlook/Excel (point-virgule UTF-8 BOM) ou vCard 3.0 (.vcf).
    """

    GOOGLE_CSV_HEADERS: Tuple[str, ...] = (
        "Name", "Given Name", "Family Name",
        "E-mail 1 - Type", "E-mail 1 - Value",
        "E-mail 2 - Type", "E-mail 2 - Value",
        "Phone 1 - Type", "Phone 1 - Value",
        "Phone 2 - Type", "Phone 2 - Value",
        "Organization 1 - Name", "Organization 1 - Title",
        "Birthday", "Address 1 - Type", "Address 1 - Formatted",
        "Notes", "Website 1 - Type", "Website 1 - Value",
    )
    OUTLOOK_CSV_HEADERS: Tuple[str, ...] = (
        "Nom complet", "Prénom", "Nom",
        "Adresse de messagerie", "Adresse de messagerie 2",
        "Téléphone mobile", "Autre téléphone",
        "Société", "Fonction", "Date de naissance",
        "Adresse postale", "Notes", "Page Web",
    )

    @staticmethod
    def escape_vcard_text(value: str) -> str:
        """Échappe les caractères spéciaux vCard 3.0 (virgule, point-virgule, antislash)."""
        escaped: str = value.replace("\\", "\\\\")
        escaped = escaped.replace(";", "\\;").replace(",", "\\,")
        return escaped.replace("\r\n", " ").replace("\n", " ").strip()
    @classmethod
    def write_google_csv(cls, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format CSV Google Contacts (UTF-8 avec BOM)."""
        parent_dir: str = os.path.dirname(os.path.abspath(target_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with open(target_path, mode="w", encoding="utf-8-sig", newline="") as f_csv:
            writer = csv.writer(f_csv)
            writer.writerow(cls.GOOGLE_CSV_HEADERS)
            for rec in records:
                emails: List[str] = rec["emails"]  # type: ignore[assignment]
                phones: List[str] = rec["phones"]  # type: ignore[assignment]
                e1, e2 = next(iter(emails), ""), (emails[1] if len(emails) > 1 else "")
                p1, p2 = next(iter(phones), ""), (phones[1] if len(phones) > 1 else "")
                addr: str = str(rec.get("address") or "")
                web: str = str(rec.get("website") or "")
                writer.writerow([
                    str(rec["display_name"]), str(rec["first_name"]), str(rec["last_name"]),
                    "Home" if e1 else "", e1, "Other" if e2 else "", e2,
                    "Mobile" if p1 else "", p1, "Other" if p2 else "", p2,
                    str(rec.get("org_name") or ""), str(rec.get("title") or ""),
                    str(rec.get("birthday") or ""), "Home" if addr else "", addr,
                    str(rec.get("notes") or ""), "Home" if web else "", web,
                ])
        return len(records)

    @classmethod
    def write_outlook_csv(cls, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format CSV Outlook / Excel (point-virgule UTF-8 BOM)."""
        parent_dir: str = os.path.dirname(os.path.abspath(target_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with open(target_path, mode="w", encoding="utf-8-sig", newline="") as f_csv:
            writer = csv.writer(f_csv, delimiter=";")
            writer.writerow(cls.OUTLOOK_CSV_HEADERS)
            for rec in records:
                emails: List[str] = rec["emails"]  # type: ignore[assignment]
                phones: List[str] = rec["phones"]  # type: ignore[assignment]
                writer.writerow([
                    str(rec["display_name"]), str(rec["first_name"]), str(rec["last_name"]),
                    next(iter(emails), ""), emails[1] if len(emails) > 1 else "",
                    next(iter(phones), ""), phones[1] if len(phones) > 1 else "",
                    str(rec.get("org_name") or ""), str(rec.get("title") or ""),
                    str(rec.get("birthday") or ""), str(rec.get("address") or ""),
                    str(rec.get("notes") or ""), str(rec.get("website") or ""),
                ])
        return len(records)

    @classmethod
    def write_vcard(cls, records: List[Dict[str, object]], target_path: str) -> int:
        """Écrit le carnet corrigé au format vCard 3.0 UTF-8 (.vcf)."""
        lines: List[str] = []
        for rec in records:
            fn_val = cls.escape_vcard_text(str(rec["display_name"]))
            last_val = cls.escape_vcard_text(str(rec["last_name"]))
            first_val = cls.escape_vcard_text(str(rec["first_name"]))
            lines.extend(["BEGIN:VCARD", "VERSION:3.0", f"N:{last_val};{first_val};;;", f"FN:{fn_val}"])
            if (org_v := cls.escape_vcard_text(str(rec.get("org_name") or ""))):
                lines.append(f"ORG:{org_v}")
            if (title_v := cls.escape_vcard_text(str(rec.get("title") or ""))):
                lines.append(f"TITLE:{title_v}")
            if (bday_v := str(rec.get("birthday") or "").strip()):
                lines.append(f"BDAY:{bday_v}")
            if (adr_v := cls.escape_vcard_text(str(rec.get("address") or ""))):
                lines.append(f"ADR;TYPE=HOME:;;{adr_v};;;;")
            if (note_v := cls.escape_vcard_text(str(rec.get("notes") or ""))):
                lines.append(f"NOTE:{note_v}")
            if (url_v := str(rec.get("website") or "").strip()):
                lines.append(f"URL:{url_v}")
            for idx, phone in enumerate(rec["phones"]):  # type: ignore[attr-defined]
                lines.append(f"TEL;TYPE={'CELL' if idx == 0 else 'VOICE'}:{phone}")
            for mail in rec["emails"]:  # type: ignore[attr-defined]
                lines.append(f"EMAIL;TYPE=INTERNET:{mail}")
            lines.append("END:VCARD")
        SharedCoreUtils.atomic_write_text(target_path, "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(records)
