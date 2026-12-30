# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Tests unitaires pour le filtrage persistant des contacts supprimés."""

import csv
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

from contact_normalizer.config_manager import ContactsConfig
from run_contacts import main as run_contacts_main


class TestExcludedContacts(unittest.TestCase):
    """Vérifie qu'un contact inscrit dans excluded_contacts_file est ignoré."""

    def setUp(self) -> None:
        self.tmp_dir: str = tempfile.mkdtemp(prefix="test_excl_cnt_")
        self.in_dir: str = os.path.join(self.tmp_dir, "input_contacts")
        os.makedirs(self.in_dir, exist_ok=True)
        with open(
            os.path.join(self.tmp_dir, "prenoms.txt"), "w", encoding="utf-8"
        ) as f:
            f.write("jean\nmarie\n")
        self.ini_path: str = os.path.join(self.tmp_dir, "config.ini")
        with open(self.ini_path, "w", encoding="utf-8") as f_ini:
            f_ini.write(
                "[files]\n"
                "csv_directory = input_contacts\n"
                "first_names_file = prenoms.txt\n"
                "excluded_contacts_file = out/excluded_contacts.txt\n"
                "inverted_output_file = out/contacts.txt\n"
                "clean_csv_output_file = out/google_contacts_clean.csv\n"
                "clean_vcf_output_file = out/contacts_clean.vcf\n"
            )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_excluded_contacts_ignored_in_pipeline_and_clean_export(self) -> None:
        """Exclut par téléphone FR/INTL, par e-mail avec +alias et par libellé."""
        csv_path: str = os.path.join(self.in_dir, "contacts.csv")
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as f_csv:
            f_csv.write(
                "First Name,Last Name,E-mail 1 - Value,Phone 1 - Value\n"
                "Jean,Dupont,jean.dupont@exemple.fr,+33 6 11 22 33 44\n"
                "Marie,Martin,marie.martin@exemple.fr,06 99 88 77 66\n"
            )

        out_dir: str = os.path.join(self.tmp_dir, "out")
        os.makedirs(out_dir, exist_ok=True)
        excl_path: str = os.path.join(out_dir, "excluded_contacts.txt")
        with open(excl_path, "w", encoding="utf-8") as f_ex:
            f_ex.write(
                "# Contacts supprimés dans AnonVault\n06 11 22 33 44\njean.dupont+alias@exemple.fr\n"
            )

        rc: int = run_contacts_main(["--config", self.ini_path, "--export-clean"])
        self.assertEqual(rc, 0)

        cfg = ContactsConfig(self.ini_path)
        with open(cfg.inverted_output_file, "r", encoding="utf-8") as f_inv:
            inv_txt: str = f_inv.read()
        self.assertNotIn("Jean D.", inv_txt)
        self.assertIn("Marie M.", inv_txt)

        with open(cfg.clean_csv_output_file, "r", encoding="utf-8-sig") as f_clean:
            rows = list(csv.DictReader(f_clean))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Name"], "Marie Martin")


if __name__ == "__main__":
    unittest.main()
