import io
import os
import re
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import cowsay_ng as c


class FakeStream(io.StringIO):
    def __init__(self, tty):
        super().__init__()
        self.tty = tty

    def isatty(self):
        return self.tty


class Tests(unittest.TestCase):
    def test_widths(self):
        self.assertEqual(c.sw('abc'), 3)
        self.assertEqual(c.sw(chr(0x6F22) + chr(0x5B57)), 4)
        self.assertEqual(c.sw('e' + chr(769)), 1)
        self.assertEqual(c.sw(chr(0x1F468) + chr(0x200D) + chr(0x1F469)), 2)

    def test_bubble_aligned_with_wide_chars(self):
        text = 'hello ' + chr(0x6F22) + chr(0x5B57) + ' world, this wraps nicely'
        rows = c.bubble(text, 12, False).split(c.NL)[1:-1]
        self.assertEqual(len({c.sw(r) for r in rows}), 1)

    def test_single_line_bubble(self):
        self.assertEqual(c.bubble('hi', 40, False).split(c.NL)[1], '< hi >')

    def test_think(self):
        out = c.render('hi', think=True)
        self.assertIn('( hi )', out)

    def test_cow_unescape(self):
        src = c.NL.join(['x = <<EOC;', 'a' + c.BS + c.BS + 'b', 'EOC'])
        self.assertEqual(c.parse_cow(src), 'a' + c.BS + 'b')

    def test_custom_pack(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'blob.cow'), 'w') as fh:
                fh.write(c.NL.join(['x = <<EOC;', ' $thoughts', ' ($eyes)', 'EOC']))
            old = os.environ.get('COWSAY_NG_PATH')
            os.environ['COWSAY_NG_PATH'] = d
            try:
                cr = c.load_creatures()
            finally:
                if old is None:
                    del os.environ['COWSAY_NG_PATH']
                else:
                    os.environ['COWSAY_NG_PATH'] = old
            self.assertIn('blob', cr)
            self.assertIn('(oo)', c.render('x', 'blob', creatures=cr))

    def test_control_chars_stripped(self):
        out = c.render('hi' + c.ESC + '[31m')
        self.assertNotIn(c.ESC, out)

    def test_should_animate(self):
        self.assertFalse(c.should_animate(FakeStream(False), {}))
        self.assertTrue(c.should_animate(FakeStream(True), {}))
        self.assertFalse(c.should_animate(FakeStream(True), {'NO_COLOR': '1'}))
        self.assertFalse(c.should_animate(FakeStream(True), {'TERM': 'dumb'}))

    def test_animate_final_frame_matches_static(self):
        text = 'hello ' + chr(0x6F22) + chr(0x5B57) + ' world, this wraps nicely'
        s = FakeStream(True)
        c.animate(text, out=s, sleep=lambda x: None, width=14)
        raw = s.getvalue()
        frames = re.split(re.escape(c.ESC + '[') + '[0-9]+A', raw)
        final = frames[-1].replace(c.ESC + '[K', '').replace(c.ESC + '[?25h', '')
        self.assertEqual(final.rstrip(c.NL), c.render(text, width=14))
        self.assertEqual(len({len(f.split(c.NL)) for f in frames[1:]}), 1)

    def test_animate_blinks_and_restores_cursor(self):
        s = FakeStream(True)
        c.animate('hi', out=s, sleep=lambda x: None, blinks=2)
        raw = s.getvalue()
        self.assertTrue(raw.startswith(c.ESC + '[?25l'))
        self.assertTrue(raw.endswith(c.ESC + '[?25h'))
        self.assertEqual(raw.count('(--)'), 2)

    def test_server(self):
        c.Handler.creatures = c.load_creatures()
        srv = ThreadingHTTPServer(('127.0.0.1', 0), c.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = 'http://127.0.0.1:%d' % srv.server_address[1]
        try:
            self.assertEqual(urllib.request.urlopen(base + '/healthz').read(), b'ok')
            body = urllib.request.urlopen(base + '/say?text=hi').read().decode()
            self.assertIn('< hi >', body)
        finally:
            srv.shutdown()



class CardTests(unittest.TestCase):
    def test_ibm029_codes(self):
        self.assertEqual(c.HOLLERITH['A'], ('12', '1'))
        self.assertEqual(c.HOLLERITH['J'], ('11', '1'))
        self.assertEqual(c.HOLLERITH['S'], ('0', '2'))
        self.assertEqual(c.HOLLERITH['Z'], ('0', '9'))
        self.assertEqual(c.HOLLERITH['/'], ('0', '1'))
        self.assertEqual(c.HOLLERITH['.'], ('12', '3', '8'))
        self.assertEqual(c.HOLLERITH[' '], ())

    def test_every_code_is_unique_so_a_reader_can_decode(self):
        codes = list(c.HOLLERITH.values())
        self.assertEqual(len(codes), len(set(codes)))

    def test_round_trip_through_a_card_reader(self):
        text = 'KP 2.0 QUIET. BZ -2.9 NT, WIND 350 KM/S (THE WOLF WILL KNOW?) A+B=C & D*E;'
        self.assertEqual(c.read_card(c.punch(text)), text)

    def test_lowercase_upcased_and_unknown_marked(self):
        self.assertEqual(c.card_text('moo ~ ' + chr(0x6F22)), ['MOO ? ?'])

    def test_long_messages_take_more_cards(self):
        lines = c.card_text('X' * 170)
        self.assertEqual([len(x) for x in lines], [80, 80, 10])
        self.assertEqual(c.render_cards('X' * 170).count('card 3'), 1)

    def test_terminal_card_shape(self):
        rows = c.render_card('A').split(c.NL)
        self.assertEqual(len(rows), 16)
        self.assertTrue(all(len(r) == 82 for r in rows))
        self.assertTrue(rows[2].startswith('|' + chr(0x2588)))   # row 12 punched for A
        self.assertTrue(rows[5].startswith('|' + chr(0x2588)))   # row 1 punched for A

    def test_svg_is_well_formed_with_one_hole_per_punch(self):
        import xml.etree.ElementTree as ET
        svg = c.card_svg('AB <&>')
        root = ET.fromstring(svg)
        holes = [e for e in root.iter('{http://www.w3.org/2000/svg}rect') if e.get('rx') == '1']
        expected = sum(len(c.HOLLERITH[ch]) for ch in 'AB <&>')
        self.assertEqual(len(holes), expected)

    def test_cli_card_and_svg(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'deck.svg')
            out = io.StringIO()
            import contextlib
            with contextlib.redirect_stdout(out):
                self.assertEqual(c.main(['--card', '--svg', path, 'hello', 'world']), 0)
            self.assertIn('/HELLO WORLD', out.getvalue())
            self.assertTrue(open(path, encoding='utf-8').read().startswith('<svg'))

if __name__ == '__main__':
    unittest.main()
