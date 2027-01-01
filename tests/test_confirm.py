"""python3 -m unittest discover tests   (no network needed)"""
import datetime as dt, pathlib, sys, threading, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'scripts'))
import confirm

PAGE = confirm.flatten('''<h2>Natalie Cuomo</h2><time datetime="2027-01-08">Fri, January 8, 2027</time> 7:30 PM and 9:45 PM
  Tickets $25 <p>''' + 'x ' * 1500 + '''</p><h2>Old Show</h2> January 9, 2026 8 PM <p>''' + 'x ' * 1500 + '''
  </p><h2>Winter Lights</h2> Nightly 5 PM to 9 PM through January 10, 2027. Free.''')


def ev(**k):
    return {'venue': 'v', 'cat': 'comedy', 'title': 'Natalie Cuomo', 'times': ['2027-01-08T19:30'], 'note': 'n', 'url': 'https://x.test/', **k}


class Gate(unittest.TestCase):
    def test_correct_event_is_untouched(self):
        e = ev(price='$25')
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

    def test_wrong_price_is_removed(self):
        for p in ('$5', '$2', 'Free'):
            self.assertNotIn('price', confirm.check_event(ev(price=p), PAGE)[0])

    def test_run_needs_its_end_date(self):
        run = {k: v for k, v in ev(title='Winter Lights', hours='5 PM to 9 PM', price='Free').items() if k != 'times'}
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
            # Two rooms or two shows a night at one club must all survive the merge.
            for e in cache.get('jsonld', {}).get('events', []):
                for t in e.get('times', []):
                    if t[:10] >= data['updated'][:10] and e['title'] not in held:
                        self.assertIn((e['venue'], t), shown, e['title'])


if __name__ == '__main__':
    unittest.main()
