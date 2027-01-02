# Blips

A game-style map of what's on this week in Denver and San Diego. No build step or API keys.

Live: https://mahkeeoh.github.io/denver-event-map/

## Run it

```bash
python3 -m http.server 4173
```

Then open http://localhost:4173. Preview another moment with `?now=2026-12-31T12:00`.

## Accuracy comes first

Bad information must not reach the map. [DATA-STANDARD.md](DATA-STANDARD.md) is the requirement, and [SOURCES.md](SOURCES.md) lists the vetted sources for each city.

## Where events come from

`scripts/update.py` merges two kinds of source, checks every event, and writes `data/<city>.json`, the file the site reads. Don't edit that file by hand.

1. **Feeds**, set in `sources/feeds.json` and fetched twice a day by the "Update events" GitHub Action. If a feed fails, its last good results stay up for 3 days and the run is marked failed.
2. **Hand-picked events** in `sources/<city>/curated.json`, one per line.
   - One-off events have `times`, in the city's local time. Use a date alone if the time is unknown.
   - Longer runs have `from` and `to`, plus optional `hours` and `off` (closed dates).
   - Update `checked` when you review the list.
   - Hand-picked entries win when a feed has the same event.

To read another venue's calendar, add it to `sources/feeds.json`: `tribe` for The Events Calendar, `jsonld` for schema.org events, `squarespace` for its standard events page, or `listing` with a pattern for anything else.

Events that fail a check are left off the map and listed in `sources/<city>/held.json`.

Pushing a change to `sources/` checks it and rebuilds the site. To do the same locally:

```bash
python3 -m unittest discover tests
```

```bash
python3 scripts/update.py
```

`--offline` rebuilds from saved results, and holds back any hand-picked event that hasn't been checked yet.

## Add a city

Follow "Before a new city goes live" in [SOURCES.md](SOURCES.md). Then add the city to `data/cities.json` and `sources/feeds.json`, and create `sources/<city>/curated.json` with `checked`, `venues` and `events`. GTFO covers about 20 US cities.

## Services

Map tiles come from OpenFreeMap, drawn with MapLibre GL. Address search uses Nominatim, then Photon; both are free and meant for light use. A visitor's address stays in their browser and goes only to that search. Shared links never include it.
