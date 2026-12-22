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


# --- punched cards: the message on IBM 80-column cards, IBM 029 keypunch code ---
CARD_ROWS = ('12', '11', '0', '1', '2', '3', '4', '5', '6', '7', '8', '9')
_SPECIAL = {
    '&': '12', '-': '11', '/': '0 1', '.': '12 3 8', '<': '12 4 8', '(': '12 5 8', '+': '12 6 8',
    '|': '12 7 8', '!': '11 2 8', '$': '11 3 8', '*': '11 4 8', ')': '11 5 8', ';': '11 6 8',
    ',': '0 3 8', '%': '0 4 8', '_': '0 5 8', '>': '0 6 8', '?': '0 7 8',
    ':': '2 8', '#': '3 8', '@': '4 8', "'": '5 8', '=': '6 8', '"': '7 8',
}


def _hollerith():
    code = {' ': ()}
    for d in range(10):
        code[str(d)] = (str(d),)
    for i, ch in enumerate('ABCDEFGHI'):
        code[ch] = ('12', str(i + 1))
    for i, ch in enumerate('JKLMNOPQR'):
        code[ch] = ('11', str(i + 1))
    for i, ch in enumerate('STUVWXYZ'):
        code[ch] = ('0', str(i + 2))
    for ch, rows in _SPECIAL.items():
        code[ch] = tuple(rows.split())
    return code


HOLLERITH = _hollerith()
UNHOLLERITH = {rows: ch for ch, rows in HOLLERITH.items()}


def card_text(text):
    """What a keypunch would accept: upper case, one card line per 80 columns; '?' for the rest."""
    lines = []
    for line in clean(text).upper().split(NL):
        line = ''.join(ch if ch in HOLLERITH else '?' for ch in line)
        lines.extend([line[i:i + 80] for i in range(0, len(line), 80)] or [''])
    return lines


def punch(line):
    """80 columns of punched rows, e.g. 'A' -> ('12', '1')."""
    return [HOLLERITH[ch] for ch in line.ljust(80)[:80]]


def read_card(columns):
    """A card reader: punched rows back to text."""
    return ''.join(UNHOLLERITH.get(tuple(c), '?') for c in columns).rstrip()


def render_card(line, number=1):
    cols = punch(line)
    rule = '_' * 81
    out = [' ' + rule, '/' + line.ljust(80)[:80] + '|']
    for row in CARD_ROWS:
        cells = ''.join('\u2588' if row in c else (row if len(row) == 1 else ' ') for c in cols)
        out.append('|' + cells + '|')
    out.append('|' + ('cowsay-ng relic-forge  card %d' % number).center(80) + '|')
    out.append('`' + '-' * 80 + "'")
    return NL.join(out)


def render_cards(text):
    return (NL + NL).join(render_card(line, i + 1) for i, line in enumerate(card_text(text)))


def card_svg(text, colour='#efdcae'):
    """The cards as an SVG deck: true 7 3/8 x 3 1/4 inch proportions, printed digits, real hole positions."""
    lines = card_text(text)
    cw, ch, gap = 737.5, 325.0, 24.0
    x0, colw, rowh, top = 24.0, 8.75, 22.0, 52.0
    h = len(lines) * (ch + gap) + gap
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" font-family="Courier New, monospace">' % (cw + 2 * gap, h),
             '<rect width="100%" height="100%" fill="#14161c"/>']
    for n, line in enumerate(lines):
        oy = gap + n * (ch + gap)
        ox = gap
        parts.append('<g transform="translate(%g,%g)">' % (ox, oy))
        parts.append('<path d="M18 0H%g V%g H0 V18 Z" fill="%s" stroke="#b9a46e"/>' % (cw, ch, colour))
        cols = punch(line)
        for c, ch_ in enumerate(line.ljust(80)[:80]):
            if ch_ != ' ':
                parts.append('<text x="%g" y="16" font-size="10" fill="#33302a" text-anchor="middle">%s</text>'
                             % (x0 + c * colw + colw / 2, _xml(ch_)))
        xs = ' '.join('%g' % (x0 + c * colw + colw / 2) for c in range(80))
        for r, row in enumerate(CARD_ROWS):
            y = top + r * rowh
            if len(row) == 1:   # rows 0-9 are printed on the card; 12 and 11 are blank zone rows
                parts.append('<text x="%s" y="%g" font-size="7.5" fill="#b4574b" text-anchor="middle">%s</text>'
                             % (xs, y, row * 80))
            for c, rows in enumerate(cols):   # holes go on top: a punch removes the printed digit
                if row in rows:
                    parts.append('<rect x="%g" y="%g" width="5.2" height="12" rx="1" fill="#14161c"/>'
                                 % (x0 + c * colw + 1.8, y - 9))
        parts.append('<text x="%g" y="%g" font-size="9" fill="#8a7a52" text-anchor="end">cowsay-ng · relic-forge · card %d of %d</text>'
                     % (cw - 14, ch - 8, n + 1, len(lines)))
        parts.append('</g>')
    parts.append('</svg>')
    return NL.join(parts)


def _xml(ch):
    return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}.get(ch, ch)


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
    p.add_argument('--card', action='store_true', help='punch the message onto IBM 80-column cards')
    p.add_argument('--svg', metavar='FILE', help='with --card: also write the cards as an SVG image')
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
    if a.card:
        print(render_cards(text))
        if a.svg:
            with open(a.svg, 'w', encoding='utf-8') as f:
                f.write(card_svg(text))
        return 0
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
