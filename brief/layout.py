"""Print layout for a 632 × 840 point portrait page. All positions measured from top."""

import json
import math
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics as metrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .controls import pill
from .languages import COPY, LANGS, local_date, translate

COMPACT = json.loads(
    Path(__file__).with_name("compact.json").read_text(encoding="utf-8")
)
FONTS = Path(__file__).resolve().parents[1] / "fonts"
for name, file in [
    ("ru", "OldStandard-Regular"),
    ("ru_title", "Oranienbaum-Regular"),
    ("ru_italic", "OldStandard-Italic"),
    ("book", "Newsreader425"),
    ("italic", "Newsreader-Italic425"),
    ("display", "InstrumentSerif-Regular"),
    ("slant", "InstrumentSerif-Italic"),
    ("medium", "Geist500"),
]:
    metrics.registerFont(TTFont(name, str(FONTS / (file + ".ttf"))))


def date(t, fmt="%d %b"):
    return datetime.fromisoformat(t).strftime(fmt) if t else "Unavailable"


def score(r):
    return "—" if r["score"][0] is None else f"{r['score'][0]:.1f}"


ATTACH_NEXT = frozenset(
    [
        "с",
        "к",
        "о",
        "а",
        "в",
        "и",
        "у",
        "по",
        "от",
        "из",
        "на",
        "для",
        "the",
        "a",
        "in",
        "de",
        "la",
        "le",
        "à",
        "et",
        "e",
        "y",
        "und",
        "von",
        "do",
        "da",
    ]
)


def wrap(s, font, size, w, limit):
    """Bound even unbroken names. Keep the last word whole at an ellipsis."""
    lines = []
    line = ""
    for word in s.split():
        test = (line + " " + word).strip()
        if metrics.stringWidth(test, font, size) <= w:
            line = test
            continue
        if line:
            lines.append(line)
        line = word
        if len(lines) >= limit or metrics.stringWidth(line, font, size) > w:
            if len(lines) < limit:
                lines.append(line)
            last = lines[-1].rstrip(".,;: ")
            while metrics.stringWidth(last + "…", font, size) > w:
                last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
            lines[-1] = last + "…"
            return lines
    if line:
        lines.append(line)
    # Balance centered headlines, and avoid leaving prepositions at the
    # right edge or a very short final line in a paragraph.
    for i in range(len(lines) - 1, 0, -1):
        while " " in lines[i - 1]:
            rest, word = lines[i - 1].rsplit(" ", 1)
            candidate = word + " " + lines[i]
            length = metrics.stringWidth(candidate, font, size)
            if length > w:
                break
            before = metrics.stringWidth(
                lines[i - 1], font, size
            ) - metrics.stringWidth(lines[i], font, size)
            after = abs(metrics.stringWidth(rest, font, size) - length)
            if word.casefold() not in ATTACH_NEXT and (
                after >= before or (limit != 2 and before < w * 0.48)
            ):
                break
            lines[i - 1], lines[i] = rest, candidate
    return lines


class Paper:
    def __init__(self, path, issue, default="en", translations=None):
        if default not in LANGS:
            raise ValueError("Unknown language")
        self.path = Path(path)
        self.default = default
        self.words = translate(issue) if translations is None else translations
        self.data = issue
        self.p = Canvas(
            str(self.path),
            pagesize=(632, 840),
            pageCompression=1,
            pdfVersion=(1, 4),
            invariant=True,
        )
        self.p.setTitle("Vesper • " + date(issue["saved"], "%d %B %Y"))
        self.p.setAuthor("Vesper")
        self.p.setCreator("Vesper")

    def label(self, key):
        return COPY[key][list(LANGS).index(self.lang)]

    def tr(self, value):
        return self.words.get(value, {}).get(self.lang, value)

    def font(self, face):
        if self.lang == "ru":
            return {
                "book": "ru",
                "display": "ru_title",
                "italic": "ru_italic",
                "slant": "ru_italic",
            }.get(face, face)
        return face

    def text(self, y, s, font, size, tracking=0, *, x=316, width=528, centered=True):
        """Position a line by its baseline, including tracking in its measured width."""

        if any(
            ord(c) > 127 and ord(c) not in metrics.getFont(font).face.charWidths
            for c in s
        ):
            font = self.font(font) if self.lang == "ru" else "medium"

        # A narrower display setting keeps Cyrillic headings in proportion
        # with the tall, condensed Latin lettering of Instrument Serif.
        stretch = {"ru_title": 0.87, "ru_italic": 0.88 if size >= 28 else 1}.get(
            font, 1
        )
        if font == "ru_italic" and size >= 28:
            size *= 1.06

        def measure():
            return stretch * (
                metrics.stringWidth(s, font, size) + tracking * (len(s) - 1)
            )

        if measure() > width:
            scale = width / measure()
            size = max(min(24, size), size * scale)
            tracking *= scale
            if measure() > width + 0.001:
                s = wrap(s, font, size, width, 1)[0]
                tracking = 0
        tx = self.p.beginText(x - measure() / 2 if centered else x, 840 - y)
        tx.setFont(font, size)
        if stretch != 1:
            tx.setHorizScale(stretch * 100)
        tx.setCharSpace(tracking)
        tx.setFillGray(0)
        tx.textOut(s)
        if stretch != 1:
            tx.setHorizScale(100)
        if tracking:
            tx.setCharSpace(0)
        self.p.drawText(tx)

    def star(self, y, r):
        self.p.setLineWidth(r * 0.17)
        for i in range(8):
            a = math.pi * i / 8
            dx, dy = r * math.cos(a), r * math.sin(a)
            self.p.line(316 - dx, 840 - y - dy, 316 + dx, 840 - y + dy)

    def begin(self, key, label, level=0):
        self.p.bookmarkPage(key, fit="Fit")
        self.p.addOutlineEntry(label, key, level=level)

    def go(self, x, y, w, h, key):
        # Explicit page references work on e-readers that ignore layer actions.
        self.p.linkRect("", key, (x, 840 - y - h, x + w, 840 - y), thickness=0)

    def cover(self, order):
        self.lang = self.default
        self.begin("home", "Vesper")
        self.star(62, 15)
        self.text(198, "Vesper", "display", 145, -4)
        self.text(
            258,
            local_date(datetime.fromisoformat(self.data["saved"]), self.lang),
            self.font("italic"),
            24,
        )
        self.p.drawImage(
            ImageReader(str(Path(__file__).with_name("wave.png"))), 60, 258, 512, 304
        )
        self.text(625, self.label("review"), self.font("slant"), 43)
        for i, code in enumerate(order):
            x, y = 49 + 181 * (i % 3), 652 + 71 * (i // 3)
            pill(self.p, x, y, 172, 56)
            self.text(y + 35, LANGS[code], "medium", 20, x=x + 86, width=152)
            self.go(x, y, 172, 56, code + "-0")
        self.p.showPage()

    def language_row(self, section):
        for i, code in enumerate(LANGS):
            x = 109 + 69 * i
            selected = code == self.lang
            if selected:
                pill(self.p, x + 3, 744, 63, 42, True)
            self.p.setFillGray(1 if selected else 0)
            self.p.setFont("medium", 18)
            self.p.drawCentredString(x + 34.5, 69, code.upper())
            self.go(x, 730, 69, 70, f"{code}-{section}")
        self.p.setFillGray(0)

    def masthead(self, section):
        title = self.label("kev" if section else "new")
        self.text(56, "Vesper", "display", 41, x=96)
        self.go(25, 14, 143, 62, "home")
        self.text(54, title, self.font("display"), 35, -0.5, x=338, width=315)
        self.text(42, "CISA KEV" if section else "NVD", "medium", 14, x=554)
        self.text(62, f"{section + 1}  /  2", "medium", 14, x=554)
        self.go(504, 14, 100, 62, f"{self.lang}-{1 - section}")
        self.rule(80)

    def rule(self, y):
        self.p.setLineWidth(0.85)
        self.p.setStrokeGray(0.55)
        self.p.line(43, 840 - y, 589, 840 - y)
        self.p.setStrokeGray(0)

    def paragraph(self, copy, y, w, max_rows, sizes, lead, x=44):
        face = self.font("book")
        for size in sizes:
            rows = wrap(copy, face, size, w, max_rows)
            if not rows[-1].endswith("…"):
                break
        for n, row in enumerate(rows):
            self.text(y + n * lead, row, face, size, x=x, width=w, centered=False)
        return len(rows)

    def summary(self, record):
        summary = record["summary"]
        action = record["solution"] or record.get("check") or ""
        edited = COMPACT.get(summary + "\n" + action, {}).get(self.lang)
        if edited:
            return edited
        # A changed record immediately drops its edited short version. Keep
        # remediation visible even if the new vendor description is long.
        advice = self.tr(action) or self.label("advice")
        issue = self.tr(record.get("subtitle") or summary)
        if issue:
            issue = wrap(issue, self.font("book"), 19, 540, 1)[0]
            return issue.rstrip(".") + "  " + advice
        return advice

    def reports(self, section):
        items = self.data["known" if section else "new"]
        if not items:
            self.text(278, self.label("none"), self.font("italic"), 25)
        for i, r in enumerate(items):
            y = 120 + 109 * i
            heading = r.get("heading") or r["product"]
            if heading == "iOS and iPadOS":
                heading = "iOS / iPadOS"
            self.text(y, heading, "display", 32, -0.4, x=44, width=240, centered=False)
            when = date(r["added"] if section else r["published"], "%d.%m")
            self.text(
                y - 4,
                f"{r['id']}   /   CVSS {score(r)}   /   {when}",
                "medium",
                15,
                x=444,
                width=290,
            )
            copy = self.summary(r)
            sizes = (22, 21, 20, 19)
            two_lines = not wrap(copy, self.font("book"), sizes[-1], 544, 2)[
                -1
            ].endswith("…")
            self.paragraph(
                copy,
                y + 29 if two_lines else y + 26,
                544,
                2 if two_lines else 3,
                sizes if two_lines else (20, 19, 18),
                25 if two_lines else 21,
            )
            self.p.linkURL(
                "https://nvd.nist.gov/vuln/detail/" + r["id"],
                (292, 840 - y - 8, 600, 840 - y + 30),
                thickness=0,
            )

    def news_digest(self, section):
        self.rule(541)
        news = self.data["news"][3:] if section else self.data["news"][:3]
        self.text(
            572,
            self.label("press"),
            self.font("slant"),
            29,
            x=44,
            width=234,
            centered=False,
        )
        self.text(
            569,
            date(self.data["saved"], "%d.%m.%Y   /   %H:%M UTC"),
            "medium",
            14,
            x=497,
            width=184,
        )
        if not news:
            self.text(651, self.label("none"), self.font("italic"), 22)
        for i, r in enumerate(news):
            y = 600 + i * (68 if section else 47)
            self.text(y - 1, r["source"], "medium", 14, x=44, width=131, centered=False)
            self.text(
                y + 17,
                date(r["time"], "%d.%m"),
                "medium",
                13,
                x=44,
                width=129,
                centered=False,
            )
            title = COMPACT.get(r["title"], {}).get(self.lang) or self.tr(r["title"])
            self.paragraph(title, y, 398, 2, (20, 19, 18, 17), 20, x=191)
            self.p.linkURL(r["url"], (37, 840 - y - 26, 598, 840 - y + 18), thickness=0)

    def footer(self, section):
        self.language_row(section)
        p = self.p
        p.saveState()
        for x in (41, 541):
            pill(p, x, 740, 50, 50)
        p.setLineWidth(1.9)
        p.setLineCap(1)
        p.setLineJoin(1)
        path = p.beginPath()
        path.moveTo(57, 66)
        for xy in [
            (57, 79),
            (66, 87),
            (75, 79),
            (75, 66),
            (68, 66),
            (68, 73),
            (64, 73),
            (64, 66),
        ]:
            path.lineTo(*xy)
        path.close()
        p.drawPath(path)
        p.translate(566, 75)
        if section:
            p.scale(-1, 1)
        p.line(-10, 0, 10, 0)
        p.line(2, 8, 10, 0)
        p.line(2, -8, 10, 0)
        p.restoreState()
        self.go(32, 730, 68, 70, "home")
        self.go(532, 730, 68, 70, f"{self.lang}-{1 - section}")

    def write(self):
        order = [self.default] + [lang for lang in LANGS if lang != self.default]
        self.cover(order)
        for code in order:
            self.lang = code
            for section in range(2):
                self.begin(
                    f"{code}-{section}",
                    LANGS[code] + " / " + self.label("kev" if section else "new"),
                )
                self.masthead(section)
                self.reports(section)
                self.news_digest(section)
                self.footer(section)
                self.p.showPage()
        self.p.save()


def verify(path):
    """Each language must land on the matching half of its two-page spread."""
    doc = PdfReader(path)
    pages = list(doc.pages)
    if len(pages) != 1 + 2 * len(LANGS):
        raise ValueError("Missing language pages")
    by_ref = {p.indirect_reference.idnum: i for i, p in enumerate(pages)}

    def links(page):
        areas = []
        for item in page["/Annots"]:
            a = item.get_object()
            x, y, r, t = a["/Rect"]
            if not (0 <= x < r <= 632 and 0 <= y < t <= 840):
                raise ValueError("Link outside the page")
            for left, bottom, right, top in areas:
                if max(x, left) < min(r, right) and max(y, bottom) < min(t, top):
                    raise ValueError("Overlapping links")
            areas.append((x, y, r, t))
            if "/Dest" in a:
                target, view = a["/Dest"]
                if view != "/Fit" or "/A" in a:
                    raise ValueError("Expected a full page destination")
                yield by_ref[target.idnum]
            elif a["/A"]["/S"] != "/URI" or not a["/A"]["/URI"].startswith("https://"):
                raise ValueError("Unexpected action")

    cover = pages[0].extract_text()
    if "Vesper" not in "".join(cover.split()) or any(
        name not in cover for name in LANGS.values()
    ):
        raise ValueError("Missing language selector")
    order = sorted(LANGS, key=lambda code: cover.index(LANGS[code]))
    starts = dict(zip(order, range(1, len(pages), 2), strict=True))
    if list(links(pages[0])) != list(starts.values()):
        raise ValueError("Invalid cover targets")
    for code, start in starts.items():
        for section, key in enumerate(("new", "kev")):
            page = pages[start + section]
            heading = COPY[key][list(LANGS).index(code)]
            if not "".join(page.extract_text().split()).startswith(
                "Vesper" + "".join(heading.split())
            ):
                raise ValueError("Wrong language or section")
            other = start + 1 - section
            switches = [starts[lang] + section for lang in LANGS]
            if list(links(page)) != [0, other, *switches, 0, other]:
                raise ValueError("Broken navigation")
    return len(pages)
