"""Shared startup for the installed launcher and python -m appdesk."""

import argparse
import os


def main() -> int:
    parser = argparse.ArgumentParser(prog="appdesk")
    parser.add_argument("--smoke-test", action="store_true", help="check startup and exit")
    args = parser.parse_args()
    if args.smoke_test:
        print("AppDesk startup OK")
        return 0

    if os.geteuid() == 0:
        parser.error("Run AppDesk as a regular user.")

    from .infrastructure.persistence.preferences import Preferences
    from .presentation.main_window import run

    return run(Preferences(), inventory=None)
