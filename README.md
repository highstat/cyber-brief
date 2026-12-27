# Vesper

Vesper is a security digest for the Kindle Paperwhite. Each issue fits six languages into one 13-page PDF. Pick a language on the cover to read two pages of vulnerability reports and news.

[Download the December 26, 2026 issue (PDF, 278 KB)](https://github.com/highstat/cyber-brief/raw/refs/heads/main/docs/Vesper-2026-12-26.pdf) · [Build a fresh issue](#make-an-issue)

<p align="center">
  <a href="docs/cover.png"><img src="docs/cover.png" width="32%" alt="Vesper cover with a wave of fine black lines and six language buttons"></a>
  <a href="docs/index.png"><img src="docs/index.png" width="32%" alt="New CVEs and three headlines in English"></a>
  <a href="docs/report.png"><img src="docs/report.png" width="32%" alt="CISA catalog entries and two more headlines"></a>
</p>

The December 26 issue started with 184 new CVEs. Four made it onto the [first page of reports](docs/index.png). A separate section covers recent additions to CISA’s list of vulnerabilities that attackers have used. I keep those dates separate because a flaw can be years old when CISA adds it.

You can read the reports offline. The headlines and full NVD records open online in PDF readers that support web links.

## Make an issue

Use Python 3.11 or newer with an internet connection. On macOS or Linux, run these commands from a terminal.

```sh
git clone https://github.com/highstat/cyber-brief.git
cd cyber-brief
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m brief
```

Open `build/Vesper.pdf` or transfer it to your Kindle as a PDF. If you use [Send to Kindle](https://www.amazon.com/sendtokindle), keep the original layout. Run `python -m brief` again to build a new issue. The standalone command only writes to your computer.

## Reading on Paperwhite

Tap a language on the cover. The first page lists new CVEs and the second lists vulnerabilities that CISA has confirmed were exploited. News appears below both lists.

- The arrow at the bottom right and the counter at the top right switch between the two pages of your language.
- The language codes along the bottom open the same section in another language. For example, tapping RU on the English CISA page opens the [Russian CISA section](docs/news.png).
- The home icon and the Vesper heading take you back to the cover.
- A normal swipe follows the PDF page order. Swiping past the second page can take you to another language.

The language buttons use ordinary internal PDF links. They work offline in readers that support these links. To put Russian first on the cover and on pages 2 and 3, run `python -m brief --language ru`. Other options are `en` (default), `es`, `fr`, `de` and `pt`.

The sample issue includes [short summaries](brief/compact.json) in all six languages. When a report or its update advice changes, the generator checks the [translation table](brief/translations.json). New excerpts without translations appear in English. You can pass a local translator to `build` for new text. Always check the linked record for complete details.

## What makes the cut

- [NVD](https://nvd.nist.gov/vuln/data-feeds) supplies the last 24 hours of new publications, as available in its recent feed. The script skips rejected records and CVEs already in the [CISA KEV catalog](https://www.cisa.gov/known-exploited-vulnerabilities-catalog). It tries different reporting organizations first and picks up to four entries with product names.
- The KEV page covers four recent additions from different vendors. The date next to each product is the day CISA listed it.
- [CVE records](https://www.cve.org/) fill in product names, scores and update advice. CVSS describes severity. Check the linked record and the vendor’s advisory before deciding what to patch.
- The news selection draws from BleepingComputer, SecurityWeek, The Hacker News and CISA. It takes up to five headlines from the past week, with at most two per source. Newer dates come first. Within a day, patch and vulnerability stories get priority.

The time beside the news heading is the issue time in UTC. If a news feed fails, the issue can still go out. If the NVD feed is over a day old, the CISA catalog is missing or a page is unreachable, the build stops and keeps your previous PDF.

## How the pages work

[ReportLab](https://www.reportlab.com/) draws the text and internal links. The build follows those links from the cover with [pypdf](https://pypdf.readthedocs.io/) to check that every language and section has the correct destination and that link areas do not overlap.

The examples above are PDF renders. The [cover](brief/layout.py) uses a [grayscale rendering](brief/wave.png) of the original 48 curves so the reader can paint the wave once. The PDF embeds [Instrument Serif](fonts/instrumentserif.txt) for headings, [Newsreader](fonts/newsreader.txt) for body text, [Geist](fonts/geist.txt) for labels, [Oranienbaum](fonts/oranienbaum.txt) for Russian headings and [Old Standard](fonts/oldstandardtt.txt) for Russian body text and italics. All five are distributed under the SIL Open Font License. Newsreader and Geist are static instances of the variable fonts.

I used AI to help write the code, design the pages and edit the English copy. The generator runs without an AI service. It uses source excerpts unless an [edited note](brief/notes.json) matches the CVE and the digest of its source text. A change to that text brings the excerpt back.

Run the tests offline with `python -m unittest discover -s tests -v`.

This project uses the NVD data feeds. NIST has not endorsed or certified Vesper.
