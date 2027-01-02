"""The accuracy gate described in DATA-STANDARD.md. Standard library only.

Facts are compared with the page they came from. What the page does not show is removed, or
the whole event is held back. Nothing here guesses.
"""
import datetime as dt, hashlib, html, json, math, re, threading, time, urllib.error, urllib.parse, urllib.robotparser

WINDOW = 900      # characters around a date in which the title must appear
CLOSE = (150, 300)  # characters before and after a date in which its start time must appear
POSITION_OK = 500  # meters allowed between a venue's pin and its street address
LISTS = {'sandiegoville.com', 'sddialedin.com', 'bestdenverevents.com', 'thisweekdenver.com', 'reddit.com'}
GRACE = 7         # days a past confirmation stands while a page can't be reached


class Pages:
    """Fetches each page at most once, and only where the site allows it."""
    def __init__(self, get, excluded):
        self.get, self.excluded = get, excluded
        self.pages, self.robots, self.locks, self.lock = {}, {}, {}, threading.Lock()

    def allowed(self, url):
        host = urllib.parse.urlsplit(url).netloc.lower()
        if any(host == x or host.endswith('.' + x) for x in self.excluded):
            return False
        if host not in self.robots:
            p = urllib.robotparser.RobotFileParser()
            try:
                p.parse(self.get(f'https://{host}/robots.txt', 1).splitlines())
            except urllib.error.HTTPError as e:
                p.allow_all, p.disallow_all = e.code in (404, 410), e.code not in (404, 410)
            except Exception:
                p.disallow_all = True
            self.robots[host] = p
        return self.robots[host].can_fetch('blips-event-map', url)

    def read(self, url):
        """The page as plain lowercase text, or None if it can't or mustn't be read."""
        host = urllib.parse.urlsplit(url).netloc
        with self.lock:
            lock = self.locks.setdefault(host, threading.Lock())
        with lock:
            if url not in self.pages:
                try:
                    self.pages[url] = flatten(self.get(url, 1)) if self.allowed(url) else None
                except Exception:
                    self.pages[url] = None
            return self.pages[url]


def flatten(page):
    head = re.search(r'<title[^>]*>(.*?)</title>', page, re.S | re.I)
    page = html.unescape(page).replace('\\u002F', '/').replace('\\/', '/')
    page = re.sub(r'<style.*?</style>|<!--.*?-->', ' ', page, flags=re.S | re.I)
    page = re.sub(r'<(?!script)[^>]*?(?:datetime|content|data-date)="([^"]*)"[^>]*>', r' \1 ', page, flags=re.I)
    page = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', page)).lower().replace('\u2019', "'")
    # The page's own title goes first, so a page about one event is recognised as such.
    return f'{html.unescape(head[1]).lower() if head else ""}\x00{page}'


def dates(page, day):
    """Where a date is written on the page. A date with a different year does not count."""
    full, short = f'{day:%B}'.lower(), f'{day:%b}'.lower()
    pattern = (rf'\b(?:{full}|{short}\.?) 0?{day.day}(?:st|nd|rd|th)?\b(?!:)|\b0?{day.day} (?:{full}|{short})\b'
               rf'|{day.isoformat()}|(?<![\d/])0?{day.month}/0?{day.day}\b')
    found = []
    for m in re.finditer(pattern, page):
        year = re.match(r'[\s,/|-]{0,4}(20\d\d)', page[m.end():m.end() + 9])
        if not year or int(year[1]) == day.year:
            found.append(m.start())
    return found


def words(s):
    s = s.lower().replace('\u2019', "'").replace("'", '')
    return set([w for w in re.findall(r'[a-z0-9]+', s) if len(w) > 3] or re.findall(r'[a-z0-9]+', s))


def spots(page, title, day):
    """What is written close to the date, wherever the title appears near it too."""
    want = words(title)
    if '\x00' in page:
        head, page = page.split('\x00', 1)
        if want and all(w in head.replace("'", '') for w in want):
            want = {''}  # the whole page is about this event
    found = []
    for p in dates(page, day):
        around = page[max(0, p - WINDOW):p + WINDOW].replace("'", '')
        if want and sum(w in around for w in want) / len(want) >= .6:
            found.append(page[max(0, p - CLOSE[0]):p + CLOSE[1]])
    return found


def clock(around, hour, minute):
    h, half = hour % 12 or 12, 'p' if hour >= 12 else 'a'
    mins = rf':{minute:02d}' if minute else '(?::00)?'
    return any(re.search(rf'(?<![\d:]){h}{mins}\s?{half}\.?m|t{hour:02d}:{minute:02d}', a) for a in around)


def check_event(e, page):
    """(event with only confirmed facts, None), or (None, why it is held)."""
    e = dict(e)
    if 'from' in e:
        seen = spots(page, e['title'], dt.date.fromisoformat(e['to']))
        if not seen:
            return None, 'title and end date not found together on the linked page'
        times = re.findall(r'(\d{1,2})(?::(\d\d))?\s?([AP])M', e.get('hours', ''))
        if any(not clock([page], int(h) % 12 + (12 if p == 'P' else 0), int(m or 0)) for h, m, p in times):
            e['hours'] = 'Check hours'
    else:
        keep, seen = [], []
        for t in e['times']:
            here = spots(page, e['title'], dt.date.fromisoformat(t[:10]))
            seen += here
            if here:
                keep.append(t if 'T' not in t or clock(here, int(t[11:13]), int(t[14:16])) else t[:10])
        if not keep:
            return None, 'title and date not found together on the linked page'
        e['times'] = sorted(set(keep))
    return e, None


def fingerprint(e):
    return hashlib.sha1(json.dumps({k: v for k, v in e.items() if k != 'note'}, sort_keys=True).encode()).hexdigest()[:12]


def confirm_event(e, pages, log, today, offline):
    """Apply the gate to one hand-picked event, remembering the result in `log`."""
    if (host := urllib.parse.urlsplit(e['url']).netloc.removeprefix('www.')) in LISTS:
        return None, f'{host} is a list, not the official page'
    by_hand = e.get('confirmed')
    plain = {k: v for k, v in e.items() if k != 'confirmed'}
    if by_hand and (today - dt.date.fromisoformat(by_hand)).days <= (45 if 'from' in e else 14):
        return plain, None
    key = fingerprint(plain)
    page = None if offline else pages.read(e['url'])
    if page is not None:
        good, why = check_event(plain, page)
        if good:
            log[key] = {'on': str(today), 'facts': {k: good.get(k) for k in ('times', 'hours') if k in plain}}
        else:
            log.pop(key, None)
        return good, why
    old = log.get(key)
    if old and (today - dt.date.fromisoformat(old['on'])).days <= GRACE:
        return {k: v for k, v in {**plain, **old['facts']}.items() if v is not None}, None
    return None, 'not checked yet' if offline else 'the linked page could not be read'


# ---------- Venue positions ----------
def meters(a, b, lat, lng):
    return math.hypot((a - lat) * 111320, (b - lng) * 111320 * math.cos(math.radians(lat)))


def confirm_place(v, state, get, lock):
    """Which independent source agrees that this pin is at this address: 'census', 'map' or None."""
    q = urllib.parse.urlencode({'address': f'{v["addr"]}, {state}', 'benchmark': 'Public_AR_Current', 'format': 'json'})
    hits = json.loads(get('https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?' + q))['result']['addressMatches']
    if any(meters(h['coordinates']['y'], h['coordinates']['x'], v['lat'], v['lng']) <= POSITION_OK for h in hits):
        return 'census'
    # Stadiums, parks and campuses: look for the place itself on OpenStreetMap, by name.
    d = .02
    q = urllib.parse.urlencode({'q': v['name'], 'format': 'jsonv2', 'limit': 5, 'bounded': 1,
                                'viewbox': f'{v["lng"] - d},{v["lat"] + d},{v["lng"] + d},{v["lat"] - d}'})
    with lock:
        time.sleep(1.1)  # Nominatim asks for at most one request a second
        hits = json.loads(get('https://nominatim.openstreetmap.org/search?' + q))
    for h in hits:
        s, n, w, east = map(float, h['boundingbox'])
        inside = s <= v['lat'] <= n and w <= v['lng'] <= east
        if words(h.get('name') or '') & words(v['name']) and (inside or meters(float(h['lat']), float(h['lon']), v['lat'], v['lng']) <= POSITION_OK):
            return 'map'
    return None
