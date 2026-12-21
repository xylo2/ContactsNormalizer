# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module core_utils.py."""

import os
import re
import tempfile
import time
import unicodedata
from typing import Set
from contact_normalizer.power_utils import SystemSleepController


class SharedCoreUtils:
    """
    Fournit les primitives partagées (normalisation d'identifiants et de texte,
    résolution de chemins, chargement de lexiques et écriture atomique).
    """

    @staticmethod
    def prevent_sleep(enable: bool) -> None:
        """Délègue l'inhibition de mise en veille OS à SystemSleepController."""
        SystemSleepController.prevent_sleep(enable)

    @staticmethod
    def resolve_config_path(raw_path: str, base_dir: str) -> str:
        """Résout un chemin absolu ou relatif par rapport à base_dir."""
        cleaned: str = raw_path.strip()
        if os.path.isabs(cleaned):
            return os.path.normpath(cleaned)
        return os.path.normpath(os.path.join(base_dir, cleaned))

    @staticmethod
    def normalize_phone_identifier(raw_text: str) -> str:
        """Normalise un téléphone français (+33 / 0033 -> 0)."""
        digits: str = re.sub(r"[\s.\-()]+", "", raw_text.strip())
        if re.match(r"^(?:\+33|0033)[1-9]\d{8}$", digits):
            return "0" + digits[-9:]
        if re.match(r"^0[1-9]\d{8}$", digits):
            return digits
        return ""

    @classmethod
    def normalize_fr_phone(cls, raw_text: str) -> str:
        """Alias rétrocompatible vers normalize_phone_identifier."""
        return cls.normalize_phone_identifier(raw_text)

    @staticmethod
    def normalize_email_alias(email: str, lowercase: bool = True) -> str:
        """Supprime l'extension d'alias '+...' dans une adresse e-mail."""
        cleaned: str = email.strip()
        if lowercase:
            cleaned = cleaned.lower()
        if "@" not in cleaned:
            return cleaned
        local_part, domain_part = cleaned.rsplit("@", 1)
        if "+" in local_part:
            local_part = local_part.split("+", 1)[0]
        return f"{local_part}@{domain_part}"

    @classmethod
    def normalize_identifier(cls, raw_text: str) -> str:
        """Normalise un identifiant (e-mail en minuscules ou téléphone FR)."""
        cleaned: str = raw_text.strip()
        if not cleaned:
            return ""
        if "@" in cleaned:
            return cls.normalize_email_alias(cleaned, lowercase=True)
        phone_norm: str = cls.normalize_phone_identifier(cleaned)
        return phone_norm if phone_norm else cleaned.lower()

    @staticmethod
    def normalize_compact_text(text: str) -> str:
        """Supprime les accents, espaces superflus et met en minuscules."""
        nfkd: str = unicodedata.normalize("NFKD", text.strip().lower())
        without_accents: str = "".join(
            ch for ch in nfkd if not unicodedata.combining(ch)
        )
        return re.sub(r"\s+", " ", without_accents).strip()

    @staticmethod
    def normalize_token(text: str) -> str:
        """Normalise un mot-clé ou prénom (minuscules, sans accents)."""
        nfkd: str = unicodedata.normalize("NFKD", text.strip().lower())
        return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).strip()

    @staticmethod
    def normalize_word(word: str) -> str:
        """Normalise un mot ou nom de famille (minuscules, sans accents)."""
        nfkd: str = unicodedata.normalize("NFKD", word.strip().lower())
        without_accents: str = "".join(
            ch for ch in nfkd if not unicodedata.combining(ch)
        )
        return re.sub(r"[^a-z0-9'\-]", "", without_accents)

    @staticmethod
    def load_words_set(file_path: str) -> Set[str]:
        """Charge un lexique texte normalisé (commentaires # ignorés)."""
        words: Set[str] = set()
        if not file_path or not os.path.exists(file_path):
            return words
        with open(file_path, mode="r", encoding="utf-8") as f:
            for raw_line in f:
                line: str = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                norm: str = SharedCoreUtils.normalize_word(line)
                if norm:
                    words.add(norm)
        return words

    @classmethod
    def load_first_names_set(cls, file_path: str) -> Set[str]:
        """Charge l'ensemble normalisé des prénoms depuis un fichier texte."""
        return cls.load_words_set(file_path)

    @staticmethod
    def load_locations_set(file_path: str) -> Set[str]:
        """Charge la liste des lieux géographiques à masquer."""
        locations: Set[str] = set()
        if not file_path or not os.path.exists(file_path):
            return locations
        with open(file_path, mode="r", encoding="utf-8") as f:
            for raw_line in f:
                line: str = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                locations.add(line.lower())
        return locations

    @staticmethod
    def format_duration(seconds: float) -> str:
        """Formate une durée en secondes sous forme lisible."""
        if seconds < 60:
            return f"{seconds:.1f}s"
        total_sec: int = int(round(seconds))
        hours, rem = divmod(total_sec, 3600)
        minutes, secs = divmod(rem, 60)
        if hours > 0:
            return f"{hours} h {minutes:02d} min {secs}s"
        return f"{minutes} min {secs}s"

    @staticmethod
    def atomic_write_text(
        target_path: str, content: str, encoding: str = "utf-8"
    ) -> None:
        """Écrit un fichier texte de façon atomique via fichier temporaire."""
        parent_dir: str = os.path.dirname(os.path.abspath(target_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(
            dir=parent_dir or None, prefix=".tmp_", suffix=".txt"
        )
        try:
            with os.fdopen(fd, mode="w", encoding=encoding, newline="") as tmp_f:
                tmp_f.write(content)
            for attempt in range(5):
                try:
                    os.replace(temp_path, target_path)
                    return
                except PermissionError:
                    if attempt == 4:
                        with open(
                            target_path, mode="w", encoding=encoding, newline=""
                        ) as fallback_f:
                            fallback_f.write(content)
                        os.remove(temp_path)
                        return
                    time.sleep(0.1 * (attempt + 1))
        except Exception:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
            raise
