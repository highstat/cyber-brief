"""Build an edition in a staging directory before replacing the last good PDF."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .feeds import DIR, collect
from .languages import LANGS, translate
from .layout import Paper, verify


def build(directory=DIR, *, default="en", translator=None, data=None, snapshot=False):
    if data is None:
        data = collect()
    words = translate(data, translator)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "Vesper.pdf"
    with TemporaryDirectory(dir=directory) as tmp:
        draft = Path(tmp) / target.name
        Paper(draft, data, default, words).write()
        count = verify(draft)
        if snapshot:
            (directory / "issue.json").write_text(json.dumps(data), encoding="utf-8")
        draft.replace(target)
    print(
        f"{data['saved']} | {len(data['new'])} new CVEs selected | {len(data['known'])} KEV | {len(data['news'])} headlines | {count} pages"
    )
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", choices=LANGS, default="en")
    print(build(default=parser.parse_args().language))
