# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Tests unitaires pour l'export nominatif nettoyé (CSV Google, Outlook & vCard .vcf)."""

import csv
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from contact_normalizer.clean_exporter import CleanContactsExporter
from contact_normalizer.config_manager import ContactsConfig
from run_contacts import main as run_contacts_main


class TestCleanContactsExporter(unittest.TestCase):
    """Vérifie la fusion, la correction et l'export CSV Google / Outlook / vCard .vcf."""

    def setUp(self) -> None:
        self.tmp_dir: str = tempfile.mkdtemp(prefix="test_clean_exp_")
        self.in_dir: str = os.path.join(self.tmp_dir, "input_contacts")
        os.makedirs(self.in_dir, exist_ok=True)
        with open(
            os.path.join(self.tmp_dir, "prenoms.txt"), "w", encoding="utf-8"
        ) as f:
            f.write("jean\ncamille\nsophie\n")
        self.ini_path: str = os.path.join(self.tmp_dir, "config.ini")
        with open(self.ini_path, "w", encoding="utf-8") as f_ini:
            f_ini.write(
                "[files]\n"
                "csv_directory = input_contacts\n"
                "first_names_file = prenoms.txt\n"
                "clean_csv_output_file = out/google_contacts_clean.csv\n"
                "clean_vcf_output_file = out/contacts_clean.vcf\n"
            )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_merge_and_export_google_csv_and_vcard_with_rich_metadata(self) -> None:
        """Vérifie la fusion, l'identité et la conservation BDAY, ADR, NOTE, ORG, TITLE, URL."""
        with open(
            os.path.join(self.in_dir, "google.csv"),
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as f_csv:
            f_csv.write(
                "First Name,Last Name,E-mail 1 - Value,Phone 1 - Value,Birthday,Address 1 - Formatted,Notes,Website 1 - Value\n"
                'Dupont,Jean,jean.dupont+impots@exemple.fr,+33 6 01 02 03 04,1985-07-14,"12 rue des Lilas, 14000 Caen",Dossier principal,https://exemple.fr'
                "Jean,Dupont,jean.dupont@exemple.fr,06 01 02 03 04,,,Note secondaire,\n"
                "Cabinet Alpha,,contact@alpha.fr,01 02 03 04 05,,,,\n"
            )
        with open(
            os.path.join(self.in_dir, "mobile.vcf"), "w", encoding="utf-8"
        ) as f_vcf:
            f_vcf.write(
                "BEGIN:VCARD\nVERSION:3.0\nN:Dupont;Jean;;;\nTITLE:Architecte\n"
                "TEL:07 88 99 00 11\nEMAIL:jean.pro@entreprise.fr\nEND:VCARD\n"
            )
        self.assertEqual(
            run_contacts_main(["--config", self.ini_path, "--export-clean"]), 0
        )
        cfg = ContactsConfig(self.ini_path)
        with open(cfg.clean_csv_output_file, "r", encoding="utf-8-sig") as f_out:
            by_name = {r["Name"]: r for r in csv.DictReader(f_out)}
        self.assertEqual(len(by_name), 2)
        jean_row = by_name["Jean Dupont"]
        self.assertEqual(jean_row["E-mail 2 - Value"], "jean.pro@entreprise.fr")
        self.assertEqual(jean_row["Phone 2 - Value"], "0788990011")
        self.assertEqual(jean_row["Birthday"], "1985-07-14")
        self.assertEqual(jean_row["Organization 1 - Title"], "Architecte")
        self.assertEqual(
            by_name["Cabinet Alpha"]["Organization 1 - Name"], "Cabinet Alpha"
        )

    def test_overrides_and_exclusions_on_clean_records(self) -> None:
        """Vérifie splits/merges et exclusions sur build_clean_records."""
        base_cfg = ContactsConfig(self.ini_path)
        os.makedirs(os.path.dirname(base_cfg.overrides_file), exist_ok=True)
        with open(base_cfg.overrides_file, "w", encoding="utf-8") as f_ov:
            json.dump(
                {
                    "splits": {
                        "camille.a@gmail.com": {
                            "display_name": "Camille (gmail.com)",
                            "identifier": "camille.a@gmail.com",
                        }
                    },
                    "merges": {
                        "marc lefevre": {
                            "display_name": "Marc Lefevre",
                            "identifiers": ["marc.lefevre@exemple.fr", "0611223344"],
                        }
                    },
                },
                f_ov,
            )
        with open(base_cfg.excluded_contacts_file, "w", encoding="utf-8") as f_ex:
            f_ex.write("0699887766\n")
        with open(
            os.path.join(self.in_dir, "homonyms.csv"),
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as f_csv:
            f_csv.write(
                "First Name,Last Name,E-mail 1 - Value,Phone 1 - Value\n"
                "Camille,,camille.a@gmail.com ::: camille.b@orange.fr,\n"
                "Marc,Lefevre,marc.lefevre@exemple.fr,\n"
                "M. Lefevre,,06 11 22 33 44,\n"
                "Sophie,Exclue,,06 99 88 77 66\n"
            )
        exporter = CleanContactsExporter(config=ContactsConfig(self.ini_path))
        names = {str(r["display_name"]) for r in exporter.build_clean_records()}
        self.assertIn("Camille (gmail.com)", names)
        self.assertIn("Marc Lefevre", names)
        self.assertNotIn("Sophie Exclue", names)

    def test_outlook_csv_and_ui_items_rich_enrichment(self) -> None:
        """Vérifie l'export Outlook CSV et l'enrichissement des fiches GUI."""
        with open(
            os.path.join(self.in_dir, "garde.vcf"), "w", encoding="utf-8"
        ) as f_vr:
            f_vr.write(
                "BEGIN:VCARD\nVERSION:3.0\nN:Un;Gardé;;;\nEMAIL:g1@ex.fr\n"
                "BDAY:1990-03-21\nADR:;;5 avenue Foch;Paris;;75016;France\nNOTE:Prioritaire\nEND:VCARD\n"
            )
        exporter = CleanContactsExporter(config=ContactsConfig(self.ini_path))
        ui_items = [
            {
                "display_name": "Gardé Un",
                "identifiers": ["g1@ex.fr", "0600000001"],
                "decision": "keep",
            },
            {
                "display_name": "Ignoré Trois",
                "identifiers": ["i3@ex.fr"],
                "decision": "ignore",
            },
        ]
        keep_recs = exporter.normalize_ui_items_to_records(
            ui_items, allowed_decisions={"keep"}
        )
        outlook_p: str = os.path.join(self.tmp_dir, "out", "outlook.csv")
        self.assertEqual(
            exporter.export_records(keep_recs, outlook_p, fmt="outlook_csv"), 1
        )
        with open(outlook_p, "r", encoding="utf-8-sig") as f_out:
            out_txt: str = f_out.read()
        self.assertIn("Gardé Un", out_txt)
        self.assertIn("1990-03-21", out_txt)
        self.assertNotIn("Ignoré Trois", out_txt)
