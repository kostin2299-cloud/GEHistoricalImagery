from __future__ import annotations

import json
import subprocess
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .db import connect, enqueue_job, claim_jobs, finish_job, fail_job, recover_stale_jobs

def _provider_value(provider: str) -> str:
    normalized = provider.strip().lower()
    if normalized in {"tm", "keyhole", "google", "google-earth"}:
        return "TM"
    if normalized in {"wayback", "esri"}:
        return "Wayback"
    raise ValueError(f"Unsupported provider: {provider}")

def _append_aoi_args(command: list[str], area: dict[str, Any]) -> None:
    if area.get("region_file"):
        command.extend(["--region-file", str(area["region_file"])])
    elif area.get("lower_left") and area.get("upper_right"):
        command.extend(["--lower-left", area["lower_left"],
                        "--upper-right", area["upper_right"]])
    else:
        raise ValueError(f"AOI {area.get('id', '<unknown>')} needs region_file or both rectangle corners")

def build_availability_args(config: dict[str, Any], area: dict[str, Any],
                            provider: str, output_file: Path) -> list[str]:
    command = [
        config["availability_command"], "availability",
        "--min-date", config["min_date"],
        "--max-date", config["max_date"],
        "--zoom", str(config.get("zoom", 16)),
        "--parallel", str(config.get("parallel", 2)),
        "--provider", _provider_value(provider),
        "--output", str(output_file),
        "-q",
    ]
    _append_aoi_args(command, area)
    return command

def _parse_imagery_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            return date(int(value[0]), int(value[1]), int(value[2])).strftime("%Y/%m/%d")
        except (ValueError, TypeError):
            return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt).strftime("%Y/%m/%d")
        except ValueError:
            continue
    return None

def enqueue_geojson_dates(conn, geojson_path: Path, area: dict[str, Any], provider: str) -> int:
    if not geojson_path.exists():
        return 0
    data = json.loads(geojson_path.read_text(encoding="utf-8"))
    features = data.get("features", [])
    dates: set[str] = set()
    for feature in features:
        props = feature.get("properties") or {}
        imagery_date = _parse_imagery_date(props.get("image_date"))
        if imagery_date:
            dates.add(imagery_date)

    for imagery_date in sorted(dates):
        payload = {
            "area": area,
            "provider": _provider_value(provider),
            "imagery_date": imagery_date,
        }
        enqueue_job(
            conn, area_id=area["id"], area_name=area["name"],
            provider=_provider_value(provider), imagery_date=imagery_date,
            region_key=f"{area['id']}:{imagery_date}",
            payload_json=json.dumps(payload, separators=(",", ":")),
        )
    conn.commit()
    return len(dates)

def run_discovery(config_path: str) -> None:
    config_file = Path(config_path).resolve()
    config = json.loads(config_file.read_text(encoding="utf-8"))
    base = config_file.parent
    output_dir = (base / config.get("output_dir", "data/discovery")).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    db_path = (base / config.get("database", "data/pipeline.sqlite")).resolve()

    with connect(db_path) as conn:
        for area in config["areas"]:
            for provider in config.get("providers", ["TM", "Wayback"]):
                provider_value = _provider_value(provider)
                output = output_dir / (
                    f"{area['id']}-{provider_value.lower()}-"
                    f"{config['min_date'].replace('/', '')}-"
                    f"{config['max_date'].replace('/', '')}.geojson"
                )
                command = build_availability_args(config, area, provider_value, output)
                params = (area["id"], provider_value, config["min_date"], config["max_date"])
                conn.execute(
                    """INSERT OR IGNORE INTO discovery_runs
                    (area_id, area_name, provider, min_date, max_date, geojson_path, status)
                    VALUES (?, ?, ?, ?, ?, ?, 'pending')""",
                    (area["id"], area["name"], provider_value, config["min_date"],
                     config["max_date"], str(output)),
                )
                existing = conn.execute(
                    """SELECT status FROM discovery_runs
                    WHERE area_id=? AND provider=? AND min_date=? AND max_date=?""", params
                ).fetchone()
                if existing and existing["status"] == "completed" and output.exists():
                    count = enqueue_geojson_dates(conn, output, area, provider_value)
                    print(f"Already discovered: {area['name']} / {provider_value}; {count} date(s)")
                    continue

                conn.execute(
                    """UPDATE discovery_runs SET status='running', error=NULL
                    WHERE area_id=? AND provider=? AND min_date=? AND max_date=?""", params
                )
                conn.commit()
                try:
                    subprocess.run(command, check=True)
                    count = enqueue_geojson_dates(conn, output, area, provider_value)
                    conn.execute(
                        """UPDATE discovery_runs SET status='completed', error=NULL
                        WHERE area_id=? AND provider=? AND min_date=? AND max_date=?""", params
                    )
                    conn.commit()
                    print(f"Discovered: {area['name']} / {provider_value}; {count} date(s)")
                except (OSError, subprocess.CalledProcessError, ValueError, json.JSONDecodeError) as exc:
                    conn.execute(
                        """UPDATE discovery_runs SET status='failed', error=?
                        WHERE area_id=? AND provider=? AND min_date=? AND max_date=?""",
                        (str(exc)[:4000], *params),
                    )
                    conn.commit()
                    print(f"ERROR: {area['name']} / {provider_value}: {exc}")

def build_dump_args(config: dict[str, Any], payload: dict[str, Any],
                    output_dir: Path, dump_db: Path) -> list[str]:
    command = [
        config["dump_command"], "dump",
        "--date", payload["imagery_date"],
        "--date-match", "Exact",
        "--zoom", str(config.get("zoom", 16)),
        "--parallel", str(config.get("parallel", 2)),
        "--provider", _provider_value(payload["provider"]),
        "--output", str(output_dir),
        "--dump-db", str(dump_db),
        "-q",
    ]
    _append_aoi_args(command, payload["area"])
    return command

def run_downloads(config_path: str, max_jobs: int | None = None) -> None:
    config_file = Path(config_path).resolve()
    config = json.loads(config_file.read_text(encoding="utf-8"))
    base = config_file.parent
    db_path = (base / config.get("database", "data/pipeline.sqlite")).resolve()
    download_root = (base / config.get("download_dir", "data/downloads")).resolve()
    dump_db_root = (base / config.get("dump_db_dir", "data/dump-databases")).resolve()
    download_root.mkdir(parents=True, exist_ok=True)
    dump_db_root.mkdir(parents=True, exist_ok=True)
    processed = 0

    with connect(db_path) as conn:
        recovered = recover_stale_jobs(conn)
        if recovered:
            print(f"Recovered {recovered} interrupted job(s)")
        while max_jobs is None or processed < max_jobs:
            jobs = claim_jobs(conn, 1)
            if not jobs:
                break
            job = jobs[0]
            payload = json.loads(job["payload_json"])
            safe_date = payload["imagery_date"].replace("/", "-")
            job_dir = download_root / job["provider"].lower() / job["area_id"] / safe_date
            job_dir.mkdir(parents=True, exist_ok=True)
            dump_db = dump_db_root / f"job-{job['id']}.sqlite"
            command = build_dump_args(config, payload, job_dir, dump_db)
            try:
                subprocess.run(command, check=True)
                finish_job(conn, job["id"], str(job_dir))
                print(f"Downloaded job {job['id']} to {job_dir}")
            except (OSError, subprocess.CalledProcessError, ValueError) as exc:
                fail_job(conn, job["id"], str(exc), config.get("max_attempts", 5))
                print(f"ERROR downloading job {job['id']}: {exc}")
            processed += 1
