from __future__ import annotations

import argparse
import json
from pathlib import Path

from .db import connect
from .manifest import export_manifest
from .runner import run_discovery

def main() -> None:
    parser = argparse.ArgumentParser(description="Monthly GEHistoricalImagery pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    discover = sub.add_parser("discover", help="Run availability discovery for configured AOIs")
    discover.add_argument("--config", required=True)
    status = sub.add_parser("status", help="Show task counts")
    status.add_argument("--db", required=True)
    manifest = sub.add_parser("manifest", help="Export download-job manifest")
    manifest.add_argument("--db", required=True)
    manifest.add_argument("--output", required=True)
    args = parser.parse_args()

    if args.command == "discover":
        run_discovery(args.config)
    elif args.command == "status":
        with connect(args.db) as conn:
            for row in conn.execute("SELECT status, COUNT(*) AS count FROM download_jobs GROUP BY status"):
                print(f'{row["status"]}: {row["count"]}')
            for row in conn.execute("SELECT status, COUNT(*) AS count FROM discovery_runs GROUP BY status"):
                print(f'discovery_{row["status"]}: {row["count"]}')
    elif args.command == "manifest":
        count = export_manifest(args.db, args.output)
        print(f"Exported {count} rows to {args.output}")

if __name__ == "__main__":
    main()
