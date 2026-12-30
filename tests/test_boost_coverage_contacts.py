# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests ciblés pour les outils CLI et le cœur contact_normalizer."""

import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.deduplicator import ContactsDeduplicator
from contact_normalizer.pipeline_runner import ContactsPipelineRunner
from contact_normalizer.vcard_reader import VCardContactsReader
import tools.check_code_rules as ccr
import tools.run_tests_clip as rtc


class TestBoostCoverageContacts(unittest.TestCase):
    """Couvre les outils CLI et les contrats publics de contact_normalizer."""

    def setUp(self) -> None:
        self.tmp_dir: str = tempfile.mkdtemp(prefix="test_boost_cnt_")
        with open(
            os.path.join(self.tmp_dir, "prenoms.txt"), "w", encoding="utf-8"
        ) as f:
            f.write("camille\nmarc\nsophie\njean\nmarie\n")
        self.ini_path: str = os.path.join(self.tmp_dir, "config.ini")
        with open(self.ini_path, "w", encoding="utf-8") as f_ini:
            f_ini.write(
                "[files]\n"
                "csv_directory = input_contacts\n"
                "first_names_file = prenoms.txt\n"
                "suggested_first_names_file = out/suggested.txt\n"
                "output_file = out/indexed.txt\n"
                "anonymized_output_file = out/anonymized.txt\n"
                "surnames_output_file = out/surnames.txt\n"
                "deduplicated_output_file = out/dedup.txt\n"
                "inverted_output_file = out/contacts.txt\n"
            )
        self.cfg: ContactsConfig = ContactsConfig(self.ini_path)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_tools_check_code_rules_and_run_tests_clip_cli(self) -> None:
        """Vérifie check_code_rules (--fix) et la délégation run_tests_clip.main."""
        py_ok: str = os.path.join(self.tmp_dir, "ok_mod.py")
        with open(py_ok, "w", encoding="utf-8") as f_ok:
            f_ok.write(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Doc."""\nx = 1\n'
            )
        py_bad: str = os.path.join(self.tmp_dir, "needs_fix.py")
        with open(py_bad, "w", encoding="utf-8") as f_bad:
            f_bad.write("#!/usr/bin/env python3\ndef demo():\n    return 42\n")

        with patch.object(ccr, "ROOT_DIR", self.tmp_dir):
            self.assertEqual(ccr.main([]), 1)
            self.assertEqual(ccr.main(["--fix"]), 0)
            self.assertEqual(ccr.main(["--fix"]), 0)

        with patch.object(rtc, "run_cli", return_value=0) as mock_cli:
            self.assertEqual(rtc.main(), 0)
            mock_cli.assert_called_once()

    def test_core_utils_atomic_write_and_identifiers(self) -> None:
        """Couvre atomic_write_text (verrous), normalisation et durées."""
        self.assertEqual(SharedCoreUtils.normalize_identifier(""), "")
        self.assertEqual(
            SharedCoreUtils.normalize_identifier("user@ex.fr"), "user@ex.fr"
        )
        self.assertEqual(SharedCoreUtils.format_duration(3665.0), "1 h 01 min 5s")

        target_txt: str = os.path.join(self.tmp_dir, "locked.txt")
        with (
            patch("os.replace", side_effect=PermissionError("locked")),
            patch("time.sleep"),
        ):
            SharedCoreUtils.atomic_write_text(target_txt, "contenu_secours")
        with open(target_txt, "r", encoding="utf-8") as f_in:
            self.assertEqual(f_in.read(), "contenu_secours")

    def test_core_utils_prevent_sleep_posix(self) -> None:
        """Couvre l'inhibition de veille POSIX via systemd-inhibit."""
        with (
            patch.object(os, "name", "posix"),
            patch("subprocess.Popen", side_effect=OSError("no systemd")) as mock_popen,
        ):
            SharedCoreUtils.prevent_sleep(True)
            SharedCoreUtils.prevent_sleep(False)
            self.assertEqual(mock_popen.call_count, 1)
            self.assertEqual(
                SharedCoreUtils.resolve_config_path(self.ini_path, self.tmp_dir),
                os.path.normpath(self.ini_path),
            )

    def test_public_csv_vcard_readers_and_deduplicator(self) -> None:
        """Valide parse_file (CSV/vCard cp1252), le pipeline vide et deduplicator."""
        runner = ContactsPipelineRunner(self.cfg)
        self.assertEqual(runner.run_all(), 0)

        reader = GoogleContactsReader(self.cfg)
        self.assertEqual(
            reader.parse_file(os.path.join(self.tmp_dir, "absent.csv")), []
        )

        os.makedirs(self.cfg.csv_directory, exist_ok=True)
        sample_csv: str = os.path.join(self.cfg.csv_directory, "cas_limites.csv")
        with open(sample_csv, "w", encoding="utf-8-sig", newline="") as f_csv:
            f_csv.write(
                "First Name;Middle Name;Last Name;Name;E-mail 1 - Value;Phone 1 - Value\n"
                ';;;"""Service"" <srv@ex.fr>";srv@ex.fr;\n'
                "Cabinet;;Alpha;;marc.valmont@alpha.fr;\n"
                "Dupont;Sophie;;;;06 11 22 33 44\n"
                "Jean;Luc;Dupont;;;06 55 66 77 88\n"
            )
        parsed_csv = dict(reader.parse_file(sample_csv))
        self.assertEqual(parsed_csv["srv@ex.fr"], '"Service" <srv@ex.fr>')
        self.assertEqual(
            parsed_csv["marc.valmont@alpha.fr"], "Marc Valmont (Cabinet Alpha)"
        )
        self.assertEqual(parsed_csv["06 11 22 33 44"], "Sophie Dupont")
        self.assertEqual(parsed_csv["06 55 66 77 88"], "Jean-Luc Dupont")

        cp1252_vcf: str = os.path.join(self.cfg.csv_directory, "legacy_cp1252.vcf")
        with open(cp1252_vcf, "wb") as f_bin:
            f_bin.write(
                (
                    "BEGIN:VCARD\r\nVERSION:2.1\r\nN:Lefèvre;Élodie;;;\r\n"
                    "TEL:0032 470 12 34 56\r\nEND:VCARD\r\n"
                ).encode("cp1252")
            )
        vcf_pairs = VCardContactsReader(self.cfg).parse_file(cp1252_vcf)
        self.assertEqual(vcf_pairs, [("0032 470 12 34 56", "Élodie Lefèvre")])

        dedup = ContactsDeduplicator(self.cfg)
        with self.assertRaises(FileNotFoundError):
            dedup.process()
        os.makedirs(os.path.dirname(self.cfg.anonymized_output_file), exist_ok=True)
        with open(self.cfg.anonymized_output_file, "w", encoding="utf-8") as f_an:
            f_an.write(
                "0601020304=Jean D. - Marie M.\n"
                "0601020304=Jean D. et Marie M.\n"
                "0032 470 12 34 56=Élodie L.\n"
                "+32470123456=Élodie L.\n"
            )
        r_cnt, w_cnt, _ = dedup.process()
        self.assertEqual((r_cnt, w_cnt), (4, 2))
        with open(self.cfg.deduplicated_output_file, "r", encoding="utf-8") as f_d:
            ded_txt: str = f_d.read()
        self.assertIn("Jean D. et Marie M.", ded_txt)
        self.assertIn("+32470123456=Élodie L.", ded_txt)


if __name__ == "__main__":
    unittest.main()
