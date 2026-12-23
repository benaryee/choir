"""Things only someone with access to the server may do.

    python -m app.manage admin 0244123456            make that person an admin
    python -m app.manage admin 0244123456 --remove   make them an ordinary member again
    python -m app.manage people                      list the accounts
    python -m app.manage notes                       give older songs the notes the trial player needs

There is no way to become an admin from the app itself: the first admin is
made here, after signing up like anyone else.
"""
from __future__ import annotations

import argparse
import sys

from . import accounts, db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.manage", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("admin", help="make someone an admin (or stop them being one)")
    admin.add_argument("phone")
    admin.add_argument("--remove", action="store_true")
    commands.add_parser("people", help="list the accounts")
    commands.add_parser("notes", help="give songs made before the trial player their notes")
    args = parser.parse_args(argv)

    if args.command == "notes":
        from .jobs import get_job_store
        from .pipeline.runner import publish_notes

        done = skipped = 0
        for job in get_job_store().list_jobs():
            if job.result.notes_url:
                continue
            try:
                written = publish_notes(job.id)
            except Exception as exc:  # noqa: BLE001 - one song must not stop the rest
                print(f"{job.id}: {exc}", file=sys.stderr)
                written = False
            done += written
            skipped += not written
        print(f"Notes written for {done} song(s); {skipped} left as they were.")
        return 0

    if args.command == "people":
        with db.reading() as conn:
            for row in conn.execute("SELECT * FROM users ORDER BY created_at"):
                user = accounts.user_from_row(row)
                role = "admin" if user.is_admin else "member"
                print(f"{user.phone}  {role:6}  {'' if user.is_active else '(off) '}{user.name}")
        return 0

    try:
        user = accounts.find_user(args.phone)
    except accounts.AccountError as exc:
        print(exc, file=sys.stderr)
        return 1
    if user is None:
        print("No account has that phone number. Sign up in the app first.", file=sys.stderr)
        return 1
    accounts.set_admin(user.id, not args.remove)
    print(f"{user.name} is {'no longer' if args.remove else 'now'} an admin.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
