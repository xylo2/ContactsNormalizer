# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module pipeline_runner.py."""

import os
import time
from typing import List, Tuple
from contact_normalizer.anonymizer import ContactsAnonymizer
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.deduplicator import ContactsDeduplicator
from contact_normalizer.first_name_suggester import MissingFirstNamesSuggester
from contact_normalizer.output_writer import ContactsOutputWriter
from contact_normalizer.vcard_reader import VCardContactsReader


class ContactsPipelineRunner:
    """
    Orchestre l'extraction des contacts, la suggestion de prénoms,
    l'anonymisation des noms de famille et le dédoublonnage final.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'orchestrateur avec la configuration active."""
        self.config: ContactsConfig = config

    def _run_first_name_suggestions(self, csv_files: List[str]) -> int:
        """Génère ou nettoie le fichier de suggestion de prénoms inédits."""
        if not csv_files:
            return 0
        suggester: MissingFirstNamesSuggester = MissingFirstNamesSuggester(
            config=self.config
        )
        suggested_count: int = suggester.generate_suggestions_file(csv_files)
        if suggested_count > 0:
            print(
                f"[PRÉNOMS] {suggested_count} prénom(s) inédit(s) suggéré(s) "
                f"-> '{self.config.suggested_first_names_file}'."
            )
        return suggested_count

    def _parse_all_input_files(self, csv_files: List[str]) -> List[Tuple[str, str]]:
        """Lit l'ensemble des fichiers CSV et vCard du répertoire source."""
        csv_reader: GoogleContactsReader = GoogleContactsReader(config=self.config)
        vcard_reader: VCardContactsReader = VCardContactsReader(config=self.config)
        all_records: List[Tuple[str, str]] = []
        for file_path in csv_files:
            if file_path.lower().endswith(".vcf"):
                file_records: List[Tuple[str, str]] = vcard_reader.parse_file(file_path)
            else:
                file_records = csv_reader.parse_file(file_path)
            print(
                f"[CONTACTS] '{os.path.basename(file_path)}' : "
                f"{len(file_records)} entrée(s) extraite(s)."
            )
            all_records.extend(file_records)
        return all_records

    def _run_deduplication_and_export(self, anonymized_count: int) -> None:
        """Dédoublonne et trie les contacts au format 'Coordonnée=Alias'."""
        deduplicator: ContactsDeduplicator = ContactsDeduplicator(config=self.config)
        _, dedup_count, dup_removed = deduplicator.process()
        print(
            f"[ANONYMISATION] {anonymized_count} entrée(s) anonymisée(s), "
            f"{dup_removed} doublon(s) supprimé(s)."
        )

        final_lines: List[str] = []
        if os.path.exists(self.config.deduplicated_output_file):
            with open(
                self.config.deduplicated_output_file,
                mode="r",
                encoding="utf-8",
            ) as f_dedup:
                final_lines = [ln for ln in f_dedup.readlines() if ln.strip()]
        final_lines.sort(key=lambda ln: ln.lower())
        SharedCoreUtils.atomic_write_text(
            self.config.inverted_output_file,
            "".join(final_lines),
            encoding="utf-8",
        )
        print(
            f"[CONTACTS FINAUX] {dedup_count} contact(s) enregistré(s) "
            f"(format Coordonnée=Alias) -> '{self.config.inverted_output_file}'."
        )

    def run_all(self) -> int:
        """Exécute la chaîne complète et retourne le nombre final de contacts."""
        start_time: float = time.perf_counter()
        csv_files: List[str] = self.config.get_csv_files()
        self._run_first_name_suggestions(csv_files)

        if not csv_files:
            print(
                f"[CONTACTS] Aucun fichier CSV/vCard trouvé dans "
                f"'{self.config.csv_directory}'."
            )
            return 0

        all_records: List[Tuple[str, str]] = self._parse_all_input_files(csv_files)
        writer: ContactsOutputWriter = ContactsOutputWriter(config=self.config)
        unique_count: int = writer.write(all_records)
        print(
            f"[INDEXATION] {unique_count} coordonnée(s) unique(s) "
            f"enregistrée(s) -> '{self.config.output_file}'."
        )

        anonymizer: ContactsAnonymizer = ContactsAnonymizer(config=self.config)
        anonymized_count: int = anonymizer.process()
        self._run_deduplication_and_export(anonymized_count)

        elapsed_str: str = SharedCoreUtils.format_duration(
            time.perf_counter() - start_time
        )
        print(f"[CONTACTS] Traitement terminé en {elapsed_str}.")
        return unique_count
