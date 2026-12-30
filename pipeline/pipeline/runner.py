from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .db import connect

def build_availability_args(config: dict[str, Any], area: dict[str, Any],
                            provider: str, output_file: Path) -> list[str]:
    command = [config["availability_command"], "availability",
               "--min-date", config["min_date"],
               "--max-date", config["max_date"],
               "--zoom", str(config.get("zoom", 16)),
               "--concurrent-download", str(config.get("concurrent_download", 2)),
               "--output", str(output_file),
               "--quiet"]
    if provider.lower() == "wayback":
        command += ["--provider", "Wayback"]
    else:
        command += ["--provider", "Keyhole"]
    command += ["--lower-left", area["lower_left"],
                "--upper-right", area["upper_right"]]
    return command

def run_discovery(config_path: str) -> None:
    config_file = Path(config_path).resolve()
    config = json.loads(config_file.read_text(encoding="utf-8"))
    base = config_file.parent
    output_dir = (base / config.get("output_dir", "data/discovery")).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    db_path = (base / config.get("database", "data/pipeline.sqlite")).resolve()

    with connect(db_path) as conn:
        for area in config["areas"]:
            for provider in config.get("providers", ["Keyhole", "Wayback"]):
                output = output_dir / f'{area["id"]}-{provider.lower()}-{config["min_date"].replace("/", "")}-{config["max_date"].replace("/", "")}.geojson'
                cmd = build_availability_args(config, area, provider, output)
                run = conn.execute(
                    """INSERT OR IGNORE INTO discovery_runs
                    (area_id, area_name, provider, min_date, max_date, geojson_path, status)
                    VALUES (?, ?, ?, ?, ?, ?, 'pending')""",
                    (area["id"], area["name"], provider, config["min_date"],
                     config["max_date"], str(output)),
                )
                existing = conn.execute(
                    "SELECT status FROM discovery_runs WHERE area_id=? AND provider=? AND min_date=? AND max_date=?",
                    (area["id"], provider, config["min_date"], config["max_date"]),
                ).fetchone()
                if existing and existing["status"] == "completed" and output.exists():
                    print(f"Already discovered: {area['name']} / {provider}")
                    continue
                conn.execute(
                    "UPDATE discovery_runs SET status='running', error=NULL WHERE area_id=? AND provider=? AND min_date=? AND max_date=?",
                    (area["id"], provider, config["min_date"], config["max_date"]),
                )
                conn.commit()
                try:
                    subprocess.run(cmd, check=True)
                    conn.execute(
                        "UPDATE discovery_runs SET status='completed' WHERE area_id=? AND provider=? AND min_date=? AND max_date=?",
                        (area["id"], provider, config["min_date"], config["max_date"]),
                    )
                    conn.commit()
                    print(f"Discovered: {area['name']} / {provider} -> {output}")
                except (OSError, subprocess.CalledProcessError) as exc:
                    conn.execute(
                        "UPDATE discovery_runs SET status='failed', error=? WHERE area_id=? AND provider=? AND min_date=? AND max_date=?",
                        (str(exc)[:4000], area["id"], provider, config["min_date"], config["max_date"]),
                    )
                    conn.commit()
                    print(f"ERROR: {area['name']} / {provider}: {exc}")
