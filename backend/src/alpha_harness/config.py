"""Where the app keeps its files, and the addresses it answers to.

**BRAIN credentials** are typed into the sign-in screen and sealed in the local vault. The
one exception is an explicit opt-in: with ``ALPHA_HARNESS_CREDENTIALS=env`` the app signs in
with ``BRAIN_EMAIL`` and ``BRAIN_PASSWORD`` from its own environment and never writes the
password anywhere. Without that variable nothing is read from the environment, so a
checked-out repository cannot sign in as its owner by accident.
"""

import os
from dataclasses import dataclass
from pathlib import Path

ALLOWED_ORIGINS = frozenset({"http://localhost:5173", "http://127.0.0.1:5173"})

CREDENTIALS_VARIABLE = "ALPHA_HARNESS_CREDENTIALS"


def environment_credential() -> tuple[str, str] | None:
    """``(email, password)`` from the environment, only when ``ALPHA_HARNESS_CREDENTIALS=env``."""
    if os.environ.get(CREDENTIALS_VARIABLE, "").strip().lower() != "env":
        return None
    email = os.environ.get("BRAIN_EMAIL", "").strip()
    password = os.environ.get("BRAIN_PASSWORD", "")
    return (email, password) if email and password else None


DATA_DIR = Path.home().joinpath(".alpha-harness").resolve()
PRIVATE_DIR_MODE = 0o777 if os.name == "nt" else 0o700


@dataclass(frozen=True, slots=True)
class Settings:
    """Where local state lives."""

    data_dir: Path = DATA_DIR

    @property
    def sqlite_path(self) -> Path:
        """Operational state: credentials, sessions, simulation records, templates."""
        return self.data_dir / "harness.db"

    @property
    def duckdb_path(self) -> Path:
        """Analytical store: the data-field catalog."""
        return self.data_dir / "catalog.duckdb"

    @property
    def key_path(self) -> Path:
        """AES-GCM master key. Created 0600 on first run."""
        return self.data_dir / "key"

    def ensure_data_dir(self) -> None:
        self.data_dir.mkdir(mode=PRIVATE_DIR_MODE, parents=True, exist_ok=True)
