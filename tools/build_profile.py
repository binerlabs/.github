"""Builds profile/README.md and its SVG art.

Usage: python3 tools/build_profile.py path/to/Montserrat[wght].ttf
Needs fonttools and uharfbuzz.

To add an app, put its square App Store icon in tools/art/<slug>-icon.png,
add it to APPS and BANNER, and run this again. If transparent mascot art exists,
put it in tools/art/<slug>-mascot.png and set its display height in APPS.
"""
import base64
import hashlib
import html
import io
import struct
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "tools" / "art"
OUT = ROOT / "profile" / "assets"
RAW = "https://raw.githubusercontent.com/binerlabs/.github/main/profile/assets"

# Everything on the page comes from the lists below. Run this script again after changing them.

# Keep the featured app first. When the number of cards is odd, it gets the wide card.
# Listings and icons come from the studio's live App Store catalog.
APPS = [
    dict(slug="upbee", name="Upbee", category="Health & Fitness",
         problem="It's easy to hit snooze half asleep.",
         answer="Wake up with a mission. Alarms require Upbee Pro.",
         link="https://apps.apple.com/us/app/upbee-alarm-clock-missions/id6840458378",
         colours=("#FFC24C", "#F49A00"), ink="#2E1F00"),
    dict(slug="raftly", name="Raftly", category="Lifestyle",
         problem="It's hard to make time to talk when life gets busy.",
         answer="Answer the same daily question as your partner, then talk it over in private.",
         link="https://apps.apple.com/us/app/raftly-questions-for-couples/id6832228041",
         colours=("#BC454D", "#85262F"), ink="#FFFFFF", mascot=212),
    dict(slug="runbloom", name="Runbloom", category="Health & Fitness",
         problem="Keeping up a running habit can get harder after the first few runs.",
         answer="Grow a plant every time you log a run. Requires Runbloom Pro.",
         link="https://apps.apple.com/us/app/runbloom-running-tracker/id6833698616",
         colours=("#218A4B", "#125634"), ink="#FFFFFF", mascot=222),
    dict(slug="steadylist", name="Steadylist", category="Productivity",
         problem="A scattered to-do list makes it hard to plan your day.",
         answer="Speak, type or scan tasks into a daily plan. Requires a subscription.",
         link="https://apps.apple.com/us/app/steadylist-ai-voice-to-do-list/id6839992707",
         colours=("#21664E", "#124635"), ink="#FFFFFF"),
    dict(slug="hypedeck", name="HypeDeck", category="Games",
         problem="A get-together needs a game anyone can join right away.",
         answer="Hold your phone to your forehead and guess the clues your friends act out.",
         link="https://apps.apple.com/us/app/hypedeck-charades-party-game/id6832456799",
         colours=("#FFD447", "#FFAA1D"), ink="#2E1F00", mascot=218),
]
# Left to right in the banner. Every slug in APPS goes here too.
BANNER = ["hypedeck", "raftly", "upbee", "runbloom", "steadylist"]

# Recount iPad compatibility and distinct supported languages when the catalog changes.
STATS = [
    (str(len(APPS)), "live App Store apps"),
    ("4", "apps for iPad"),
    ("44", "languages across our apps"),
    ("1", "founder"),
]
STAGES = [
    ("Problem", "Pick something people struggle with."),
    ("Design", "Shape the look, voice and flow."),
    ("Build", "Write it in native Swift, with its backend."),
    ("Test", "Audit it and run automated tests."),
    ("Launch", "Set up cloud, payments and the release."),
    ("Localize", "Translate the app and its listing."),
]
HEADLINE = "We build products that solve everyday problems"
INTRO = ("Biner Labs is an independent app studio in Jakarta. "
         "We build native apps for iPhone and iPad with Swift and SwiftUI.")
PROCESS = ("Every product follows the same 22 steps, from the first brief to App Store listings. "
           "A release has to pass automated tests before it goes out.")
FOUNDER = ("ranggabiner", "https://github.com/ranggabiner")
NARROW = "(max-width: 700px)"


def num(value):
    return f"{value:.1f}".rstrip("0").rstrip(".")


class Face:
    """One weight of the font, drawn as outlines so every viewer sees the same text."""

    def __init__(self, font, face, weight):
        location = {"wght": weight}
        self.shaper = hb.Font(face)
        self.shaper.set_variations(location)
        self.upm = face.upem
        self.glyphs = font.getGlyphSet(location=location)
        self.order = font.getGlyphOrder()

    def shape(self, text):
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(self.shaper, buffer)
        return buffer.glyph_infos, buffer.glyph_positions

    def width(self, text, size, tracking=0):
        advances = [p.x_advance for p in self.shape(text)[1]]
        return sum(advances) * size / self.upm + tracking * (len(advances) - 1)

    def path(self, text, x, y, size, fill, opacity=1, tracking=0):
        scale = size / self.upm
        pen = SVGPathPen(self.glyphs, ntos=num)
        for info, pos in zip(*self.shape(text)):
            moved = TransformPen(pen, (scale, 0, 0, -scale, x + pos.x_offset * scale, y - pos.y_offset * scale))
            self.glyphs[self.order[info.codepoint]].draw(moved)
            x += pos.x_advance * scale + tracking
        return f'<path fill="{fill}" fill-opacity="{opacity}" d="{pen.getCommands()}"/>'

    def wrap(self, text, size, limit):
        lines = [""]
        for word in text.split():
            trial = f"{lines[-1]} {word}".strip()
            if lines[-1] and self.width(trial, size) > limit:
                lines.append(word)
            else:
                lines[-1] = trial
        return lines

    def centred(self, text, middle, y, size, fill, opacity=1, tracking=0):
        return self.path(text, middle - self.width(text, size, tracking) / 2, y, size, fill, opacity, tracking)

    def fit(self, text, size, limit, lines):
        wrapped = self.wrap(text, size, limit)
        if len(wrapped) > lines:
            raise ValueError(f"Too long for {lines} lines: {text}")
        return wrapped


def png(name):
    data = (ART / name).read_bytes()
    width, height = struct.unpack(">II", data[16:24])
    return "data:image/png;base64," + base64.b64encode(data).decode(), width, height


def svg(width, height, label, body, pad_x=0, pad_y=0):
    outer_w, outer_h = width + 2 * pad_x, height + 2 * pad_y
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-pad_x} {-pad_y} {outer_w} {outer_h}" '
            f'width="{outer_w}" height="{outer_h}" role="img"><title>{html.escape(label)}</title>{body}</svg>\n')


def banner(bold, light, medium, narrow):
    width, height = (836, 600) if narrow else (1280, 500)
    floor = height - 42
    size, baseline = (112, 150) if narrow else (100, 126)
    total = bold.width("BINER", size) + light.width("LABS", size)
    left = (width - total) / 2
    words = bold.path("BINER", left, baseline, size, "#FFFFFF") + light.path(
        "LABS", left + bold.width("BINER", size), baseline, size, "#FFFFFF")
    if narrow:
        words += medium.centred("INDEPENDENT APP STUDIO", width / 2, 218, 38, "#BFDDFF", tracking=6)
        words += medium.centred("FOR APPLE PLATFORMS", width / 2, 272, 38, "#BFDDFF", tracking=6)
    else:
        words += medium.centred("INDEPENDENT APP STUDIO FOR APPLE PLATFORMS", width / 2, 180, 25, "#BFDDFF", tracking=6)

    apps = {app["slug"]: app for app in APPS}
    scale, margin = (0.66, 26) if narrow else (1, 50)
    sprites = []
    for slug in BANNER:
        mascot = apps[slug].get("mascot")
        uri, w, h = png(f'{slug}-{"mascot" if mascot else "icon"}.png')
        tall = (mascot or 182) * scale
        sprites.append((slug, uri, w * tall / h, tall, mascot))
    gap = (width - 2 * margin - sum(sprite[2] for sprite in sprites)) / (len(sprites) - 1)
    x, shadows, artwork = margin, "", ""
    for index, (slug, uri, w, h, mascot) in enumerate(sprites):
        delay = num(-0.65 * index)
        y = floor - h
        shadows += (f'<ellipse class="shadow" style="animation-delay:{delay}s" cx="{num(x + w / 2)}" cy="{floor + 6}" '
                    f'rx="{num(w * 0.34)}" ry="9" fill="#000" fill-opacity=".5"/>')
        image = (f'<image href="{uri}" x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}"/>'
                 if mascot else rounded_icon(slug, uri, x, y, h, "#FFFFFF"))
        artwork += f'<g class="bob" style="animation-delay:{delay}s">{image}</g>'
        x += w + gap

    stars = ""
    for index, (sx, sy, r) in enumerate([(188, 96, 13), (322, 150, 7), (226, 216, 5), (1010, 70, 8),
                                          (1130, 150, 13), (930, 222, 5), (110, 180, 6)]):
        sx = round(sx * width / 1280)
        stars += (f'<path class="twinkle" style="animation-delay:{num(-0.45 * index)}s" fill="#CDE6FF" '
                  f'd="M{sx} {sy - r}Q{sx} {sy} {sx + r} {sy}Q{sx} {sy} {sx} {sy + r}'
                  f'Q{sx} {sy} {sx - r} {sy}Q{sx} {sy} {sx} {sy - r}Z"/>')

    body = f"""<style>
.bob{{animation:bob 3.2s ease-in-out infinite}}
.shadow{{animation:shadow 3.2s ease-in-out infinite;transform-box:fill-box;transform-origin:center}}
.twinkle{{animation:twinkle 3.6s ease-in-out infinite;transform-box:fill-box;transform-origin:center}}
.glow-a{{animation:drift-a 11s ease-in-out infinite alternate}}
.glow-b{{animation:drift-b 13s ease-in-out infinite alternate}}
@keyframes bob{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-14px)}}}}
@keyframes shadow{{0%,100%{{transform:scale(1);opacity:1}}50%{{transform:scale(.78);opacity:.6}}}}
@keyframes twinkle{{0%,100%{{opacity:.15;transform:scale(.6)}}50%{{opacity:1;transform:scale(1)}}}}
@keyframes drift-a{{to{{transform:translate(150px,60px)}}}}
@keyframes drift-b{{to{{transform:translate(-170px,-50px)}}}}
@media (prefers-reduced-motion:reduce){{.bob,.shadow,.twinkle,.glow-a,.glow-b{{animation:none}}}}
</style>
<defs>
<linearGradient id="sky" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2A507C"/><stop offset=".4" stop-color="#142945"/><stop offset=".75" stop-color="#08101D"/><stop offset="1" stop-color="#03060C"/></linearGradient>
<radialGradient id="blue-a"><stop offset="0" stop-color="#4F9AE6" stop-opacity=".8"/><stop offset="1" stop-color="#4F9AE6" stop-opacity="0"/></radialGradient>
<radialGradient id="blue-b"><stop offset="0" stop-color="#7BC0FF" stop-opacity=".75"/><stop offset="1" stop-color="#7BC0FF" stop-opacity="0"/></radialGradient>
<clipPath id="frame"><rect width="{width}" height="{height}" rx="36"/></clipPath>
</defs>
<g clip-path="url(#frame)"><rect width="{width}" height="{height}" fill="url(#sky)"/>
<circle class="glow-a" cx="40" cy="0" r="340" fill="url(#blue-a)"/>
<circle class="glow-b" cx="{width - 20}" cy="{height + 10}" r="360" fill="url(#blue-b)"/>
{stars}{words}{shadows}{artwork}</g>"""
    return svg(width, height, "Biner Labs. Independent app studio for Apple platforms.", body)


def panel(x, y, width, height):
    return (f'<rect x="{num(x)}" y="{num(y)}" width="{num(width)}" height="{num(height)}" rx="32" fill="url(#navy)" '
            'stroke="#32639C" stroke-width="2"/>')


NAVY = ('<defs><linearGradient id="navy" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1B375C"/>'
        '<stop offset="1" stop-color="#070F1C"/></linearGradient></defs>')


def stats(bold, medium, narrow):
    columns = 2 if narrow else len(STATS)
    width, gap, tall = (820 if narrow else 1664), 16, 222
    across = (width - gap * (columns - 1)) / columns
    rows = (len(STATS) + columns - 1) // columns
    body = NAVY
    for index, (value, label) in enumerate(STATS):
        x, y = (index % columns) * (across + gap), (index // columns) * (tall + gap)
        middle = x + across / 2
        lines = medium.fit(label, 28, across - 48, 2)
        body += panel(x + 1, y + 1, across - 2, tall - 2) + bold.centred(value, middle, y + 106, 84, "#FFFFFF")
        for row, line in enumerate(lines):
            body += medium.centred(line, middle, y + 154 + 36 * row, 28, "#A9CFF7")
    label = ". ".join(f"{value} {text}" for value, text in STATS)
    return svg(width, rows * tall + gap * (rows - 1), label, body, pad_x=8, pad_y=4)


def pipeline(bold, medium, narrow):
    body = NAVY
    motion = "translate(0,660px)" if narrow else "translate(1386.7px,0)"
    body += ('<style>.pulse{animation:flow 7s linear infinite}'
             f'@keyframes flow{{0%{{transform:translate(0,0);opacity:0}}8%,92%{{opacity:1}}100%{{transform:{motion};opacity:0}}}}'
             '@media (prefers-reduced-motion:reduce){.pulse{display:none}}</style>')
    if narrow:
        width, height, step = 820, 132 * len(STAGES) + 16, 132
        body += panel(1, 1, width - 2, height - 2)
        body += f'<path d="M76 74V{74 + step * (len(STAGES) - 1)}" stroke="#3F78B8" stroke-width="4"/>'
        body += '<circle class="pulse" cx="76" cy="74" r="11" fill="#9FD0FF"/>'
    else:
        width, height = 1664, 306
        column = width / len(STAGES)
        body += panel(1, 1, width - 2, height - 2)
        body += f'<path d="M{num(column / 2)} 78H{num(width - column / 2)}" stroke="#3F78B8" stroke-width="4"/>'
        body += f'<circle class="pulse" cx="{num(column / 2)}" cy="78" r="11" fill="#9FD0FF"/>'
    for index, (title, text) in enumerate(STAGES):
        x, y = (76, 74 + 132 * index) if narrow else (width / len(STAGES) * (index + 0.5), 78)
        body += f'<circle cx="{num(x)}" cy="{y}" r="36" fill="#12294A" stroke="#6FB2FF" stroke-width="3"/>'
        body += bold.centred(str(index + 1), x, y + 11, 31, "#FFFFFF")
        if narrow:
            body += bold.path(title, 144, y - 8, 36, "#FFFFFF")
            body += medium.path(medium.fit(text, 28, 640, 1)[0], 144, y + 34, 28, "#A9CFF7")
        else:
            body += bold.centred(title, x, 166, 31, "#FFFFFF")
            for row, line in enumerate(medium.fit(text, 24, width / len(STAGES) - 28, 3)):
                body += medium.centred(line, x, 208 + 32 * row, 24, "#A9CFF7")
    label = " ".join(f"{index + 1}. {title}: {text}" for index, (title, text) in enumerate(STAGES))
    return svg(width, height, label, body, pad_x=8, pad_y=4)


def arrow(x, ink):
    return (f'<path d="M{x} 62l24-24m-20 0h20v20" fill="none" stroke="{ink}" stroke-opacity=".75" '
            'stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>')


def rounded_icon(slug, uri, x, y, size, ink):
    box = f'x="{num(x)}" y="{num(y)}" width="{num(size)}" height="{num(size)}"'
    radius = round(size * 0.233)
    return (f'<clipPath id="icon-{slug}"><rect {box} rx="{radius}"/></clipPath>'
            f'<image href="{uri}" {box} clip-path="url(#icon-{slug})"/>'
            f'<rect {box} rx="{radius}" fill="none" stroke="{ink}" stroke-opacity=".22" stroke-width="3"/>')


def icon(slug, x, y, size, ink):
    return rounded_icon(slug, png(f"{slug}-icon.png")[0], x, y, size, ink)


def pills(bold, labels, x, y, ink):
    drawn = ""
    for label in labels:
        text = label.upper()
        across = bold.width(text, 20, 1) + 34
        drawn += (f'<rect x="{num(x)}" y="{y}" width="{num(across)}" height="40" rx="20" fill="{ink}" fill-opacity=".16"/>'
                  + bold.path(text, x + 17, y + 27, 20, ink, tracking=1))
        x += across + 10
    return drawn


def passage(bold, medium, title, text, x, y, limit, ink):
    drawn = bold.path(title, x, y, 21, ink, 0.72, tracking=3)
    for row, line in enumerate(medium.fit(text, 31, limit, 2)):
        drawn += medium.path(line, x, y + 44 + 42 * row, 31, ink)
    return drawn


def tile(width, height, label, colours, content, style=""):
    body = (f'{style}<defs><linearGradient id="fill" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{colours[0]}"/>'
            f'<stop offset="1" stop-color="{colours[1]}"/></linearGradient>'
            f'<clipPath id="frame"><rect width="{width}" height="{height}" rx="36"/></clipPath></defs>'
            f'<g clip-path="url(#frame)"><rect width="{width}" height="{height}" fill="url(#fill)"/>'
            f'<circle cx="{width - 50}" cy="{height + 28}" r="150" fill="#FFF" fill-opacity=".08"/>'
            f'<circle cx="{width - 160}" cy="{height + 58}" r="110" fill="#FFF" fill-opacity=".06"/>'
            f'{content}</g>')
    return svg(width, height, label, body, pad_x=8, pad_y=4)


def describe(app):
    return (f'{app["name"]} ({app["category"]}). Available on the App Store. '
            f'Problem: {app["problem"]} Our answer: {app["answer"]}')


def card(bold, medium, app, featured):
    ink = app["ink"]
    labels = ["Featured", app["category"], "App Store"] if featured else [app["category"], "App Store"]
    content = (icon(app["slug"], 40, 40, 140, ink) + bold.path(app["name"], 212, 100, 52, ink)
               + pills(bold, labels, 212, 126, ink) + arrow(756, ink)
               + passage(bold, medium, "PROBLEM", app["problem"], 40, 236, 740, ink)
               + passage(bold, medium, "OUR ANSWER", app["answer"], 40, 372, 740, ink))
    return tile(820, 490, describe(app), app["colours"], content)


def wide_card(bold, medium, app):
    width, height, ink = 1664, 400, app["ink"]
    slug, mascot = app["slug"], app.get("mascot")
    tall = 318
    if mascot:
        uri, w, h = png(f"{slug}-mascot.png")
        across = w * tall / h
    else:
        across = tall
    left, top = width - across - 84, height - tall - 28
    column = (left - 46 - 40) / 2
    labels = ["Featured", app["category"], "App Store"]
    artwork = (f'<image href="{uri}" x="{num(left)}" y="{top}" width="{num(across)}" height="{tall}"/>'
               if mascot else icon(slug, left, top, tall, ink))
    friend = (f'<ellipse cx="{num(left + across / 2)}" cy="{height - 24}" rx="{num(across * 0.32)}" ry="9" fill="#000" fill-opacity=".28"/>'
              f'<g class="bob">{artwork}</g>')
    style = ('<style>.bob{animation:bob 3.2s ease-in-out infinite}'
             '@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-12px)}}'
             '@media (prefers-reduced-motion:reduce){.bob{animation:none}}</style>')
    heading_x = 228 if mascot else 46
    content = (icon(slug, 46, 44, 148, ink) if mascot else "")
    content += (bold.path(app["name"], heading_x, 108, 62, ink)
                + pills(bold, labels, heading_x, 136, ink) + friend + arrow(width - 64, ink)
               + passage(bold, medium, "PROBLEM", app["problem"], 46, 262, column - 30, ink)
               + passage(bold, medium, "OUR ANSWER", app["answer"], 46 + column + 20, 262, column, ink))
    return tile(width, height, describe(app), app["colours"], content, style)


def publish(name, content):
    """Writes one asset and returns its URL, versioned so a change shows up despite caching."""
    (OUT / name).write_text(content)
    return f"{RAW}/{name}?v={hashlib.sha1(content.encode()).hexdigest()[:8]}"


def responsive(wide, narrow, width, label):
    """A picture that swaps to a taller layout on phone-sized screens."""
    return (f'<picture><source media="{NARROW}" srcset="{narrow}">'
            f'<img src="{wide}" width="{width}" alt="{html.escape(label)}"></picture>')


def centred(content, tag="p"):
    return f'<{tag} align="center">\n  {content}\n</{tag}>'


def main():
    data = Path(sys.argv[1]).read_bytes()
    font, face = TTFont(io.BytesIO(data)), hb.Face(data)
    bold, light, medium = (Face(font, face, weight) for weight in (800, 300, 600))
    OUT.mkdir(parents=True, exist_ok=True)

    names = ", ".join(a["name"] for a in APPS[:-1]) + f' and {APPS[-1]["name"]}'
    top = responsive(publish("banner.svg", banner(bold, light, medium, False)),
                     publish("banner-narrow.svg", banner(bold, light, medium, True)), "100%",
                     f"Biner Labs, independent app studio for Apple platforms. App artwork for {names}.")
    numbers = responsive(publish("stats.svg", stats(bold, medium, False)),
                         publish("stats-narrow.svg", stats(bold, medium, True)), 824,
                         ". ".join(f"{value} {text}" for value, text in STATS))
    steps = responsive(publish("pipeline.svg", pipeline(bold, medium, False)),
                       publish("pipeline-narrow.svg", pipeline(bold, medium, True)), 824,
                       "How the factory works: " + ", ".join(title for title, _ in STAGES))

    cards = []
    for position, app in enumerate(APPS):
        featured = position == 0
        small = publish(f'card-{app["slug"]}.svg', card(bold, medium, app, featured))
        if featured and len(APPS) % 2 == 1:
            wide = publish(f'card-{app["slug"]}-wide.svg', wide_card(bold, medium, app))
            image = responsive(wide, small, 824, describe(app))
        else:
            image = f'<img src="{small}" width="410" alt="{html.escape(describe(app))}">'
        cards.append(f'<a href="{app["link"]}">{image}</a>')

    sections = [
        centred(top),
        centred(HEADLINE, "h2"),
        centred(INTRO),
        centred(numbers),
        centred("Portfolio", "h3"),
        centred("\n  ".join(cards)),
        centred("How the factory works", "h3"),
        centred(steps),
        centred(PROCESS),
        centred(f'<a href="{FOUNDER[1]}"><b>{FOUNDER[0]}</b></a>'),
    ]
    (ROOT / "profile" / "README.md").write_text("\n\n".join(sections) + "\n")


if __name__ == "__main__":
    main()
