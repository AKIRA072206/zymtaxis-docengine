"""Administrative CLI: create users and reset passwords.

Usage:
    python -m docengine.cli create-user <usuario>
    python -m docengine.cli reset-password <usuario>
"""
from __future__ import annotations

import argparse
import getpass
import sys

from docengine.application.auth import AuthError, create_user, reset_password
from docengine.infrastructure.database import SessionLocal, init_db
from docengine.infrastructure.repositories import Repository


def _read_password(provided: str | None) -> str | None:
    if provided:
        return provided
    first = getpass.getpass("Contraseña: ")
    second = getpass.getpass("Repite contraseña: ")
    if first != second:
        print("Error: las contraseñas no coinciden.", file=sys.stderr)
        return None
    return first


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m docengine.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create-user", help="Crear un usuario interno")
    create.add_argument("username")
    create.add_argument("--password", help="Contraseña (omite para pedirla de forma interactiva)")

    reset = sub.add_parser("reset-password", help="Cambiar la contraseña de un usuario")
    reset.add_argument("username")
    reset.add_argument("--password", help="Contraseña (omite para pedirla de forma interactiva)")

    args = parser.parse_args(argv)
    password = _read_password(args.password)
    if password is None:
        return 2

    init_db()
    with SessionLocal() as session:
        repo = Repository(session)
        try:
            if args.command == "create-user":
                user = create_user(session, repo, args.username, password)
                print(f"Usuario creado: {user.username}")
            else:
                user = reset_password(session, repo, args.username, password)
                print(f"Contraseña actualizada: {user.username}")
        except AuthError as exc:
            session.rollback()
            print(f"Error: {exc}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
