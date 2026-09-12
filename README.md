# Tadoku PDF downloader

## Installation Instructions

1. Clone/download repository
2. `cd` into repository
3. Create venv (`python -m venv .venv`, or use `uv`)
4. Source environment (`source .venv/bin/activate`)
5. Install requirements `pip install -r requirements.txt` or equivalent
    * If it says `pip` doesn't exist, run `python -m ensurepip`
5. Run program with `python ./main.py`

## Issues

If you get `httpx.ReadTimeout: The read operation timed out`, just rerun the program. I don't know why httpx sometimes does this

I've only tested this on Linux