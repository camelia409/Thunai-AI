"""Record patient decisions for the local, synthetic legacy-delivery simulation."""

import argparse
import sqlite3
from contextlib import closing
from getpass import getpass
from pathlib import Path

from app.core.auth.tokens import DEMO_ENVS, verify_token
from app.core.config import get_settings, load_env_file, support_db_path
from app.core.contracts.schemas import Role
from app.core.errors import ApiError
from app.modules.support.repository import SupportRepository
from app.modules.support.service import SupportService


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Approve, check in, or revoke as the patient. This records simulation decisions only.",
    )
    parser.add_argument("action", choices=("approve", "check-in", "revoke"))
    parser.add_argument("legacy_id", help="ID of your sealed legacy message")
    args = parser.parse_args(argv)

    if load_env_file():
        get_settings.cache_clear()
    if get_settings().env not in DEMO_ENVS:
        parser.error("This command is for local synthetic demo environments.")
    path = support_db_path()
    if path == ":memory:" or not Path(path).is_file():
        parser.error("Use the same existing SQLite file as the backend with THUNAI_SQLITE_PATH.")

    try:
        caller = verify_token(getpass("Patient demo token: ").strip())
        if caller.role != Role.patient:
            raise ApiError("FORBIDDEN")
        repository = SupportRepository(path)
        with closing(repository.db):
            support = SupportService(repository)
            if args.action == "check-in":
                support.record_legacy_simulation_check_in(caller, args.legacy_id)
            else:
                support.set_legacy_simulation_consent(caller, args.legacy_id, args.action == "approve")
    except ApiError as error:
        parser.error(error.code)
    except sqlite3.Error:
        parser.error("The support database is unavailable. Try again.")
    print({
        "approve": "Patient approval recorded for trusted-contact confirmation.",
        "check-in": "Patient check-in recorded.",
        "revoke": "Patient approval revoked.",
    }[args.action])


if __name__ == "__main__":
    main()
