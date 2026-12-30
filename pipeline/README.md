# US Historical Imagery Pipeline

A small orchestration layer around the GEHistoricalImagery CLI. It tracks monthly discovery and download tasks in SQLite, writes a CSV manifest, and can upload completed artifacts to an S3-compatible bucket (for example, Wasabi).

## Current scope

- Define a monthly date window and one or more areas of interest (AOIs).
- Invoke the upstream `GEHistoricalImagery` CLI availability command for each AOI/provider.
- Persist discovered dated regions and download jobs in SQLite.
- Retry failed jobs without losing completed work.
- Export a CSV manifest.
- Optionally upload completed files to an S3-compatible object store.

The pipeline deliberately does not assume that scanning one point or one county proves nationwide completeness. Nationwide coverage requires a verified county/territory boundary dataset and a pilot validation pass.

## Requirements

- Python 3.11+
- A working build of GEHistoricalImagery (the .NET CLI)
- For S3 uploads: `pip install -e '.[s3]'`

## Quick start

1. Copy `config.example.json` to `config.json` and edit the paths and AOIs.
2. Run discovery:

   ```bash
   python -m pipeline.cli discover --config config.json
   ```

3. Review the generated jobs:

   ```bash
   python -m pipeline.cli status --db data/pipeline.sqlite
   ```

4. Export the manifest:

   ```bash
   python -m pipeline.cli manifest --db data/pipeline.sqlite --output data/manifest.csv
   ```

## Configuration

`availability_command` must point to the compiled CLI executable or wrapper. The runner executes the documented `availability` verb and saves the GeoJSON output per AOI/provider.

Example AOI uses a small test rectangle around San Diego County's central urban area. It is a pilot geometry, **not** the full county boundary. Replace it with an authoritative polygon before interpreting results at county scale.

## Environment for S3

Set these variables; do not commit credentials:

- `S3_ENDPOINT_URL` (Wasabi endpoint for your bucket's region)
- `S3_BUCKET`
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- optionally `AWS_DEFAULT_REGION`

## Important data caveats

- Google Earth historical imagery and Esri World Imagery Wayback are separate providers with separate dates and coverage.
- A date range filters available imagery dates; availability is not the same as guaranteeing all newly captured imagery in a region.
- Resolution and provider metadata must be taken from the upstream output/source metadata where actually available; the pipeline must not fabricate them.
- The initial pilot should compare the CLI results against a manual review before enabling nationwide monthly runs.
