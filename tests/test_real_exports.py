"""End to end: every real PowerPoint and Keynote export, built into every gallery layout through the command line."""
import json
from pathlib import Path

import pymupdf
import pytest

from slide_handouts import layouts
from slide_handouts.cli import main

REAL = Path(__file__).parent / "fixtures" / "real"
EXPECTED = json.loads((REAL / "expected.json").read_text())
GALLERY = json.loads(layouts.GALLERY.read_text())["layouts"]
DECK_NUMBERS = [1, 2, 3, 4, 6, 7, 8, 10, 11, 12, 13]  # example-deck.pptx hides slides 5 and 9


def build(capsys, *argv) -> dict:
    code = main(["build", *map(str, argv)])
    out = json.loads(capsys.readouterr().out)
    assert code == 0, out
    return out


def picture_sizes(pdf) -> set:
    return {(image[2], image[3]) for page in pymupdf.open(pdf) for image in page.get_images(full=True)}


def labels(pdf: str) -> list:
    """The slide numbers printed above the slides, page by page."""
    words = [w for page in pymupdf.open(pdf) for w in page.get_text("words", sort=True)]
    return [int(b[4]) for a, b in zip(words, words[1:]) if a[4] == "Slide" and b[4].isdigit()]


@pytest.mark.parametrize("name", EXPECTED)
def test_every_real_export_builds_in_every_gallery_layout(name, tmp_path, capsys):
    want = EXPECTED[name]["numbers"]
    before = sorted(REAL.iterdir())
    for example, options in GALLERY.items():
        out = build(capsys, REAL / name, "--layout-name", example, "--out", tmp_path)
        per_page = int(options[options.index("--per-page") + 1])
        assert out["pages"] == -(-len(want) // per_page), example
        assert sorted(labels(out["file"])) == want, example
        assert picture_sizes(out["file"]) == picture_sizes(REAL / name), example  # slides stay vector: no new pictures
        text = "".join(page.get_text() for page in pymupdf.open(out["file"]))
        assert all(f"Example {n}" in text for n in DECK_NUMBERS), example
    assert sorted(REAL.iterdir()) == before


@pytest.mark.parametrize("name", ["powerpoint-slides.pdf", "keynote-slides.pdf"])
def test_the_deck_file_gives_real_exports_their_real_numbers(name, tmp_path, capsys):
    out = build(capsys, REAL / name, "--deck", REAL / "example-deck.pptx", "--layout-name", "example 1", "--out", tmp_path)
    assert labels(out["file"]) == DECK_NUMBERS
