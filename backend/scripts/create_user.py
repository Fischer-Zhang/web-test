#!/usr/bin/env python3
"""Create or update an app_users login account.

There is no public registration endpoint on purpose (this is an internal
factory tool) -- the first admin account, and any account reset, goes
through this script instead.

Usage:
    python scripts/create_user.py --username alice --display-name "王小明" \\
        --role admin --password "a-strong-password"

    # update an existing user's role/password instead of creating a new one:
    python scripts/create_user.py --username alice --password "new-password" --update
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.app_user import AppUser, UserRole  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--username", required=True, help="登入帳號")
    parser.add_argument("--password", required=True, help="登入密碼（明文，只在這裡打一次，立刻雜湊存檔）")
    parser.add_argument("--display-name", help="顯示名稱，預設等於 --username")
    parser.add_argument("--role", choices=[r.value for r in UserRole], default=UserRole.viewer.value)
    parser.add_argument("--update", action="store_true", help="帳號已存在時更新它，而不是報錯")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        existing = db.scalar(select(AppUser).where(AppUser.username == args.username))
        if existing is not None and not args.update:
            print(f"帳號 {args.username!r} 已存在，加上 --update 才會更新它。", file=sys.stderr)
            raise SystemExit(1)

        password_hash = hash_password(args.password)
        if existing is not None:
            existing.password_hash = password_hash
            existing.display_name = args.display_name or existing.display_name
            existing.role = UserRole(args.role)
            existing.is_active = True
            db.commit()
            print(f"已更新帳號 {args.username!r}（角色：{args.role}）。")
        else:
            user = AppUser(
                username=args.username,
                password_hash=password_hash,
                display_name=args.display_name or args.username,
                role=UserRole(args.role),
                is_active=True,
            )
            db.add(user)
            db.commit()
            print(f"已建立帳號 {args.username!r}（角色：{args.role}）。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
