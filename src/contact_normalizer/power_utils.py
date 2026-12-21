# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A

"""Module power_utils.py."""

import os
import subprocess
from typing import Any, Optional


class SystemSleepController:
    """
    Gère l'inhibition temporaire de la mise en veille système (Windows / Linux)
    pendant les traitements longs en arrière-plan.
    """

    _sleep_process: Optional[subprocess.Popen[Any]] = None

    @classmethod
    def prevent_sleep(cls, enable: bool) -> None:
        """Empêche ou réautorise la mise en veille OS (Windows / Linux)."""
        if os.name == "nt":
            try:
                import ctypes

                flags: int = 0x80000001 if enable else 0x80000000
                ctypes.windll.kernel32.SetThreadExecutionState(flags)
            except Exception:
                pass
            return

        if enable:
            if cls._sleep_process is None:
                try:
                    cls._sleep_process = subprocess.Popen(
                        [
                            "systemd-inhibit",
                            "--what=idle:sleep",
                            "--who=contact_normalizer",
                            "--why=Normalisation de contacts en cours",
                            "--mode=block",
                            "sleep",
                            "infinity",
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except Exception:
                    cls._sleep_process = None
        elif cls._sleep_process is not None:
            try:
                cls._sleep_process.terminate()
                cls._sleep_process.wait(timeout=2)
            except Exception:
                pass
            cls._sleep_process = None
