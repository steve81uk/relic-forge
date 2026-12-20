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


if __name__ == '__main__':
    unittest.main()
