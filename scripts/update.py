#!/usr/bin/env python3
"""Build data/<city>.json from the hand-picked list plus public feeds. Standard library only.

  python3 scripts/update.py            fetch the feeds and rebuild every city
  python3 scripts/update.py --offline  rebuild from the last feed results (after editing curated.json)

Feed problems never empty the map: the last good results for that feed are kept, and the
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
                         pick(r'_price">(.*?)</span>'), '. '.join(n.rstrip('.') for n in note), base + '/shows/' + pick(r'data-show-id="(\d+)"'),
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
                out.append(event(f'{home["displayName"]} vs. {away["displayName"]}', 'sports', [when], '', '', link,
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
            if not e.get('startDate') or SKIP.search(title) or re.search('Cancel|Postpone', str(e.get('eventStatus'))):
                continue
            when = local(e['startDate'], city['tz'])
            last = local(e['endDate'], city['tz']) if e.get('endDate') else when
            if last[:10] < str(start) or when[:10] > str(end):
                continue
            fits = [k for k, pat in KINDS.items() if re.search(pat, f'{title} {blurb}', re.I)]
            cat = site.get('cat') or (fits[0] if len(fits) == 1 else None)
            x = event(title.title() if title.isupper() else title, cat, [when], '', '', e['url'], {'name': text((e.get('location') or {}).get('name'))} if not site.get('venue') else {'id': site['venue']})
            if last[:10] > when[:10]:
                del x['times']
                x.update({'from': when[:10], 'to': last[:10], 'note': f'Runs through {dt.date.fromisoformat(last[:10]):%b %-d}. See the site for showtimes.'})
            out.append(x)
    return out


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
                if SKIP.search(title + ' ' + cats) or e['start_date'][:10] != e['end_date'][:10]:
                    continue
                v = e.get('venue') or {}
                blob = f'{title} {cats}'.lower()
                cat = ('sports' if 'watch part' in blob else 'stage' if re.search(r'film|movie|cinema|imax|theat|play|dune', blob) else 'music' if re.search(r'concert|music|jazz|choir', blob)
                       else 'comedy' if 'comedy' in blob else 'lights' if re.search(r'lights|wonderland', blob) else 'art' if re.search(r'\bart|exhibit|gallery', blob) else site['cat'])
                place = {'id': site['venue']} if site.get('venue') else {'name': text(v.get('venue')), 'addr': ', '.join(filter(None, [v.get('address'), v.get('city')]))} if isinstance(v, dict) else {'name': ''}
                blurb = text(e.get('excerpt') or '')
                first = re.split(r'(?<=[.!?])\s', blurb)[0]
                when = e['start_date'][:10] if e.get('all_day') else e['start_date'][:16].replace(' ', 'T')
                out.append(event(title, cat, [when], text(e.get('cost')), first if 15 < len(first) < 150 and first[-1] in '.!?' else '', e['url'], place))
            page += 1
    return out


def event(title, cat, times, price, note, url, place):
    if title.isupper() and len(title.split()) > 2:
        title = re.sub(r"[A-Z][A-Z']+", lambda m: m[0] if m[0] in ('DJ', 'NYE', 'NYD', 'EDM') else m[0].capitalize(), title)
    price = price.replace(' – ', '–').replace('.00', '')
    if re.fullmatch(r'\$?0|free', price, re.I):
        price = 'Free'
    e = {'cat': cat, 'title': title, 'times': sorted(set(times)), 'price': price, 'note': note, 'url': url, 'place': place}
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
            states.append('ok' if confirm.spots(page, e['title'], day) else 'different' if confirm.dates(page, day) else 'absent')
        log[key] = states = 'different' if 'different' in states else 'absent' if 'absent' in states else 'ok'
    state = log.get(key)
    if state == 'different':
        return e, "the venue's own calendar shows something else that day"
    return (e if state == 'ok' else {**e, 'unchecked': True}), None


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
        for name, feed in (('gtfo', gtfo), ('espn', espn), ('tribe', tribe), ('jsonld', jsonld)):
            if name not in cfg:
                continue
            try:
                found = feed(city, cfg, start, end)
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

    for name in cache['feeds']:
        for e in cache['feeds'][name]['events']:
            e = dict(e)
            if 'times' in e:
                e['times'] = [t for t in e['times'] if t[:10] >= str(start)]
                if not e['times']:
                    continue
            elif e['to'] < str(start):
                continue
            e.setdefault('note', 'Doors and details on the event page.' if e.get('cat') != 'sports' else 'Home game.')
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
            twin = next((x for x in events if x.get('feed') == name and 'times' in x and 'times' in e and x['venue'] == e['venue'] and all(x.get(k) == e.get(k) for k in ('title', 'price', 'note', 'unchecked'))), None)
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
