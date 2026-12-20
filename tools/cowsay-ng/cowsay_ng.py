#!/usr/bin/env python3
'''cowsay-ng: a zero-dependency, Unicode-safe, cloud-ready cowsay.'''
import argparse
import colorsys
import json
import os
import random
import re
import sys
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

__version__ = '0.1.0'
NL = chr(10)
BS = chr(92)
ESC = chr(27)
QUOTES = chr(34) + chr(39)

BUILTIN = {
    'cow': '''
        $thoughts   ^__^
         $thoughts  ($eyes)$bs_______
            (__)$bs       )$bs/$bs
              $tongue||----w |
                ||     ||
''',
    'cat': '''
    $thoughts
     $thoughts  /$bs_/$bs
      ( $eyes )
       > ^ <
''',
    'ghost': '''
   $thoughts
    $thoughts  .-----.
      /  $eyes  $bs
     |        |
     |        |
     '/$bs/$bs/$bs/$bs'
''',
}

MOODS = {
    'default': ('oo', '  '),
    'dead': ('xx', 'U '),
    'greedy': ('$$', '  '),
    'stoned': ('**', 'U '),
    'wired': ('OO', '  '),
    'tired': ('--', '  '),
    'young': ('..', '  '),
}


def cw(ch):
    '''Display width of one character: 0, 1 or 2 columns.'''
    o = ord(ch)
    if o == 0x200D or 0xFE00 <= o <= 0xFE0F or 0x1F3FB <= o <= 0x1F3FF:
        return 0
    if unicodedata.combining(ch) or unicodedata.category(ch) in ('Mn', 'Me', 'Cf'):
        return 0
    if unicodedata.east_asian_width(ch) in ('W', 'F') or 0x1F300 <= o <= 0x1FAFF:
        return 2
    return 1


def sw(s):
    '''Display width of a string, treating ZWJ emoji sequences as one glyph.'''
    total = 0
    joined = False
    for ch in s:
        if joined:
            joined = False
            if cw(ch) == 2:
                continue
        if ord(ch) == 0x200D:
            joined = True
            continue
        total += cw(ch)
    return total


def chunks(word, width):
    parts, cur, w = [], '', 0
    for ch in word:
        c = cw(ch)
        if w + c > width and cur:
            parts.append(cur)
            cur, w = '', 0
        cur += ch
        w += c
    if cur:
        parts.append(cur)
    return parts


def wrap_line(line, width):
    lines, cur = [], ''
    for word in line.split(' '):
        pieces = chunks(word, width) if sw(word) > width else [word]
        for piece in pieces:
            if not cur:
                cur = piece
            elif sw(cur) + 1 + sw(piece) <= width:
                cur += ' ' + piece
            else:
                lines.append(cur)
                cur = piece
    lines.append(cur)
    return lines


def bubble(text, width, think):
    raw = text.split(NL) if text else ['']
    lines = [piece for para in raw for piece in wrap_line(para, width)]
    w = max(sw(x) for x in lines)
    out = [' ' + '_' * (w + 2)]
    for i, x in enumerate(lines):
        if think:
            left, right = '(', ')'
        elif len(lines) == 1:
            left, right = '<', '>'
        elif i == 0:
            left, right = '/', BS
        elif i == len(lines) - 1:
            left, right = BS, '/'
        else:
            left, right = '|', '|'
        out.append(left + ' ' + x + ' ' * (w - sw(x)) + ' ' + right)
    out.append(' ' + '-' * (w + 2))
    return NL.join(out)


def parse_cow(src):
    '''Read a classic .cow file (Perl heredoc) or fall back to plain art.'''
    lines = src.split(NL)
    for i, line in enumerate(lines):
        if '<<' in line:
            tag = line.split('<<', 1)[1].strip().strip(';').strip(QUOTES)
            body = []
            for nxt in lines[i + 1:]:
                if nxt.strip() == tag:
                    break
                body.append(nxt)
            return NL.join(body).replace(BS + BS, BS).replace(BS + '@', '@')
    return src


def pack_dirs():
    dirs = []
    env = os.environ.get('COWSAY_NG_PATH')
    if env:
        dirs += [p for p in env.split(os.pathsep) if p]
    cfg = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    dirs.append(os.path.join(cfg, 'cowsay-ng'))
    dirs.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'packs'))
    return dirs


def load_creatures():
    creatures = dict(BUILTIN)
    for d in reversed(pack_dirs()):
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            stem, ext = os.path.splitext(name)
            if ext in ('.cow', '.txt'):
                with open(os.path.join(d, name), encoding='utf-8') as fh:
                    creatures[stem] = parse_cow(fh.read())
    return creatures


def clean(text):
    text = text.replace(chr(9), '    ')
    return ''.join(ch for ch in text if ch == NL or (ch >= ' ' and ch != chr(127)))


def render(text, creature='cow', think=False, mood='default', eyes=None,
           tongue=None, width=40, creatures=None):
    creatures = creatures or load_creatures()
    if creature not in creatures:
        raise KeyError(creature)
    e, t = MOODS[mood]
    vals = {
        'thoughts': 'o' if think else BS,
        'eyes': (eyes or e)[:2].ljust(2),
        'tongue': (tongue or t)[:2].ljust(2),
        'bs': BS,
    }
    art = re.sub('[$][{]?(thoughts|eyes|tongue|bs)[}]?',
                 lambda m: vals[m.group(1)], creatures[creature].strip(NL))
    return bubble(clean(text).rstrip(NL), width, think) + NL + art


def rainbow(s):
    out, col = [], 0
    for ch in s:
        if ch == NL:
            out.append(ch)
            col = 0
            continue
        r, g, b = [int(x * 255) for x in colorsys.hsv_to_rgb((col * 0.03) % 1, 0.8, 1)]
        out.append(ESC + '[38;2;%d;%d;%dm' % (r, g, b) + ch)
        col += cw(ch)
    return ''.join(out) + ESC + '[0m'


def should_animate(stream=None, env=None):
    stream = stream or sys.stdout
    env = os.environ if env is None else env
    return stream.isatty() and 'NO_COLOR' not in env and env.get('TERM') != 'dumb'


def animate(text, out=None, sleep=time.sleep, cps=40, blinks=2, **kw):
    out = out or sys.stdout
    width = kw.get('width', 40)
    lines = [p for para in clean(text).rstrip(NL).split(NL) for p in wrap_line(para, width)]
    flat = NL.join(lines)
    total = len(flat)
    state = {'h': 0}

    def frame(k, blink=False):
        shown = ''.join(ch if (ch == NL or i < k) else chr(160) for i, ch in enumerate(flat))
        opts = dict(kw)
        if blink:
            opts['eyes'] = '--'
        return render(shown, **opts)

    def draw(s):
        rows = s.split(NL)
        if state['h']:
            out.write(ESC + '[%dA' % state['h'])
        out.write(NL.join(r + ESC + '[K' for r in rows) + NL)
        out.flush()
        state['h'] = len(rows)

    step = max(1, total // 120)
    out.write(ESC + '[?25l')
    try:
        for k in range(0, total + 1, step):
            draw(frame(k))
            sleep(step / float(cps))
        for _ in range(blinks):
            draw(frame(total))
            sleep(0.6)
            draw(frame(total, True))
            sleep(0.12)
        draw(frame(total))
    finally:
        out.write(ESC + '[?25h')
        out.flush()


class Handler(BaseHTTPRequestHandler):
    creatures = None

    def _send(self, code, body, ctype='text/plain; charset=utf-8'):
        data = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == '/healthz':
            return self._send(200, 'ok')
        if u.path == '/creatures':
            return self._send(200, json.dumps(sorted(self.creatures)), 'application/json')
        if u.path in ('/', '/say', '/think'):
            try:
                out = render(q.get('text', 'moo')[:2000], q.get('creature', 'cow'),
                             u.path == '/think', q.get('mood', 'default'),
                             width=max(10, min(int(q.get('width', 40)), 120)),
                             creatures=self.creatures)
            except (KeyError, ValueError):
                return self._send(400, 'bad request')
            if q.get('format') == 'json':
                return self._send(200, json.dumps({'output': out}), 'application/json')
            return self._send(200, out + NL)
        return self._send(404, 'not found')


def serve(host, port, creatures):
    Handler.creatures = creatures
    print('cowsay-ng listening on %s:%d' % (host, port), flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


def main(argv=None):
    p = argparse.ArgumentParser(prog='cowsay-ng', description=__doc__)
    p.add_argument('message', nargs='*')
    p.add_argument('-t', '--think', action='store_true')
    p.add_argument('-c', '--creature', default='cow')
    p.add_argument('-m', '--mood', default='default', choices=sorted(MOODS))
    p.add_argument('-e', '--eyes')
    p.add_argument('-T', '--tongue')
    p.add_argument('-W', '--width', type=int, default=40)
    p.add_argument('-l', '--list', action='store_true')
    p.add_argument('-r', '--random', action='store_true')
    p.add_argument('--rainbow', action='store_true')
    p.add_argument('--animate', action='store_true', help='type the bubble out and blink (TTY only)')
    p.add_argument('--serve', action='store_true', help='run as an HTTP service (uses $PORT)')
    p.add_argument('--host', default='0.0.0.0')
    p.add_argument('--port', type=int, default=int(os.environ.get('PORT', '8080')))
    p.add_argument('--version', action='version', version=__version__)
    a = p.parse_args(argv)
    creatures = load_creatures()
    if a.list:
        print(NL.join(sorted(creatures)))
        return 0
    if a.serve:
        serve(a.host, a.port, creatures)
        return 0
    if a.message:
        text = ' '.join(a.message)
    elif not sys.stdin.isatty():
        text = sys.stdin.read()
    else:
        text = 'moo'
    name = random.choice(sorted(creatures)) if a.random else a.creature
    if name not in creatures:
        print('unknown creature: ' + name, file=sys.stderr)
        return 2
    out = render(text, name, a.think, a.mood, a.eyes, a.tongue, a.width, creatures)
    if a.animate and should_animate():
        animate(text, creature=name, think=a.think, mood=a.mood, eyes=a.eyes,
                tongue=a.tongue, width=a.width, creatures=creatures)
        return 0
    if a.rainbow and sys.stdout.isatty() and 'NO_COLOR' not in os.environ:
        out = rainbow(out)
    print(out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
