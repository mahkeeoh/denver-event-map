# Blips

A game-style map of what's on this week in Denver and San Diego. No build step or API keys.

Live: https://mahkeeoh.github.io/denver-event-map/

## Run it

```bash
python3 -m http.server 4173
```

Then open http://localhost:4173. Preview another moment with `?now=2026-12-31T12:00`.

## Where events come from

`scripts/update.py` merges two kinds of source into `data/<city>.json`, the file the site reads. Don't edit that file by hand.

1. **Feeds**, fetched twice a day by the "Update events" GitHub Action: concerts from GTFO, home games from ESPN, and the Balboa Park and Dairy Arts Center calendars. If a feed fails, its last good results stay up and the run is marked failed.
2. **Hand-picked events** in `sources/<city>/curated.json`: comedy, theater, family, lights, parties and museums. One event per line.
   - One-off events have `times`, in the city's local time. Use a date alone if the time is unknown.
   - Longer runs have `from` and `to`, plus optional `hours` and `off` (closed dates).
   - `price: "Free"` drives the free filter. Update `checked` when you review the list.
   - Hand-picked entries win when a feed has the same event.

Pushing a change to `sources/` rebuilds the site. To check it locally first:

```bash
python3 scripts/update.py --offline
```

## Source rules

Write descriptions in our own words, and link to the venue where possible. Skip sites whose robots.txt or terms refuse automated access. That currently rules out Do303, DoSD, Westword and the San Diego Reader.

## Add a city

Add it to `data/cities.json` and `sources/feeds.json`, and create `sources/<city>/curated.json` with `checked`, `venues` and `events`. GTFO covers about 20 US cities.

## Services

Map tiles come from OpenFreeMap, drawn with MapLibre GL. Address search uses Nominatim, then Photon; both are free and meant for light use. A visitor's address stays in their browser and goes only to that search. Shared links never include it.
