"""Admin commands: python -m app.cli --help"""
import argparse
import getpass
import os
from pathlib import Path

from .config import get_settings
from .db import init_db, make_pool
from .providers import make_provider
from .service import DuplicateDocument, KnowledgeService
from .users import create_user

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_docs"
SAMPLE_ACCESS = {
    "employee_handbook.txt": ["general"],
    "leave_policy.docx": ["general"],
    "it_security_sop.pdf": ["engineering"],
    "finance_report_fy2026.txt": ["finance"],
}
DEMO_USERS = [
    ("admin", "admin", []),
    ("asha", "employee", ["hr"]),
    ("ravi", "employee", ["engineering"]),
    ("meera", "employee", ["finance"]),
]


def main():
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("create-user")
    add.add_argument("username")
    add.add_argument("--role", default="employee", choices=["admin", "employee"])
    add.add_argument("--departments", default="")
    ing = sub.add_parser("ingest")
    ing.add_argument("files", nargs="+", type=Path)
    ing.add_argument("--departments", required=True)
    sub.add_parser("seed-demo", help="Demo users and sample documents (not for production)")
    args = parser.parse_args()

    settings = get_settings()
    init_db(settings.database_url, settings.embedding_dim)
    pool = make_pool(settings.database_url)
    try:
        if args.command == "create-user":
            password = getpass.getpass("Password: ")
            ok = create_user(pool, args.username, password, args.role,
                             args.departments.split(","))
            print("Created" if ok else "Username already exists")
            return

        service = KnowledgeService(pool, make_provider(settings), settings)
        if args.command == "ingest":
            jobs = [(f, args.departments.split(",")) for f in args.files]
        else:
            password = os.environ.get("DEMO_PASSWORD") or getpass.getpass(
                "Password for the demo users (8+ characters): ")
            for name, role, departments in DEMO_USERS:
                created = create_user(pool, name, password, role, departments)
                print(f"user {name}: {'created' if created else 'already exists'}")
            jobs = [(SAMPLE_DIR / n, d) for n, d in SAMPLE_ACCESS.items()]

        for path, departments in jobs:
            try:
                info = service.ingest(path.name, path.read_bytes(), departments, "cli")
                print(f"{path.name}: {info['chunks']} chunks")
            except DuplicateDocument:
                print(f"{path.name}: already indexed")
    finally:
        pool.close()


if __name__ == "__main__":
    main()
