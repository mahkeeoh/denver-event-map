"""python3 -m unittest discover tests   (no network needed)"""
import datetime as dt, pathlib, sys, threading, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'scripts'))
import confirm, update

PAGE = confirm.flatten('''<h2>Natalie Cuomo</h2><time datetime="2027-01-08">Fri, January 8, 2027</time> 7:30 PM and 9:45 PM
  Tickets $25 <p>''' + 'x ' * 1500 + '''</p><h2>Old Show</h2> January 9, 2026 8 PM <p>''' + 'x ' * 1500 + '''
  </p><h2>Winter Lights</h2> Nightly 5 PM to 9 PM through January 10, 2027. Free.''')


def ev(**k):
    return {'venue': 'v', 'cat': 'comedy', 'title': 'Natalie Cuomo', 'times': ['2027-01-08T19:30'], 'note': 'n', 'url': 'https://x.test/', **k}


class Gate(unittest.TestCase):
    def test_correct_event_is_untouched(self):
        e = ev()
        self.assertEqual(confirm.check_event(e, PAGE), (e, None))

    def test_wrong_date_is_held(self):
        self.assertIsNone(confirm.check_event(ev(times=['2027-01-07T19:30']), PAGE)[0])

    def test_last_years_page_is_held(self):
        self.assertIsNone(confirm.check_event(ev(title='Old Show', times=['2027-01-09T20:00']), PAGE)[0])

    def test_invented_event_is_held(self):
        self.assertIsNone(confirm.check_event(ev(title='Moonlight Taco Parade'), PAGE)[0])

    def test_title_far_from_date_is_held(self):
        self.assertIsNone(confirm.check_event(ev(title='Winter Lights'), PAGE)[0])

    def test_wrong_time_becomes_date_only(self):
        self.assertEqual(confirm.check_event(ev(times=['2027-01-08T20:00']), PAGE)[0]['times'], ['2027-01-08'])

    def test_only_confirmed_dates_survive(self):
        good = confirm.check_event(ev(times=['2027-01-08T21:45', '2027-01-09T21:45']), PAGE)[0]
        self.assertEqual(good['times'], ['2027-01-08T21:45'])

    def test_run_needs_its_end_date(self):
        run = {k: v for k, v in ev(title='Winter Lights', hours='5 PM to 9 PM').items() if k != 'times'}
        good = {**run, 'from': '2027-01-01', 'to': '2027-01-10'}
        self.assertEqual(confirm.check_event(good, PAGE), (good, None))
        self.assertIsNone(confirm.check_event({**good, 'to': '2027-01-17'}, PAGE)[0])
        self.assertEqual(confirm.check_event({**good, 'hours': '4 PM to 9 PM'}, PAGE)[0]['hours'], 'Check hours')

    def test_unreadable_page_uses_recent_confirmation_only(self):
        class Down:
            def read(self, url): return None
        e, day = ev(), dt.date(2027, 1, 5)
        log = {confirm.fingerprint(e): {'on': '2027-01-02', 'facts': {'times': e['times']}}}
        self.assertEqual(confirm.confirm_event(e, Down(), log, day, False)[0], e)
        self.assertIsNone(confirm.confirm_event(e, Down(), log, day + dt.timedelta(9), False)[0])
        self.assertIsNone(confirm.confirm_event(ev(times=['2027-01-09']), Down(), log, day, False)[0])

    def test_excluded_sites_are_never_fetched(self):
        def get(*a): raise AssertionError('fetched')
        self.assertIsNone(confirm.Pages(get, ['westword.com']).read('https://www.westword.com/x'))

    def test_misplaced_pin_is_refused(self):
        census = '{"result":{"addressMatches":[{"coordinates":{"x":-104.99016,"y":39.74425}}]}}'
        get = lambda u, *a: census if 'census' in u else '[]'
        v = {'name': 'Paramount', 'addr': '1621 Glenarm Pl', 'lat': 39.74425, 'lng': -104.99016}
        self.assertEqual(confirm.confirm_place(v, 'CO', get, threading.Lock()), 'census')
        self.assertIsNone(confirm.confirm_place({**v, 'lat': 39.76}, 'CO', get, threading.Lock()))


    def test_time_must_be_next_to_its_date(self):
        page = confirm.flatten('<title>Elf</title>' + 'Jan 2, 2027 2:00 pm ' + 'x ' * 400 + ' Jan 3, 2027 6:30 pm')
        e = ev(title='Elf', times=['2027-01-02T14:00', '2027-01-03T14:00'])
        self.assertEqual(confirm.check_event(e, page)[0]['times'], ['2027-01-02T14:00', '2027-01-03'])

    def test_lists_are_not_official_pages(self):
        good, why = confirm.confirm_event(ev(url='https://www.sandiegoville.com/x', confirmed='2027-01-01'), None, {}, dt.date(2027, 1, 1), False)
        self.assertIsNone(good)
        self.assertIn('not the official page', why)


class Calendars(unittest.TestCase):
    """Reading venue calendars written as text."""
    def test_dates(self):
        now, day = dt.date(2026, 12, 30), dt.date(2027, 1, 8)
        for s in ('Fri, Jan 8', 'FRI JAN 8', 'January 8, 2027', '01/08/2027', '1.8.27', '01/08'):
            self.assertEqual(update.when_is(s, now), day, s)
        self.assertIsNone(update.when_is('Sat, Jan 8', now))  # the weekday disagrees, so it is some other year
        self.assertEqual([update.clock24(s) for s in ('8pm', '12:30 AM', '12 PM', 'late')], ['20:00', '00:30', '12:00', ''])

    def test_titles(self):
        for raw, want in {'Bowie Bash! Only $5!': 'Bowie Bash', 'January 2': '', 'Bar None Presents: We Belong': 'We Belong',
                          'Johnny Sapphire presents CITY': 'Johnny Sapphire presents CITY', '80\u2019S Fest': '80\u2019s Fest', 'Booty w/DJ Dimitri $15': 'Booty w/DJ Dimitri'}.items():
            self.assertEqual(update.tidy(raw), want)
        long = 'Total Distortion (Social D Tribute), Lioneer (Emo Covers), Morning View (Incubus Tribute)'
        self.assertEqual(update.headline(long), ('Total Distortion', 'Social D Tribute, Lioneer (Emo Covers), Morning View (Incubus Tribute)'))

    def test_listing(self):
        page = '<a href="/calendar/wide">Sat, Jan 2 - 4:30 PM to 7:00 PM</a> <a href="/calendar/wide">Wide &amp; High</a> INFO <b>Sun, Jan 3 - 8:00 PM</b> Karaoke INFO'
        site = {'url': 'https://v.test/', 'venue': 'mix', 'cat': 'music', 'pattern': r'(?P<date>\w{3}, \w{3} \d+) - (?P<time>[\d:]+ [AP]M)(?: to [\d:]+ [AP]M)? (?P<title>.+?) INFO'}
        real, update.get = update.get, lambda url: page
        try:
            got = update.listing({}, {'listing': [site]}, dt.date(2027, 1, 1), dt.date(2027, 1, 11))
            self.assertRaises(ValueError, update.listing, {}, {'listing': [{**site, 'pattern': '(?P<title>nothing like this)'}]}, dt.date(2027, 1, 1), dt.date(2027, 1, 11))
        finally:
            update.get = real
        self.assertEqual(got, [{'cat': 'music', 'title': 'Wide & High', 'times': ['2027-01-02T16:30'], 'url': 'https://v.test/calendar/wide', 'place': {'id': 'mix'}}])


class Published(unittest.TestCase):
    """Checks on the files the site reads."""
    def test_published_cities(self):
        import json
        root = pathlib.Path(__file__).resolve().parent.parent
        for cid in json.loads((root / 'data/cities.json').read_text()):
            data = json.loads((root / f'data/{cid}.json').read_text())
            cache = json.loads((root / f'sources/{cid}/feeds-cache.json').read_text())['feeds']
            held = {h['title'] for h in json.loads((root / f'sources/{cid}/held.json').read_text())}
            shown = {(e['venue'], t) for e in data['events'] for t in e.get('times', [])}
            for e in data['events']:
                self.assertIn(e['venue'], data['venues'])
                self.assertTrue(e['url'].startswith('https://'))
                self.assertNotIn('price', e)
                self.assertFalse(any(x in e['url'] for x in confirm.LISTS), e['url'])
            # Two rooms or two shows a night at one club must all survive the merge.
            for e in [e for name, f in cache.items() if name.startswith('jsonld') for e in f['events']]:
                for t in e.get('times', []):
                    if t[:10] >= data['updated'][:10] and e['title'] not in held:
                        self.assertIn((e['venue'], t), shown, e['title'])


if __name__ == '__main__':
    unittest.main()
