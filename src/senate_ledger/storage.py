import os
from pathlib import Path

from senate_ledger.domain import SenateLedger


DEFAULT_DATABASE = Path(os.environ.get("SENATE_LEDGER_DB", "senate-ledger.sqlite"))


def open_ledger(database: Path = DEFAULT_DATABASE) -> SenateLedger:
    """Opens the ledger using persistent SQLite storage."""
    return SenateLedger(
        env={
            "PERSISTENCE_MODULE": "eventsourcing.sqlite",
            "SQLITE_DBNAME": str(database),
        }
    )
