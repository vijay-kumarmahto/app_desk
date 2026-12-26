"""Shared startup for the installed launcher and python -m appdesk."""

import argparse


def main() -> int:
    parser = argparse.ArgumentParser(prog="appdesk")
    parser.add_argument("--smoke-test", action="store_true", help="check startup and exit")
    args = parser.parse_args()
    if args.smoke_test:
        print("AppDesk startup OK")
    else:
        print("AppDesk UI is unavailable in this development build.")
    return 0
