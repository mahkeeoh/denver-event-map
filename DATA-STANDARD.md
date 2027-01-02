# Data standard

**Requirement: bad information does not go on the map.** A missing event is acceptable. A wrong one is not. This applies to every city, source, person and AI that adds events, and it outranks event counts, coverage and deadlines.

## What every event must have

| Fact | Rule | If it can't be confirmed |
|---|---|---|
| It's happening, on that date | The title and date appear together on the venue's or organizer's page. A different year doesn't count. | Event is held back |
| Place | The pin is within 500 m of the street address (US Census), or matches the named place on OpenStreetMap | Event is held back |
| Category | It fits one of the eight below on evidence: the venue's purpose, a genre tag or the event's own description | Event is held back |
| Start time | **The most important fact after the date.** It appears right next to that date on the official page | Show "Time TBA", or label it unconfirmed |
| Hours, for longer runs | They appear on the page | Show "Check hours" |
| Link | It opens the official page: the venue's, organizer's or ticket seller's page for the event, or the venue's calendar. Never a list or blog | Event is held back |
| Description | Our own words, with only facts from the page | Leave the fact out |

**Prices are not shown.** They vary by seat, date and fees, and the official page has them.

Never guess, infer a fact from last year, or fill a gap with something likely. Search-result summaries, ticket resellers and other lists can suggest an event but can't confirm one.

**New facts:** before the app shows a new kind of fact, such as age limits, accessibility or parking, add a row here, a check in `scripts/confirm.py` and a test.

## Categories

- `music`: live bands, concerts, DJs billed as a concert
- `nightlife`: dance parties, raves, club nights, bar events
- `comedy`: stand-up, improv
- `stage`: theater, dance, film, magic, talks
- `sports`: games, races, watch parties
- `family`: made for children or all ages to do together
- `lights`: seasonal lights and holiday displays
- `art`: museums, galleries, exhibitions

If two fit, choose the one a visitor would look under. A famous name at a concert hall is not automatically `music`.

## How it is enforced

`scripts/update.py` checks every event on each run, and nobody publishing events can skip it.

- **Hand-picked events** are compared with their linked page each time. If the page can't be reached, a past confirmation stands for 7 days.
- **Concerts from GTFO**, an aggregator, are compared with the venue's own calendar. If the dates disagree, the event is held. If only the time can't be matched, or the calendar can't be read, the app says so. Where a venue's own calendar is a feed, it beats GTFO.
- **Calendars read as text** must match a set pattern. If a weekday doesn't fit its date, the event is dropped. If nothing matches, the run is marked failed.
- **Feeds from a venue or league** (everything else in `sources/feeds.json`) are trusted for dates and times. Place and category are still checked.
- **Held events** and the reasons are in `sources/<city>/held.json`.

Two manual overrides exist, for pages a program can't read. Use them only after opening the page and matching every fact:

- `"confirmed": "YYYY-MM-DD"` on an event, with the date you looked. Lasts 14 days, or 45 for longer runs.
- `"placed": "how you checked"` on a venue.

## Limits

These checks catch wrong dates, years, places and invented events. They can't catch a mistake on the venue's own page, a last-minute cancellation, or a wrong category that looks plausible. So once a month, compare 20 random events per city with their venues. If more than one is wrong, fix the cause before adding anything new. If someone reports an error, correct it and add a check or test that would have caught it.
