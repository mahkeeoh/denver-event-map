# Blips

Read [DATA-STANDARD.md](DATA-STANDARD.md) before adding, editing or importing any event, venue, source or city. It is a hard requirement: never publish a fact you haven't confirmed, and never weaken or bypass the checks to raise event counts. Choose sources from [SOURCES.md](SOURCES.md).

- Edit `sources/`, never the city files in `data/` or the generated `confirmed.json`, `held.json` and `feeds-cache.json`.
- Run `python3 -m unittest discover tests` and `python3 scripts/update.py` before pushing. Pushing to `main` publishes.
