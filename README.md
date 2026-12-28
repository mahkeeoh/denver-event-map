# Blips: Denver this week

A game-style map of what's on around your home. No build step, accounts or API keys.

## Run it

```bash
python3 -m http.server 4173
```

Then open http://localhost:4173.

## Files

- `data/events.js`: the city, venues and events, one per line. Edit this to update the week.
- `app.js`: map, filters and address search.
- `styles.css`, `index.html`: look and layout.

Preview another moment with `?now=2026-12-31T12:00`.

## Services

- Map: OpenFreeMap tiles (OpenStreetMap data), drawn with MapLibre GL.
- Address search: Nominatim, falling back to Photon. Both are free and meant for light use.

The home address is saved in the visitor's browser and sent only to the address search. Shared links never include it.

## Listings

Collected December 27, 2026 from venue sites, team schedules, bestdenverevents.com, GTFO Denver, Colorado Parent and r/Denver's weekly post. Descriptions are our own.
