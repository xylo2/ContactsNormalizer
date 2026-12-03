# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module pipeline_runner.py."""

import os
import time
from typing import List, Tuple
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.anonymizer import ContactsAnonymizer
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.deduplicator import ContactsDeduplicator
from contact_normalizer.first_name_suggester import MissingFirstNamesSuggester
from contact_normalizer.output_writer import ContactsOutputWriter
from contact_normalizer.vcard_reader import VCardContactsReader


class ContactsPipelineRunner:
    """
    Ordonnance l'exécution séquentielle des étapes de traitement des contacts :
    1. Extraction et indexation depuis les fichiers CSV et vCard (.vcf).
    2. Anonymisation des noms de famille et résolution des homonymes.
    3. Dédoublonnage et écriture directe au format unifié Identifiant_Brut = Alias.
    4. Génération d'un fichier de suggestions pour les prénoms absents de prenoms.txt.
    """

    def __init__(self, config: ContactsConfig) -> None:
        """Initialise l'orchestrateur avec la configuration active."""
        self.config: ContactsConfig = config

    def _run_extraction(self) -> Tuple[int, List[str]]:
        """Extrait et filtre les entrées CSV/vCard en ignorant excluded_contacts_file."""
        print("=== [1/3] EXTRACTION DES CONTACTS (CSV & vCard .vcf) ===")
        contact_files: List[str] = self.config.get_csv_files()
        if not contact_files:
            print(
                f"[INFO] Aucun carnet CSV ou vCard (.vcf) dans '{self.config.csv_directory}' : étape CSV ignorée.\n"
            )
            return 0, []

        csv_reader: GoogleContactsReader = GoogleContactsReader(config=self.config)
        vcf_reader: VCardContactsReader = VCardContactsReader(config=self.config)
        writer: ContactsOutputWriter = ContactsOutputWriter(config=self.config)

        all_entries: List[Tuple[str, str]] = []
        excluded_count: int = 0
        for file_path in contact_files:
            if file_path.lower().endswith(".vcf"):
                raw_entries = vcf_reader.parse_file(file_path=file_path)
            else:
                raw_entries = csv_reader.parse_file(file_path=file_path)
            for coord, identity in raw_entries:
                if self.config.is_contact_excluded(coord, identity):
                    excluded_count += 1
                    continue
                all_entries.append((coord, identity))

        writer.write_entries(entries=all_entries)
        excl_msg: str = f" ({excluded_count} exclu(s))" if excluded_count > 0 else ""
        print(
            f"[OK] {len(all_entries)} correspondance(s) extraite(s){excl_msg} depuis "
            f"{len(contact_files)} fichier(s) -> '{self.config.output_file}'.\n"
        )
        return len(all_entries), contact_files
    def _run_anonymization(self) -> int:
        """Exécute l'anonymisation des noms de famille et l'export des noms uniques."""
        print("=== [2/3] ANONYMISATION DES CONTACTS ===")
        anonymizer: ContactsAnonymizer = ContactsAnonymizer(config=self.config)
        count: int = anonymizer.process()
        print(f"[OK] {count} ligne(s) anonymisée(s) -> '{self.config.anonymized_output_file}'.\n")
        return count

    def _run_deduplication_and_export(self) -> Tuple[int, int, int]:
        """Exécute le dédoublonnage et écrit le fichier unifié trié."""
        print("=== [3/3] DÉDOUBLONNAGE ET EXPORT UNIFIÉ ===")
        deduplicator: ContactsDeduplicator = ContactsDeduplicator(config=self.config)
        read_count, written_count, merged_count = deduplicator.process()
        reduced_count: int = read_count - written_count

        if os.path.exists(self.config.deduplicated_output_file):
            with open(self.config.deduplicated_output_file, mode="r", encoding="utf-8") as f_in:
                lines: List[str] = [line.rstrip("\r\n") for line in f_in if line.strip()]
            lines.sort(key=lambda ln: ln.split(self.config.separator, 1)[0].lower())
            content: str = "\n".join(lines) + ("\n" if lines else "")
            SharedCoreUtils.atomic_write_text(
                target_path=self.config.inverted_output_file, content=content, encoding="utf-8"
            )

        print(
            f"[OK] {read_count} ligne(s) -> {written_count} ligne(s) unifiée(s) "
            f"({reduced_count} doublon(s) réduit(s), {merged_count} clé(s) fusionnée(s)) "
            f"-> '{self.config.inverted_output_file}'.\n"
        )
        return read_count, written_count, merged_count

    def _run_first_name_suggestions(self, contact_files: List[str]) -> int:
        """Génère le fichier des prénoms inédits absents de prenoms.txt."""
        if not contact_files:
            return 0
        suggester: MissingFirstNamesSuggester = MissingFirstNamesSuggester(config=self.config)
        suggested_count: int = suggester.generate_suggestions_file(csv_files=contact_files)
        if suggested_count > 0:
            print(
                f"[SUGGESTIONS PRÉNOMS] {suggested_count} prénom(s) absent(s) de '{self.config.first_names_file}' "
                f"enregistré(s) dans '{self.config.suggested_first_names_file}'.\n"
            )
        return suggested_count

    def run_all(self) -> int:
        """Exécute séquentiellement toutes les étapes du pipeline contacts."""
        start_time: float = time.perf_counter()
        extracted_count, contact_files = self._run_extraction()
        if extracted_count == 0:
            elapsed_empty: str = SharedCoreUtils.format_duration(time.perf_counter() - start_time)
            print(f"Pipeline complet terminé avec succès en {elapsed_empty}.")
            return 0

        self._run_anonymization()
        self._run_deduplication_and_export()
        self._run_first_name_suggestions(contact_files=contact_files)

        elapsed: str = SharedCoreUtils.format_duration(time.perf_counter() - start_time)
        print(f"Pipeline complet terminé avec succès en {elapsed}.")
        return 0
