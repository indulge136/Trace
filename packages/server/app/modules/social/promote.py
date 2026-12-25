"""Grant the admin role to an existing account on the local installation."""

from argparse import ArgumentParser

from sqlalchemy import select

from app.core import SessionLocal, User


def main():
    parser = ArgumentParser(description="将现有账号设为管理员")
    parser.add_argument("handle")
    args = parser.parse_args()
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).filter_by(handle=args.handle.strip().casefold(), status="active"))
        if not user:
            parser.error("找不到有效用户号")
        user.role = "admin"
        user.version += 1
    print("管理员权限已启用，请刷新页面。")


if __name__ == "__main__":
    main()
