"""Database migration runner for wheel-based deployment.

Uses alembic API directly to avoid alembic.ini path issues:
migrations live inside the installed HighwayView package, so
script_location is computed from the package path at runtime.

Usage (cwd must contain .env so settings can load):
    python -m HighwayView.migrate          # upgrade to head
    python -m HighwayView.migrate head     # explicit target
"""

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config


def main() -> int:
    """Run Alembic migrations."""
    pkg_dir = Path(__file__).resolve().parent
    migrations_dir = pkg_dir / "db" / "migrations"

    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("prepend_sys_path", str(Path.cwd()))
    cfg.set_main_option("output_encoding", "utf-8")

    target = sys.argv[1] if len(sys.argv) > 1 else "head"
    command.upgrade(cfg, target)
    print(f"[OK] Alembic upgrade -> {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
