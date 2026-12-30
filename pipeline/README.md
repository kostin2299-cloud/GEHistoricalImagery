# US Historical Imagery Pipeline

A Python orchestration layer around the GEHistoricalImagery .NET CLI. It runs availability discovery, creates idempotent exact-date download jobs in SQLite, retries failures, counts saved tiles, and exports a CSV manifest.

## Requirements and install

- Python 3.11+
- A working GEHistoricalImagery CLI executable
- Optional S3 upload dependency: `python -m pip install -e '.[s3]'`

From this directory:

    python -m pip install -e .

Copy config.example.json to config.json and set both availability_command and dump_command to the compiled CLI path.

## Commands

    gehi-pipeline discover --config config.json
    gehi-pipeline download --config config.json
    gehi-pipeline status --db data/pipeline.sqlite
    gehi-pipeline manifest --db data/pipeline.sqlite --output data/manifest.csv

For a controlled pilot, set max_dates_per_area_provider to 1. This queues only the latest discovered capture date per AOI/provider. Leave it unset for a full date scan.

## AOI configuration

An AOI can use region_file (KML/KMZ accepted by the upstream CLI), or lower_left and upper_right coordinates. The San Diego example rectangle is a small test AOI, not an official County boundary.

## Pilot validation

The GitHub Actions workflow `.github/workflows/pipeline-pilot.yml` downloads the upstream Linux x64 release, runs discovery for both providers over a small San Diego AOI, downloads at most one latest-date job per provider, checks that at least one image tile was saved, and uploads the SQLite database, discovery GeoJSON, tile files, and CSV manifest as a workflow artifact.

## Important behavior and limitations

- Provider identifiers are TM (Google Earth Time Machine) and Wayback (Esri World Imagery Wayback).
- Discovery consumes the GeoJSON image_date property. Wayback layer_date is preserved in source discovery data but the dump command uses capture date.
- Downloads use --date-match Exact. The upstream CLI may return fewer tiles than the AOI contains; that is expected when only part of the AOI has an exact-date capture.
- Jobs with no image files are recorded as no_data, not falsely marked completed.
- The queue schema migrates existing databases to include downloaded_tiles.
- This is a pilot orchestrator, not proof of complete nationwide coverage. Full-US operation requires authoritative county/territory boundaries, integration validation, rate/concurrency tuning, storage upload integration, retention policy, and a benchmark of actual data volume.
- Image resolution is not inferred. Only source metadata should be reported.
- The storage.py helper supports individual-file S3-compatible uploads, but recursive upload and retention are not yet connected to the CLI. Check the imagery providers' terms before commercial bulk collection or redistribution.

## Optional S3-compatible storage

Set S3_ENDPOINT_URL, S3_BUCKET, AWS_ACCESS_KEY_ID, and AWS_SECRET_ACCESS_KEY in the runtime environment. Never commit credentials.
