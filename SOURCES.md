# Source lists

Each city gets its own list of vetted sources. Broad "things to do" lists are noisy and miss good events, so the guide is built from venues' own calendars, category by category. General lists are only for spotting ideas.

- **Feed:** read automatically.
- **Look here:** good calendars to check by hand each week. Each event still has to pass [DATA-STANDARD.md](DATA-STANDARD.md).
- **Excluded:** terms, robots.txt or blocking rule it out. Never fetched.

Checked January 1, 2027.

## Denver

| Category | Feed | Look here | Coverage |
|---|---|---|---|
| Music | GTFO (checked against 8 venue calendars) | Dazzle, Colorado Symphony, Grizzly Rose | Good |
| Sports | ESPN: 6 pro teams, 2 colleges | Ball Arena, National Western Stock Show | Good |
| Stage | Dairy Arts Center | Denver Center, Arvada Center, Aurora Fox, Vintage, Su Teatro | Partial |
| Comedy | None | Comedy Works, Denver Comedy Underground, RISE | Weak |
| Family | McGregor Square | DMNS, Denver Zoo, Stanley Marketplace, Children's Museum | Partial |
| Art | None | DAM, MCA Denver, Clyfford Still, BMoCA | Partial |
| Nightlife | Some through GTFO | The Church, Black Box, Meow Wolf | Weak |
| Lights | None | Botanic Gardens, Denver Zoo, Hudson Gardens | Seasonal |

Ideas only: This Week Denver (the r/Denver post) and Best Denver Events.

## San Diego

| Category | Feed | Look here | Coverage |
|---|---|---|---|
| Music | Belly Up, Music Box, The Mix, Holding Company, Tower Bar, McGuffie's, Pour House, Athenaeum, then GTFO for the rest | Quartyard, San Diego Symphony, Casbah, Soda Bar, Lou Lou's, Jazz Lounge, Tio Leo's, Panama 66 | Good. Casbah, Soda Bar, House of Blues and Observatory are labeled unconfirmed |
| Sports | ESPN: 3 pro teams, 3 colleges. Pechanga Arena (Gulls) | Frontwave Arena (Sockers, Clippers, Seals) | Good |
| Stage | Civic and Balboa Theatres, New Village Arts | Cygnet, North Coast Rep, Lamb's Players, Junior Theatre | Partial |
| Comedy | Mic Drop | Comedy Store, American Comedy Co., National Comedy Theatre | Partial |
| Family | Balboa Park | Birch Aquarium, San Diego Zoo, Liberty Station, Seaport Village | Partial |
| Art | San Diego Museum of Art | MCASD, Mingei | Partial |
| Nightlife | Whistle Stop, NOVA, some through GTFO | EQ, Moonshine Flats, Spin, Del Mar Fairgrounds | Partial |
| Lights | None | San Diego Botanic Garden, SeaWorld | Seasonal |

Ideas only: SanDiegoVille and SD Dialed In.

**Coverage check:** SD Dialed In (sddialedin.com) is the most complete San Diego music list we know. It is one person's work, so use it to find venues we miss, never as a feed. For January 2 to 6, 2027 it had 89 one-off events. We had 14 before this check and about 36 after.

EQ, The Comedy Store and Quartyard have good calendars but don't answer GitHub's servers, so their events are picked by hand.

Left out on purpose: weekly karaoke, open mics, trivia, happy hours and house bands at restaurants and casinos.

## Excluded

- **Terms:** Visit Denver (no automated access), KPBS (personal or nonprofit use only), San Diego Reader (no copying)
- **robots.txt, or blocks automated visits:** Do303, DoSD, Westword, 5280, Colorado Parent, Uncover Colorado, 303 Magazine, Mile High on the Cheap, San Diego Tourism, San Diego Magazine, The Old Globe, La Jolla Playhouse, Frontwave Arena

Linking to an excluded venue's page is fine, and a person can confirm its events by hand. The full list is `excluded` in `sources/feeds.json`.

## Before a new city goes live

1. Find at least one venue-run or league source for each category, and check its robots.txt and terms.
2. Prefer structured calendars (schema.org events, The Events Calendar, ESPN) over reading pages.
3. Fill in a table like the ones above, including the weak spots.
4. Run `scripts/update.py`, read `held.json`, and fix causes, not symptoms.
5. Compare 20 random events with their venues. Launch with no more than one wrong, and fix that one.
