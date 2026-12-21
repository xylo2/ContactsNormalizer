# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Point d'entrée public de la librairie ContactsNormalizer."""

from contact_normalizer.catalog_parser import (
    CONTACT_HEADER_HINTS,
    build_person_initial_alias,
    is_phone_or_email_col,
    parse_catalog_file_to_mapping,
    record_mapping_entry,
)
from contact_normalizer.clean_exporter import CleanContactsExporter
from contact_normalizer.config_manager import ContactsConfig
from contact_normalizer.contact_grouping_service import ContactGroupingService
from contact_normalizer.core_utils import SharedCoreUtils
from contact_normalizer.csv_reader import GoogleContactsReader
from contact_normalizer.discovered_contacts_builder import (
    DiscoveredEmailContactsBuilder,
)
from contact_normalizer.pipeline_runner import ContactsPipelineRunner
from contact_normalizer.vcard_reader import VCardContactsReader

__version__: str = "0.1.0"
__all__ = [
    "CONTACT_HEADER_HINTS",
    "CleanContactsExporter",
    "ContactGroupingService",
    "ContactsConfig",
    "ContactsPipelineRunner",
    "DiscoveredEmailContactsBuilder",
    "GoogleContactsReader",
    "SharedCoreUtils",
    "VCardContactsReader",
    "__version__",
    "build_person_initial_alias",
    "is_phone_or_email_col",
    "parse_catalog_file_to_mapping",
    "record_mapping_entry",
]
