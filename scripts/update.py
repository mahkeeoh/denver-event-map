#!/usr/bin/env python3
"""Build data/<city>.json from the hand-picked list plus public feeds. Standard library only.

  python3 scripts/update.py            fetch the feeds and rebuild every city
  python3 scripts/update.py --offline  rebuild from the last feed results (after editing curated.json)

Feed problems never empty the map: the last good results for that feed are kept for 3 days, and the
script exits 1 so the failed run is visible. Badly formed hand-picked entries stop the build.
Every event passes the accuracy gate (confirm.py, DATA-STANDARD.md). What fails is left off the
map and listed with the reason in sources/<city>/held.json.
"""
import datetime as dt, html, json, pathlib, re, sys, time, urllib.parse, urllib.request, threading
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import confirm

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = 'blips-event-map/1.0 (+https://github.com/mahkeeoh/denver-event-map)'
CATS = {'music', 'nightlife', 'comedy', 'stage', 'sports', 'family', 'lights', 'art'}
KEEP = 3    # days a broken feed's last good results stay up
AHEAD = 10  # days of events to publish; the app shows the next 8
OFFLINE = '--offline' in sys.argv
MAP_LOCK = threading.Lock()


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/json'})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode('utf8', 'replace')
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def text(s):
    s = re.sub(r'<!--.*?-->', '', s or '', flags=re.S)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).replace('\u2010', '-').strip()


def norm(s):
    s = re.sub(r"[^a-z0-9 ]", '', s.lower().replace('&', ' and '))
    return re.sub(r'\b(the|san diego|denver|theatre|theater|tavern|electric soapbox|at|and)\b', ' ', s).split()


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def local(iso, tz):
    t = dt.datetime.fromisoformat(iso.replace('Z', '+00:00'))
    return t.astimezone(ZoneInfo(tz)).strftime('%Y-%m-%dT%H:%M')


# ---------- Feeds: each returns events carrying a "place" that is matched to a venue later ----------
def gtfo(city, cfg, start, end):
    base, out, months = f'https://{cfg["gtfo"]}.gtfo.baby', [], {(d.year, d.month) for d in (start, end)}
    rows = []
    for y, m in sorted(months):
        rows += re.findall(r'<article[^>]*data-show-id.*?</article>', get(f'{base}/{y}/{m:02d}'), re.S)
    if not rows:
        raise ValueError('no shows found; the page layout may have changed')
    for r in rows:
        pick = lambda pat: text((re.search(pat, r, re.S) or [None, ''])[1])
        status = pick(r'data-status="(\w+)"')
        times = [local(t, city['tz']) for t in re.findall(r'<time[^>]*dateTime="([^"]+)"', r)]
        venue = re.search(r'href="(/venues/[^"]+)">(.*?)</a>', r, re.S)
        if status not in ('SCHEDULED', 'SOLD_OUT') or not times or not venue:
            continue
        acts = re.split(r'\s*·\s*', pick(r'_support">(.*?)</p>'))
        support = ', '.join(acts[:4]) + (' and more' if len(acts) > 4 else '')
        tags = [text(t).lower() for t in re.findall(r'<li[^>]*_tag">(.*?)</li>', r, re.S)]
        note = [support[:1].upper() + support[1:]] if support else []
        if tags:
            line = ', '.join(tags[:3])
            note.append(re.sub(r'(?i)r&b', 'R&B', re.sub('(?i)edm', 'EDM', line[:1].upper() + line[1:])))
        if age := pick(r'<abbr title="[^"]*">(.*?)</abbr>'):
            note.append('All ages' if age == 'AA' else age)
        if status == 'SOLD_OUT':
            note.append('Sold out')
        title = pick(r'<h3[^>]*>(.*?)</h3>')
        if re.search(r'gift card|merch pop-?up|private event', title, re.I):
            continue
        genres = [t for t in tags if t != 'other']
        cat = ('comedy' if re.search(r'comed|stand-?up', title + ' '.join(tags), re.I)
               else 'nightlife' if not genres and not support and re.search(r'\b(rave|club|dance party)\b|\bnight$', title, re.I)
               else 'music' if genres or support else None)  # None: a music room is assumed, a mixed-use hall is held
        out.append(event(title, cat, times,
                         # /go/ forwards to the venue's own ticket page.
                         '. '.join(n.rstrip('.') for n in note), base + '/go/' + pick(r'data-show-id="(\d+)"'),
                         {'name': text(venue[2]), 'page': base + venue[1]}))
    return out


def espn(city, cfg, start, end):
    def team(t):
        sport, tid = t
        out, seen = [], set()
        for q in (['', '?fixture=true'] if sport.startswith('soccer') else ['']):
            data = json.loads(get(f'https://site.api.espn.com/apis/site/v2/sports/{sport}/teams/{tid}/schedule{q}'))
            for e in data.get('events', []):
                c = e['competitions'][0]
                home = next(x for x in c['competitors'] if x['homeAway'] == 'home')['team']
                away = next(x for x in c['competitors'] if x['homeAway'] == 'away')['team']
                state = c.get('status', {}).get('type', {}).get('name', '')
                if e['id'] in seen or str(home['id']) != str(data['team']['id']) or re.search('CANCELED|POSTPONED', state):
                    continue
                seen.add(e['id'])
                when = local(e['date'], city['tz'])
                if e.get('timeValid') is False:
                    # A placeholder time: the Eastern date is the real game day.
                    when = local(e['date'], 'America/New_York')[:10]
                link = next((l['href'] for l in e.get('links', []) if 'summary' in l.get('rel', [])), f'https://www.espn.com/{sport.split("/")[1]}')
                out.append(event(f'{home["displayName"]} vs. {away["displayName"]}', 'sports', [when], '', link,
                                 {'name': c.get('venue', {}).get('fullName', '')}))
        return out
    with ThreadPoolExecutor(3) as pool:
        return [e for part in pool.map(team, cfg.get('espn', [])) for e in part]


KINDS = {  # words that settle a category for events from venue calendars
    'comedy': r'comedian|comedy|stand-?up|improv',
    'music': r'singer|songwriter|\bband\b|concert|guitar|orchestra|symphony|album|vocalist',
    'stage': r'\bmusical\b|broadway|\bplay\b|ballet|\bopera\b|theatrical',
}


def jsonld(city, cfg, start, end):
    """Venues that publish their calendar as schema.org events."""
    out = []
    for site in cfg.get('jsonld', []):
        found = []
        for block in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', get(site['url']), re.S):
            try:
                data = json.loads(block, strict=False)
            except ValueError:
                continue
            for d in data if isinstance(data, list) else [data]:
                found += d.get('Events') or ([d] if 'Event' in str(d.get('@type')) else [])
        if not found:
            raise ValueError(f'no events found on {site["url"]}; the page may have changed')
        for e in found:
            title, blurb = text(e.get('name')), text(text(e.get('description')))
            title = tidy(title)
            if not title or not e.get('startDate') or SKIP.search(title) or re.search('Cancel|Postpone', str(e.get('eventStatus'))):
                continue
            when = local(e['startDate'], city['tz'])
            last = local(e['endDate'], city['tz']) if e.get('endDate') else when
            if last[:10] < str(start) or when[:10] > str(end):
                continue
            fits = [k for k, pat in KINDS.items() if re.search(pat, f'{title} {blurb}', re.I)]
            cat = site.get('cat') or (fits[0] if len(fits) == 1 else None)
            x = event(title.title() if title.isupper() else title, sort_out(title, cat), [when], '', e['url'], {'name': text((e.get('location') or {}).get('name'))} if not site.get('venue') else {'id': site['venue']})
            if last[:10] > when[:10]:
                del x['times']
                x.update({'from': when[:10], 'to': last[:10], 'note': f'Runs through {dt.date.fromisoformat(last[:10]):%b %-d}. See the site for showtimes.'})
            out.append(x)
    return out


# Weekly bar fixtures would bury the events people look for.
REGULAR = re.compile(r'karaoke|open mic|open decks|\btrivia\b|game night|happy hour|blues jams?\b|bar opens|bike night|drop-in|\bclosed\b|private event', re.I)
MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()


def tidy(title):
    """An event's name without prices, emoji or the date repeated as a title."""
    title = re.sub(r'[^\w\s!-/:-@\[-`{-~\u00c0-\u024f\u2010-\u201f\u2026\u00b0]', '', title)
    title = re.sub(r'[\s,.!]*(?:\bonly )?(?:\$\d+\S*|\bfree)[\s!.]*$', '', title, flags=re.I)
    title = re.sub(r'^[^,:]{3,45}?\bpresents?\b:? (?=\S{1,20} \S)', '', title, flags=re.I)  # "Promoter presents: Show"
    title = re.sub(r"(?<=\d)(['\u2019])S\b", r'\1s', title)
    title = re.sub(r'\s+', ' ', title).strip(' ,.-|')
    return '' if re.fullmatch(r'(?:%s)\w* \d{1,2}' % '|'.join(MONTHS), title, re.I) else title


def headline(title):
    """Split a very long name into a title and a note."""
    m = re.search(r'(?<=.{10})(?:! | w/? ?(?=[A-Z])| feat\. | \(|, | \+ )', title) if len(title) > 60 and not re.search('["\u201c]', title) else None
    if not m:
        return title, ''
    rest = title[m.end():]
    if m[0] == ' (':
        rest = rest.replace(')', '', 1)
    rest = re.sub(r'\s*\$\d+\S*', '', re.sub(r'^w/? ', 'With ', rest)).strip(' .,')
    if m[0] not in ('! ', ' ('):
        rest = 'With ' + rest
    if len(rest) > 140:
        rest = rest[:140].rsplit(' ', 1)[0].rstrip(' ,+&(') + ' and more'
    return title[:m.start()], rest


def when_is(s, today):
    """'Fri, Jan 8', '01/08/2027' or '1.8.27' as a date. A weekday that doesn't fit means it is wrong: None."""
    if m := re.search(r'\b(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d\d)\b', s):
        return dt.date(int(m[3]) % 100 + 2000, int(m[1]), int(m[2]))
    s = re.sub(r'\b(\d{1,2})/(\d{1,2})\b', lambda m: f'{MONTHS[(int(m[1]) - 1) % 12]} {m[2]}', s)
    m = re.search(r'\b([A-Z][a-z]{2})[a-z]*\.? (\d{1,2})(?:,? (20\d\d))?', s.title())
    if not m or m[1].lower() not in MONTHS:
        return None
    month, day = MONTHS.index(m[1].lower()) + 1, int(m[2])
    day = min((dt.date(y, month, day) for y in ([int(m[3])] if m[3] else [today.year - 1, today.year, today.year + 1])), key=lambda d: abs((d - today).days - 60))
    named = re.match(r'(mon|tue|wed|thu|fri|sat|sun)', s.strip().lower())
    return None if named and f'{day:%a}'.lower() != named[1] else day


def clock24(s):
    m = re.search(r'(\d{1,2})(?::(\d\d))?\s?([ap])\.?m', s, re.I)
    return f'{int(m[1]) % 12 + (12 if m[3].lower() == "p" else 0):02d}:{m[2] or "00"}' if m else ''


def readable(page):
    """A page's text, and where each link begins in it."""
    page = re.sub(r'<(script|style)\b.*?</\1>|<!--.*?-->', ' ', page, flags=re.S | re.I)
    out, links = '', []
    for part in re.split(r'(<[^>]+>)', page):
        if part.startswith('<'):
            if m := re.match(r'<a\b[^>]*href=["\']([^"\']+)', part, re.S):
                links.append((len(out), html.unescape(m[1])))
            part = ' '
        part = re.sub(r'\s+', ' ', html.unescape(part))
        out += part.lstrip() if out.endswith(' ') else part
    return out, links


def sort_out(title, default):
    """A venue's usual category, unless the event's name says otherwise."""
    for cat, pat in (('comedy', r'comed(y|ian)|stand-?up|improv'), ('sports', r'wrestling|hockey| vs\.? '), ('family', r'disney on ice|monster jam|globetrotters'), ('stage', r'burlesque|drag show'), ('nightlife', r'bingo|dance party|\brave\b')) + ((('art', r'opening reception|exhibition'), ('music', r'concert|\bjazz\b|quartet|\bband\b'),) if not default else ()):
        if re.search(pat, title, re.I):
            return cat
    return default


def listing(city, cfg, start, end):
    """Venue calendars written as plain text. Each has a pattern naming its date, time and title."""
    def read(site):
        raw = get(site['url'])
        page, links = readable(raw)
        rows = list(re.finditer(site['pattern'], raw.replace("\\'", "'") if site.get('raw') else page))
        if not rows:
            raise ValueError(f'no events found on {site["url"]}; the page may have changed')
        out = []
        for m in rows:
            title = tidy(text(m['title']))
            if title.isupper() and ' ' in title:
                title = re.sub(r"[A-Z][A-Z'\u2019]+", lambda w: w[0].capitalize(), title)
            # The link that names the event, on the venue's own site if possible.
            host = urllib.parse.urlsplit(site['url']).netloc
            near_by = [urllib.parse.urljoin(site['url'], h) for at, h in links if m.start() - 1 <= at <= m.end()] if not site.get('raw') else []
            near_by = [h for h in near_by if re.search('event|calendar|show', h)]
            link = m.groupdict().get('link') or max(near_by, default=site['url'], key=lambda h: (sum(w in h.lower() for w in confirm.words(title)), urllib.parse.urlsplit(h).netloc == host))
            if 'room' in site and f"{text(m['title'])} {site['room']}" not in page:
                continue  # a shared calendar: this one is at another venue
            if not title or REGULAR.search(m['title']) or SKIP.search(m['title']) or re.search(site.get('skip', '$^'), m['title'], re.I):
                continue
            times = []
            for w in re.findall(site['each'], m['when']) if 'each' in site else [m['date'] + ' ' + (m.groupdict().get('time') or '')]:
                day = when_is(w, start)
                if day and start <= day <= end:
                    times.append((day, clock24(w)))
            if times and 'detail' in site and link != site['url']:
                found = re.search(site['detail'], readable(get(link))[0])
                times = [(d, t or (clock24(found[1]) if found else '')) for d, t in times]
            if times:
                out.append(event(title, sort_out(m['title'], site.get('cat')), [f'{d}T{t}' if t else str(d) for d, t in times], '', link.replace('http://', 'https://'), {'id': site['venue']}))
        return out
    return each_site(read, cfg['listing'])


def squarespace(city, cfg, start, end):
    """Venues using Squarespace's standard events page."""
    def read(site):
        found = re.findall(r'<article class="eventlist-event.*?</article>', get(site['url']), re.S)
        if not found:
            raise ValueError(f'no events found on {site["url"]}; the page may have changed')
        out = []
        for a in found:
            days = re.findall(r'datetime="(\d{4}-\d\d-\d\d)"', a)
            name = re.search(r'eventlist-title-link">(.*?)</a>', a, re.S)
            href = re.search(r'href="(/[^"]+)"', a)
            if not days or not name or not href or len(set(days)) > 1 or not str(start) <= days[0] <= str(end) or REGULAR.search(name[1]) or SKIP.search(name[1]):
                continue
            title = tidy(text(name[1]))
            at = clock24(text(' '.join(re.findall(r'event-time-[^"]*"[^>]*>([^<]+)<', a))))
            out.append(event(title, sort_out(title, site.get('cat')), [days[0] + (f'T{at}' if at else '')], '', urllib.parse.urljoin(site['url'], href[1]), {'id': site['venue']}))
        return out
    return each_site(read, cfg['squarespace'])


def each_site(read, sites):
    with ThreadPoolExecutor(6) as pool:
        return [e for part in pool.map(read, sites) for e in part]


SKIP = re.compile(r'class|workshop|meeting|training|storytime|member|rehears|audition|donor|board of|closed|private|volunteer|mycolog|sharp minds|senior monday|early childhood', re.I)


def tribe(city, cfg, start, end):
    out = []
    for site in cfg.get('tribe', []):
        page, pages = 1, 1
        while page <= min(pages, 6):
            d = json.loads(get(f'https://{site["site"]}/wp-json/tribe/events/v1/events?per_page=50&page={page}&start_date={start}&end_date={end}'))
            pages = d.get('total_pages', 1)
            for e in d['events']:
                title = re.sub(r'\s*\|\s*[A-Z][a-z]{2}\.? \d.*$', '', text(e['title']))
                title = re.sub(r'^[^:]*\bCompany\b[^:]*:\s*', '', title)
                cats = ' '.join(c['name'] for c in e.get('categories') or [])
                title = tidy(title)
                # A night that ends by 6 AM the next morning is still one night.
                over = dt.datetime.fromisoformat(e['end_date']) - dt.timedelta(hours=6)
                if SKIP.search(title + ' ' + cats) or REGULAR.search(title) or not title or str(over)[:10] > e['start_date'][:10]:
                    continue
                v = e.get('venue') or {}
                blob = f'{title} {cats}'.lower()
                cat = ('sports' if 'watch part' in blob else 'stage' if re.search(r'film|movie|cinema|imax|theat|play|dune', blob) else 'music' if re.search(r'concert|music|jazz|choir', blob)
                       else 'comedy' if 'comedy' in blob else 'lights' if re.search(r'lights|wonderland', blob) else 'art' if re.search(r'\bart|exhibit|gallery', blob) else site['cat'])
                place = {'id': site['venue']} if site.get('venue') else {'name': text(v.get('venue')), 'addr': ', '.join(filter(None, [v.get('address'), v.get('city')]))} if isinstance(v, dict) else {'name': ''}
                blurb = text(e.get('excerpt') or '')
                first = re.split(r'(?<=[.!?])\s', blurb)[0]
                when = e['start_date'][:10] if e.get('all_day') else e['start_date'][:16].replace(' ', 'T')
                out.append(event(title, cat, [when], first if 15 < len(first) < 150 and first[-1] in '.!?' else '', e['url'], place))
            page += 1
    return out


def event(title, cat, times, note, url, place):
    if title.isupper() and len(title.split()) > 2:
        title = re.sub(r"[A-Z][A-Z']+", lambda m: m[0] if m[0] in ('DJ', 'NYE', 'NYD', 'EDM') else m[0].capitalize(), title)
    if not note:
        title, note = headline(title)
    e = {'cat': cat, 'title': title, 'times': sorted(set(times)), 'note': note, 'url': url, 'place': place}
    return {k: v for k, v in e.items() if v not in ('', None)}


# ---------- Venues ----------
def near(box, lat, lng):
    return box['w'] < lng < box['e'] and box['s'] < lat < box['n']


def find_venue(place, venues):
    if 'id' in place:
        return place['id']
    want = norm(place.get('name', ''))
    if not want:
        return None
    for vid, v in venues.items():
        if any(norm(n) == want for n in [v['name'], *v.get('aka', [])]):
            return vid
    return None


def locate(place, city):
    """Address and position for a venue seen for the first time."""
    if place.get('page'):
        page = get(place['page'])
        f = {k: re.search(rf'"{k}\\?":\s*\\?"?([^"\\,}}]+)', page) for k in ('latitude', 'longitude', 'streetAddress', 'addressLocality')}
        if f['latitude'] and f['longitude']:
            lat, lng = float(f['latitude'][1]), float(f['longitude'][1])
            addr = ', '.join(html.unescape(f[k][1]) for k in ('streetAddress', 'addressLocality') if f[k])
            if near(city['box'], lat, lng):
                return {'name': place['name'], 'addr': addr, 'lat': round(lat, 5), 'lng': round(lng, 5)}
    if place.get('addr'):
        b = city['box']
        q = urllib.parse.urlencode({'q': f'{place["addr"]}, {city["state"]}', 'format': 'jsonv2', 'limit': 1, 'countrycodes': 'us', 'viewbox': f'{b["w"]},{b["n"]},{b["e"]},{b["s"]}', 'bounded': 1})
        time.sleep(1.1)  # Nominatim asks for at most one request a second
        hit = json.loads(get('https://nominatim.openstreetmap.org/search?' + q))
        if hit and re.match(r'\d', place['addr']):
            return {'name': place['name'], 'addr': place['addr'], 'lat': round(float(hit[0]['lat']), 5), 'lng': round(float(hit[0]['lon']), 5)}
    return None


# ---------- Merge ----------
def check(e, venues, where):
    bad = [k for k in ('venue', 'cat', 'title', 'note', 'url') if not e.get(k)]
    assert not bad, f'{where}: missing {bad} in {e}'
    assert e['venue'] in venues, f'{where}: unknown venue {e["venue"]}'
    assert e['cat'] in CATS, f'{where}: unknown category {e["cat"]}'
    assert ('times' in e) != ('from' in e), f'{where}: needs either times or from/to: {e["title"]}'
    for t in e.get('times', []) + [e[k] for k in ('from', 'to') if k in e]:
        dt.datetime.fromisoformat(t)
    assert 'from' not in e or e['from'] <= e['to'], f'{where}: dates reversed: {e["title"]}'
    assert e.get('url', 'https://').startswith('https://'), f'{where}: bad link {e["url"]}'


def same(a, b):
    """Is feed event b already covered by a? Same venue, same day, and similar name or start."""
    if a['venue'] != b['venue']:
        return False
    if 'from' in b:
        return bool({w for w in norm(a['title']) if len(w) > 3} & {w for w in norm(b['title']) if len(w) > 3})
    mins = lambda t: int(t[11:13]) * 60 + int(t[14:16]) if 'T' in t else None
    alike = {w for w in norm(a['title']) if len(w) > 3} & {w for w in norm(b['title']) if len(w) > 3}
    for x in a.get('times', []):
        for y in b['times']:
            if x[:10] == y[:10] and (alike or None in (mins(x), mins(y)) or (a['cat'] == b['cat'] and abs(mins(x) - mins(y)) <= 60)):
                return True
    return bool(alike) and 'from' in a and any(a['from'] <= y[:10] <= a['to'] for y in b['times'])


def second_opinion(e, cfg, pages, log, today):
    """Concerts come from an aggregator, so compare them with the venue's own calendar."""
    key = 'gtfo ' + confirm.fingerprint(e)
    url = cfg.get('calendars', {}).get(e['venue'])
    page = pages.read(url) if url and not OFFLINE else None
    if page is not None:
        states = []
        for t in e['times']:
            day = dt.date.fromisoformat(t[:10])
            near_by = confirm.spots(page, e['title'], day)
            right = near_by and ('T' not in t or confirm.clock(near_by, int(t[11:13]), int(t[14:16])))
            states.append('ok' if right else 'time' if near_by else 'different' if confirm.dates(page, day) else 'absent')
        log[key] = next(x for x in ('different', 'absent', 'time', 'ok') if x in states)
    state = log.get(key)
    if state == 'different':
        return e, "the venue's own calendar shows something else that day"
    return (e if state == 'ok' else {**e, 'unchecked': 'time' if state == 'time' else True}), None


def build(cid, city, cfg, pages):
    src = ROOT / 'sources' / cid
    curated = json.loads((src / 'curated.json').read_text())
    cache_file = src / 'feeds-cache.json'
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {'venues': {}, 'feeds': {}}
    now = dt.datetime.now(ZoneInfo(city['tz']))
    start, end = now.date(), now.date() + dt.timedelta(days=AHEAD)
    venues, problems, held = {**cache['venues'], **curated['venues']}, [], []
    log_file = src / 'confirmed.json'
    log = json.loads(log_file.read_text()) if log_file.exists() else {'venues': {}, 'events': {}}

    def hold(e, why):
        held.append({'title': e['title'], 'when': (e.get('times') or [e.get('from')])[0], 'why': why, 'url': e['url']})

    def placed(vid):
        """Is this venue's pin confirmed against its street address?"""
        v = venues[vid]
        if v.get('placed'):
            return True
        key = f'{v["addr"]} @ {v["lat"]},{v["lng"]}'
        if log['venues'].get(vid, {}).get('at') != key and not OFFLINE:
            try:
                log['venues'][vid] = {'at': key, 'by': confirm.confirm_place(v, city['state'], get, MAP_LOCK)}
            except Exception as err:
                print(f'  {cid}: could not check the position of {v["name"]}: {type(err).__name__}')
        old = log['venues'].get(vid, {})
        return old.get('at') == key and bool(old['by'])
    for vid, v in venues.items():
        assert near(city['box'], v['lat'], v['lng']) and v['name'] and v['addr'], f'{cid}: bad venue {vid}'
    for e in curated['events']:
        check(e, curated['venues'], cid)

    if not OFFLINE:
        jobs = []
        for name, feed in (('gtfo', gtfo), ('espn', espn), ('tribe', tribe), ('jsonld', jsonld), ('listing', listing), ('squarespace', squarespace)):
            if name in ('gtfo', 'espn') and name in cfg:
                jobs.append((name, feed, cfg))
            else:  # each site separately, so one broken site can't hide the others
                jobs += [(f'{name}:{s.get("venue") or s.get("site") or urllib.parse.urlsplit(s["url"]).netloc}', feed, {name: [s]}) for s in cfg.get(name, [])]
        with ThreadPoolExecutor(8) as pool:
            running = [(name, pool.submit(feed, city, c, start, end)) for name, feed, c in jobs]
        cache['feeds'] = {name: cache['feeds'][name] for name, _ in running if name in cache['feeds'] and cache['feeds'][name]['updated'][:10] >= str(start - dt.timedelta(days=KEEP))}
        for name, job in running:
            try:
                found = job.result()
            except Exception as err:
                problems.append(f'{cid}/{name}: {type(err).__name__} {err}')
                continue
            keep = []
            for e in found:
                place = e.pop('place')
                if 'times' in e:
                    e['times'] = [t for t in e['times'] if str(start) <= t[:10] <= str(end)]
                    if not e['times']:
                        continue
                vid = find_venue(place, venues)
                if not vid:
                    try:
                        spot = locate(place, city)
                    except Exception as err:
                        spot = None
                        print(f'  lookup failed: {place} {err}')
                    if not spot:
                        print(f'  {cid}/{name}: no location for {place.get("name")!r}, skipped "{e["title"]}"')
                        continue
                    vid = slug(spot['name'])
                    venues[vid] = cache['venues'][vid] = spot
                keep.append({'venue': vid, **e})
            cache['feeds'][name] = {'updated': now.strftime('%Y-%m-%dT%H:%M'), 'events': keep}
            print(f'  {cid}/{name}: {len(keep)} events')
        cache_file.write_text(dump(cache['venues'], None, cache))

    current = [e for e in curated['events'] if (e['to'] if 'to' in e else max(e['times'])[:10]) >= str(start)]
    soon = [e for e in current if (e.get('from') or min(e['times'])[:10]) <= str(end)]
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda e: confirm.confirm_event(e, pages, log['events'], start, OFFLINE), soon))
    events = []
    for e, (good, why) in zip(soon, results):
        why = why or (None if placed(e['venue']) else 'venue position not confirmed')
        hold(e, why) if why else events.append(good)
    picked = len(events)
    log['events'] = {k: v for k, v in log['events'].items() if k.startswith('gtfo ') or k in {confirm.fingerprint({a: b for a, b in e.items() if a != 'confirmed'}) for e in soon}}

    hints = [e for e in cache['feeds'].get('gtfo', {}).get('events', []) if e.get('cat')]
    for name in sorted(cache['feeds'], key=lambda n: n == 'gtfo'):  # a venue's own calendar beats the aggregator
        for e in cache['feeds'][name]['events']:
            e = dict(e)
            if 'times' in e:
                e['times'] = [t for t in e['times'] if t[:10] >= str(start)]
                if not e['times']:
                    continue
            elif e['to'] < str(start):
                continue
            # The aggregator tags genres, which tells a comedian from a band at a music club.
            hint = next((h for h in hints if name != 'gtfo' and 'times' in e and same(h, e)), None)
            if hint:
                e['cat'] = 'comedy' if hint['cat'] == 'comedy' else e.get('cat')
                e.setdefault('note', hint.get('note', 'Details on the official page.'))
            e.setdefault('note', 'Details on the official page.' if e.get('cat') != 'sports' else 'Home game.')
            # Hand-picked entries win. One source never duplicates itself: a club can have two rooms and two shows a night.
            if any(x.get('feed') != name and same(x, e) for x in events):
                continue
            if not e.get('cat') and (name != 'gtfo' or e['venue'] in cfg.get('mixed', [])):
                hold(e, 'category unclear')
                continue
            e.setdefault('cat', 'music')
            if not placed(e['venue']):
                hold(e, 'venue position not confirmed')
                continue
            if name == 'gtfo':
                e, why = second_opinion(e, cfg, pages, log['events'], str(start))
                if why:
                    hold(e, why)
                    continue
            twin = next((x for x in events if x.get('feed') == name and 'times' in x and 'times' in e and x['venue'] == e['venue'] and all(x.get(k) == e.get(k) for k in ('title', 'note', 'unchecked'))), None)
            if twin:
                twin['times'] = sorted({*twin['times'], *e['times']})
            else:
                events.append({**e, 'feed': name})
    used = {e['venue'] for e in events}
    for e in events:
        check(e, venues, cid)
    updated = min((f['updated'] for f in cache['feeds'].values()), default=now.strftime('%Y-%m-%dT%H:%M'))
    (ROOT / 'data' / f'{cid}.json').write_text(dump({k: v for k, v in venues.items() if k in used}, events, {'updated': updated, 'checked': curated['checked']}))
    (src / 'held.json').write_text('[\n' + ',\n'.join(json.dumps(h, ensure_ascii=False) for h in sorted(held, key=lambda h: h['title'])) + '\n]\n')
    log['venues'] = {k: v for k, v in log['venues'].items() if k in venues}
    log_file.write_text(json.dumps(log, indent=0, sort_keys=True, ensure_ascii=False) + '\n')
    print(f'{cid}: {len(events)} events ({picked} hand-picked), {len(used)} venues, {len(held)} held back, {sum(bool(e.get("unchecked")) for e in events)} marked unconfirmed')
    return problems


def dump(venues, events, rest):
    """One venue or event per line, so changes are easy to read in git."""
    j = lambda o: json.dumps(o, ensure_ascii=False)
    parts = [f'"venues": {{\n' + ',\n'.join(f'{j(k)}: {j(v)}' for k, v in venues.items()) + '\n}']
    if events is not None:
        parts = [f'{j(k)}: {j(v)}' for k, v in rest.items()] + parts + ['"events": [\n' + ',\n'.join(map(j, events)) + '\n]']
    else:
        feeds = [f'{j(n)}: {{"updated": {j(f["updated"])}, "events": [\n' + ',\n'.join(map(j, f['events'])) + '\n]}' for n, f in rest['feeds'].items()]
        parts.append('"feeds": {\n' + ',\n'.join(feeds) + '\n}')
    return '{\n' + ',\n'.join(parts) + '\n}\n'


if __name__ == '__main__':
    cities = json.loads((ROOT / 'data/cities.json').read_text())
    feeds = json.loads((ROOT / 'sources/feeds.json').read_text())
    pages = confirm.Pages(get, feeds['excluded'])
    with ThreadPoolExecutor(2) as pool:
        problems = sum(pool.map(lambda cid: build(cid, cities[cid], feeds[cid], pages), cities), [])
    if problems:
        print('FEED PROBLEMS (last good results kept):', *problems, sep='\n  ')
        sys.exit(1)
