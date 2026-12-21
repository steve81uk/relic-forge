# cowsay-ng

A zero-dependency, Unicode-safe, cloud-ready cowsay.

## CLI

    python cowsay_ng.py hello world
    echo 'moo' | python cowsay_ng.py -c cat --mood tired
    python cowsay_ng.py -t --rainbow 'thinking...'
    python cowsay_ng.py --animate 'hello there'
    python cowsay_ng.py --list

## Animation

The --animate flag types the bubble out character by character, then makes the creature blink twice. The bubble keeps its final size from the first frame, so nothing jumps around. It falls back to plain static output when stdout is not a terminal, when NO_COLOR is set, or when TERM is dumb. Animation takes priority over --rainbow for now.

## Punched cards

`--card` punches the message onto IBM 80-column cards in the IBM 029 keypunch code, one card per
80 characters, upper case as a keypunch would, `?` for anything it has no code for. `--svg FILE`
also draws the deck at true 7 3/8 x 3 1/4 inch proportions, with the printed digit rows and the
holes in their real positions. `read_card()` is the card reader, and the tests read every card back.

    python cowsay_ng.py --card 'KP 2.0 QUIET. THE WOLF WILL KNOW.' --svg deck.svg

![Two punched cards](docs/card.svg)

The same cards are the theme of [relicmix](https://github.com/steve81uk/relicmix)'s Punched-Card
Observatory, which runs on live space weather from the Yggdrasil observatory.

## Unicode safety

Wide characters (CJK, emoji, ZWJ sequences) and combining marks are measured by display width, so bubbles stay aligned. Control characters are stripped from input, which blocks terminal escape injection.

## Custom packs

Drop .cow or .txt files into any of these folders. Later entries override earlier ones, and packs override built-ins.

- Folders listed in COWSAY_NG_PATH (separated like PATH)
- ~/.config/cowsay-ng/
- the packs/ folder next to the script

Classic .cow files work as they are. Plain art files can use the placeholders $thoughts, $eyes, $tongue and $bs (a backslash).

## Cloud

Run as a stateless HTTP service. It reads the PORT variable, so it works on Cloud Run, Fly.io, Render and Heroku-style hosts.

    python cowsay_ng.py --serve
    docker build -t cowsay-ng . && docker run -p 8080:8080 cowsay-ng

Endpoints:

- GET /say?text=hi&creature=cat&mood=dead&width=30
- GET /think?text=hmm
- GET /creatures
- GET /healthz
- Add format=json for a JSON response.

Mount custom packs in the container and set COWSAY_NG_PATH to use them.

## Tests

    python -m unittest -v
