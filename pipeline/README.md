# US Historical Imagery Pipeline

A small orchestration layer around the GEHistoricalImagery .NET CLI. It runs monthly availability discovery, creates idempotent exact-date download jobs in SQLite, retries failures, and exports a CSV manifest.

## Requirements

- Python 3.11+
- A working build of GEHistoricalImagery (the .NET CLI)
- Optional S3 upload dependency: pip install -e '.[s3]'

## Install

From this directory:

    python -m pip install -e .

Copy config.example.json to config.json. Set both availability_command and dump_command to the path of the compiled GEHistoricalImagery executable.

## Commands

Run availability discovery for every configured AOI and provider:

    gehi-pipeline discover --config config.json

Run queued exact-date tile dumps:

    gehi-pipeline download --config config.json

Limit one run to a fixed number of download jobs:

    gehi-pipeline download --config config.json --max-jobs 2

Check progress and export the manifest:

    gehi-pipeline status --db data/pipeline.sqlite
    gehi-pipeline manifest --db data/pipeline.sqlite --output data/manifest.csv

## AOI configuration

An AOI can be defined with a region_file (KML/KMZ accepted by the upstream CLI), or with lower_left and upper_right coordinates. The San Diego example is an approximate pilot rectangle, not an official County boundary. Replace it with an authoritative county polygon before county-level reporting.

## Important behavior and limitations

- Provider identifiers must be TM (Google Earth Time Machine) or Wayback (Esri World Imagery Wayback).
- Discovery uses the upstream availability verb and consumes its GeoJSON image_date attribute.
- Download jobs use the upstream dump verb with --date-match Exact. That prevents silently substituting nearby dates for the requested capture date.
- Each queued task is one AOI/provider/date. The upstream dump writes individual image tiles and a SQLite dump database.
- This is a pilot orchestrator, not proof of complete nationwide coverage. Full-US operation requires an authoritative boundary dataset for all counties and territories, validation of date semantics, rate/concurrency tuning, storage upload integration, and a benchmark of actual data volume.
- Image resolution is not currently inferred. Only metadata emitted by the source should be reported; no resolution value is fabricated.

## Optional S3-compatible storage

The pipeline.storage.upload_file helper supports Wasabi-compatible S3 endpoints. Set S3_ENDPOINT_URL, S3_BUCKET, AWS_ACCESS_KEY_ID, and AWS_SECRET_ACCESS_KEY in the runtime environment. Credentials must never be committed. Automated recursive upload and retention policy are not yet wired into the CLI.
