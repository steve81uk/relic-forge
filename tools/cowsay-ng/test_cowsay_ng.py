import os
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import cowsay_ng as c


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
