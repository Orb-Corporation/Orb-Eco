"""Administration commands: python -m eco.cli promote <username>"""
from __future__ import annotations

import sys

from sqlalchemy import select

from eco.db import get_sessionmaker
from eco.models import User


def promote(username: str) -> int:
    with get_sessionmaker()() as db:
        user = db.scalar(select(User).where(User.username == username.lower()))
        if user is None:
            print(f"No user named '{username}'.", file=sys.stderr)
            return 1
        user.is_admin = True
        db.commit()
        print(f"{user.username} is now an administrator.")
        return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "promote":
        raise SystemExit(promote(sys.argv[2]))
    print("Usage: python -m eco.cli promote <username>", file=sys.stderr)
    raise SystemExit(2)
