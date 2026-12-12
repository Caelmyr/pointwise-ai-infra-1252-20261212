# StripFocus

StripFocus compares line-scan intensities in independently delivered image tiles. A worker can mark a reading as missing or later supply a revision. The inspection carriage can follow a published contrast map, nominate a position, and attach a recorded exposure pulse to the resulting photo receipt. State is stored in SQLite.

## Run locally

Use Python 3.11 or later. The application and its tests use the standard library.

```sh
export PYTHONPATH=src
python3 -m unittest discover -s tests
python3 -m stripfocus demo --corrected
python3 -m stripfocus fuzz --rounds 24
python3 -m stripfocus bench --width 50 --height 18 --rounds 3
```

A persistent run separates image publication from the instrument job. Use a fresh database for each demonstration.

```sh
python3 -m stripfocus --db /tmp/stripfocus.sqlite demo
python3 -m stripfocus --db /tmp/stripfocus.sqlite ingest examples/correction.json
python3 -m stripfocus --db /tmp/stripfocus.sqlite trace examples/trace-left.json
python3 -m stripfocus --db /tmp/stripfocus.sqlite adopt-map examples/adoption.json
python3 -m stripfocus --db /tmp/stripfocus.sqlite changes examples/roll.json
python3 -m stripfocus --db /tmp/stripfocus.sqlite near-stage examples/stage.json
python3 -m stripfocus --db /tmp/stripfocus.sqlite serve --port 24930
```

With the server running, `curl http://127.0.0.1:24930/healthz` checks readiness and `GET /routes` lists JSON operations. Submit the same JSON accepted by the CLI to `POST /v1/<command>`.

## Reference

- [Raster, revisions, and contrast](docs/SPEC.md)
- [Carriage, pulses, and receipts](docs/ARCHITECTURE.md)

## Optional container

Use `docker compose up --build` to run the same HTTP API on port 24930. Compose stores the SQLite database in its `inspection` volume.
