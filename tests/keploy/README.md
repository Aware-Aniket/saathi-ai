# Keploy Test Recordings & Mocks

This directory stores Keploy API test cases, recordings, and dependency mocks for `saathi-ai`.

## Usage (when Keploy is installed)
- Record traffic: `keploy record -c "uvicorn backend.main:app --port 8000"`
- Replay tests: `keploy test -c "uvicorn backend.main:app --port 8000" --delay 5`
