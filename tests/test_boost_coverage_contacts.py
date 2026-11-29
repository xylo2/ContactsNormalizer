# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Tests ciblés pour porter la couverture de tous les modules > 90 %."""

import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.deduplicator import ContactsDeduplicator
from contact_normalizer.first_name_suggester import MissingFirstNamesSuggester
from contact_normalizer.pipeline_runner import ContactsPipelineRunner
import tools.check_code_rules as ccr
import tools.run_tests_clip as rtc


class TestBoostCoverageContacts(unittest.TestCase):
    """Couvre les branches restantes des outils CLI et du cœur contact_normalizer."""

    def setUp(self) -> None:
        self.tmp_dir: str = tempfile.mkdtemp(prefix="test_boost_cnt_")
        with open(os.path.join(self.tmp_dir, "prenoms.txt"), "w", encoding="utf-8") as f:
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
        """Couvre _auto_insert_missing_docstrings, main(--fix) et run_tests_clip.main."""
        py_ok: str = os.path.join(self.tmp_dir, "ok_mod.py")
        with open(py_ok, "w", encoding="utf-8") as f_ok:
            f_ok.write(
                "# SPDX-License-Identifier: GPL-3.0-or-later\n"
                '"""Doc."""\nx = 1\n'
            )
        py_bad: str = os.path.join(self.tmp_dir, "needs_fix.py")
        with open(py_bad, "w", encoding="utf-8") as f_bad:
            f_bad.write("#!/usr/bin/env python3\ndef demo():\n    return 42\n")

        with patch.object(ccr, "ROOT_DIR", self.tmp_dir):
            self.assertEqual(ccr.main([]), 1)
            self.assertEqual(ccr.main(["--fix"]), 0)
            self.assertFalse(ccr._auto_insert_missing_docstrings(py_bad))

        fake_proc = MagicMock(
            returncode=0,
            stdout="=== COUVERTURE (1 tests) ===\nCOUVERTURE GLOBALE | 95.0%\nTEMPS TESTS : 0.1s\n",
            stderr="",
        )
        rep_out: str = os.path.join(self.tmp_dir, "rep.txt")
        cov_out: str = os.path.join(self.tmp_dir, "cov.txt")
        with patch.object(rtc, "ROOT_DIR", self.tmp_dir), patch.object(
            rtc, "_check_code_rules", return_value=0
        ), patch("subprocess.run", return_value=fake_proc):
            rc: int = rtc.main([
                "--module", "tests.test_contacts_pipeline",
                "--no-clipboard",
                "--report-file", rep_out,
                "--coverage-file", cov_out,
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.isfile(rep_out))
            rc2: int = rtc.main(["--no-missing", "--no-clipboard"])
            self.assertEqual(rc2, 0)

        with patch.object(rtc, "_check_code_rules", return_value=1):
            self.assertEqual(rtc.main(["--no-clipboard"]), 1)

    def test_core_utils_atomic_write_sleep_and_identifiers(self) -> None:
        """Couvre atomic_write_text (verrous), prevent_sleep Windows/Linux et durées."""
        self.assertEqual(SharedCoreUtils.normalize_identifier(""), "")
        self.assertEqual(SharedCoreUtils.normalize_identifier("user@ex.fr"), "user@ex.fr")
        self.assertEqual(SharedCoreUtils.format_duration(3665.0), "1 h 01 min 05s")

        target_txt: str = os.path.join(self.tmp_dir, "locked.txt")
        with patch("os.replace", side_effect=PermissionError("locked")), patch(
            "time.sleep"
        ):
            SharedCoreUtils.atomic_write_text(target_txt, "contenu_secours")
        with open(target_txt, "r", encoding="utf-8") as f_in:
            self.assertEqual(f_in.read(), "contenu_secours")

        fake_proc = MagicMock()
        with patch.object(os, "name", "posix"), patch(
            "subprocess.Popen", return_value=fake_proc
        ):
            SharedCoreUtils.prevent_sleep(True)
            SharedCoreUtils.prevent_sleep(True)
            SharedCoreUtils.prevent_sleep(False)
            fake_proc.terminate.assert_called_once()
    def test_csv_reader_suggester_deduplicator_and_empty_pipeline(self) -> None:
        """Couvre csv_reader (enseigne+mail, tirets, manquants), suggester et pipeline vide."""
        runner = ContactsPipelineRunner(self.cfg)
        self.assertEqual(runner.run_all(), 0)
        self.assertEqual(runner._run_first_name_suggestions([]), 0)

        reader = GoogleContactsReader(self.cfg)
        self.assertEqual(reader.parse_file(os.path.join(self.tmp_dir, "absent.csv")), [])
        self.assertEqual(reader._sanitize_name_part("mail@test.fr"), "")
        self.assertEqual(reader._sanitize_name_part("..."), "")
        self.assertEqual(reader._format_org_label("   "), "")
        self.assertEqual(reader._format_org_label("cabinet camille sante"), "Cabinet Camille sante")
        self.assertEqual(
            reader._extract_full_name({"Name": '"Service" <srv@ex.fr>'}, []),
            '"Service" <srv@ex.fr>',
        )
        self.assertEqual(
            reader._extract_full_name(
                {"First Name": "Cabinet", "Last Name": "Alpha"},
                ["marc.valmont@alpha.fr"],
            ),
            "Marc Valmont (Cabinet Alpha)",
        )
        self.assertEqual(
            reader._extract_full_name(
                {"First Name": "Dupont", "Middle Name": "Sophie", "Last Name": ""},
                [],
            ),
            "Sophie Dupont",
        )
        self.assertEqual(
            reader._extract_full_name(
                {"First Name": "Jean", "Middle Name": "Luc", "Last Name": "Dupont"},
                [],
            ),
            "Jean-Luc Dupont",
        )

        os.makedirs(self.cfg.csv_directory, exist_ok=True)
        csv_sug: str = os.path.join(self.cfg.csv_directory, "sug_test.csv")
        with open(csv_sug, "w", encoding="utf-8") as f_csv:
            f_csv.write(
                "First Name;Last Name\n"
                "Cabinet;Alpha\n"
                "Camille2;Dupont\n"
                "Camilles;Dupont\n"
                "CookingPro;Blog\n"
                "Zéphyrine;Valmont\n"
            )
        suggester = MissingFirstNamesSuggester(self.cfg)
        self.assertEqual(suggester.generate_suggestions_file([csv_sug]), 1)
        with open(csv_sug, "w", encoding="utf-8") as f_csv2:
            f_csv2.write("First Name;Last Name\nCamille;Dupont\n")
        self.assertEqual(suggester.generate_suggestions_file([csv_sug]), 0)
        self.assertFalse(os.path.exists(self.cfg.suggested_first_names_file))

        dedup = ContactsDeduplicator(self.cfg)
        with self.assertRaises(FileNotFoundError):
            dedup.process()
        os.makedirs(os.path.dirname(self.cfg.anonymized_output_file), exist_ok=True)
        with open(self.cfg.anonymized_output_file, "w", encoding="utf-8") as f_an:
            f_an.write("0601020304=Jean D. - Marie M.\n0601020304=Jean D. et Marie M.\n")
        r_cnt, w_cnt, _ = dedup.process()
        self.assertEqual((r_cnt, w_cnt), (2, 1))
        with open(self.cfg.deduplicated_output_file, "r", encoding="utf-8") as f_d:
            self.assertIn("Jean D. et Marie M.", f_d.read())


if __name__ == "__main__":
    unittest.main()
