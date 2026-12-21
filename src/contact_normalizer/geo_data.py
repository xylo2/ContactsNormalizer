# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Module geo_data.py."""

import re
import unicodedata
from typing import Set, Tuple
from contact_normalizer.geo_catalog_data import (
    DEPARTMENTS,
    MAJOR_CITIES,
    REGIONS,
)


class FrenchGeoCatalog:
    """
    Référentiel des départements français, régions et grandes villes de France,
    permettant de filtrer les mentions géographiques lors de l'anonymisation.
    """

    DEPARTMENTS: Tuple[str, ...] = DEPARTMENTS
    REGIONS: Tuple[str, ...] = REGIONS
    MAJOR_CITIES: Tuple[str, ...] = MAJOR_CITIES

    @staticmethod
    def normalize_geo_token(text: str) -> str:
        """
        Normalise un nom géographique (minuscules, sans accents, espaces, tirets
        ni apostrophes droites ou courbes) afin d'uniformiser les comparaisons.
        """
        nfkd: str = unicodedata.normalize("NFKD", text.strip().lower())
        without_accents: str = "".join(c for c in nfkd if not unicodedata.combining(c))
        return re.sub(r"[\s\-'\u2019]", "", without_accents)

    @classmethod
    def build_normalized_set(cls, extra_locations: Set[str]) -> Set[str]:
        """
        Construit l'ensemble complet des noms géographiques normalisés
        (départements, régions, grandes villes et communes supplémentaires).
        """
        all_raw: Set[str] = (
            set(cls.DEPARTMENTS)
            | set(cls.REGIONS)
            | set(cls.MAJOR_CITIES)
            | set(extra_locations)
        )
        return {cls.normalize_geo_token(item) for item in all_raw if item.strip()}
