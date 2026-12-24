import json
import string
import sys
from pathlib import Path

import pymupdf
import pytest

from make_fixtures import deck_pdf, handout_pdf, paper_deck_pdf, pptx_stub
from slide_handouts import layouts
from slide_handouts.cli import main, output_path, safe_name
from slide_handouts.detect import detect, open_pdf
from slide_handouts.layouts import resolve
from slide_handouts.preview import render_pages

ALLOWED = set(string.ascii_letters + string.digits + " -_().,")
FULL = ["--paper", "a4", "--orientation", "portrait", "--per-page", "3", "--notes", "beside",
        "--style", "lines", "--size", "larger"]


def options_of(argv):
    return layouts.to_argv(resolve(argv, None))


def run(capsys, *argv):
    code = main([str(a) for a in argv])
    return code, json.loads(capsys.readouterr().out)


def test_output_name_drive_safe(tmp_path):
    assert safe_name("Q&A: Week #2") == "Q and A Week 2"
    assert safe_name("Mum's usual / big") == "Mums usual - big"
    p = output_path(tmp_path / "Q&A: Week #2.pdf", resolve(FULL, None, tmp_path / "l.json"), None, None)
    assert set(p.name) <= ALLOWED and p.name == "Q and A Week 2_3-per-page_portrait_lines-beside_larger.pdf"


def test_a_dash_in_the_source_name_becomes_a_hyphen(tmp_path, capsys):
    # Dropping an en dash turned "2019-2020" into "20192020", and the PDF title kept the dash itself.
    src = handout_pdf(tmp_path / f"Term 2019{chr(0x2013)}2020 {chr(0x201C)}intro{chr(0x201D)}.pdf")
    code, out = run(capsys, "build", src, *FULL)
    assert code == 0 and Path(out["file"]).name.startswith("Term 2019-2020 intro_")
    assert pymupdf.open(out["file"]).metadata["title"] == "Term 2019-2020 intro - Slides and Notes"


def test_a_layout_name_with_no_usable_letters_falls_back_to_the_options(tmp_path):
    p = output_path(tmp_path / "talk.pdf", resolve(FULL, None, tmp_path / "l.json"), "***", None)
    assert p.name == "talk_3-per-page_portrait_lines-beside_larger.pdf"


def test_output_never_overwrites(tmp_path):
    o = resolve(FULL, None, tmp_path / "l.json")
    first = output_path(tmp_path / "talk.pdf", o, "mine", None)
    first.write_bytes(b"x")
    second = output_path(tmp_path / "talk.pdf", o, "mine", None)
    assert (first.name, second.name) == ("talk_mine.pdf", "talk_mine_v2.pdf")


@pytest.mark.parametrize("letter", ["a", chr(0x8B1B)])  # one byte, and three bytes: the limit is 255 bytes on most disks
def test_a_very_long_source_name_still_builds(tmp_path, capsys, letter):
    src = handout_pdf(tmp_path / "h.pdf").rename(tmp_path / (letter * (245 // len(letter.encode())) + ".pdf"))
    for _ in range(2):  # the second one also needs room for _v2
        code, out = run(capsys, "build", src, *FULL)
        assert code == 0, out
    assert Path(out["file"]).name.endswith("_3-per-page_portrait_lines-beside_larger_v2.pdf")
    assert run(capsys, "preview", src, "--pages", "1,last")[0] == 0
    assert run(capsys, "preview", out["file"])[0] == 0


def test_out_folder_gets_default_name(tmp_path):
    (tmp_path / "elsewhere").mkdir()
    p = output_path(tmp_path / "talk.pdf", resolve(FULL, None, tmp_path / "l.json"), "mine", tmp_path / "elsewhere")
    assert p == tmp_path / "elsewhere" / "talk_mine.pdf"


@pytest.mark.parametrize("out, says", [
    ("{tmp}/missing/", "There is no folder called missing"),
    ("{tmp}/handout.docx", "must end in .pdf"),
    ("handout.pdf", "full path"),
])
def test_an_out_path_that_would_surprise_is_refused(tmp_path, capsys, out, says):
    # uv runs the script from the plugin's own folder, so a relative path would land there.
    src = handout_pdf(tmp_path / "h.pdf")
    before = sorted(tmp_path.iterdir())
    code, payload = run(capsys, "build", src, *FULL, "--out", out.format(tmp=tmp_path))
    assert code == 1 and says in payload["error"]
    assert sorted(tmp_path.iterdir()) == before and not Path("handout.pdf").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="chmod does not lock a folder on Windows")
def test_unwritable_folder_reports(tmp_path, capsys):
    src = handout_pdf(tmp_path / "h.pdf")
    tmp_path.chmod(0o500)
    try:
        code, out = run(capsys, "build", src, *FULL)
    finally:
        tmp_path.chmod(0o700)
    assert code == 1 and str(tmp_path) in out["error"] and "--out" in out["error"]


def test_build_end_to_end(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(layouts, "STORE", tmp_path / "l.json")
    code, out = run(capsys, "build", handout_pdf(tmp_path / "h.pdf"), *FULL)
    assert code == 0 and out["ok"] and out["pages"] == 3 and Path(out["file"]).parent == tmp_path


def test_a_changed_layout_is_not_named_after_the_saved_one(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(layouts, "STORE", tmp_path / "l.json")
    src = handout_pdf(tmp_path / "h.pdf")
    _, plain = run(capsys, "build", src, "--layout-name", "example 6")
    _, changed = run(capsys, "build", src, "--layout-name", "example 6", "--style", "lines")
    assert Path(plain["file"]).name == "h_example 6.pdf"
    assert "example 6" not in Path(changed["file"]).name and "_lines-" in Path(changed["file"]).name


def test_deck_flag_names_and_places_the_output(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(layouts, "STORE", tmp_path / "l.json")
    (tmp_path / "tmp").mkdir()
    (tmp_path / "talks").mkdir()
    pdf = deck_pdf(tmp_path / "tmp" / "talk.pdf", n=2)
    deck = pptx_stub(tmp_path / "talks" / "talk.pptx", hidden=[False, True, False])
    code, out = run(capsys, "build", pdf, *FULL, "--deck", deck)
    assert code == 0 and Path(out["file"]).parent == tmp_path / "talks"
    assert "Slide 3" in pymupdf.open(out["file"])[0].get_text()


def test_refusal_is_json_with_exit_1(tmp_path, capsys):
    code, out = run(capsys, "detect", paper_deck_pdf(tmp_path / "p.pdf"))
    assert code == 1 and out["ok"] is False and "--one-per-page" in out["error"]


@pytest.mark.parametrize("command", ["detect", "build", "preview"])
def test_a_missing_file_is_called_missing(tmp_path, capsys, command):
    code, out = run(capsys, command, tmp_path / "gone.pdf", *(FULL if command == "build" else []))
    assert code == 1 and out["error"] == "gone.pdf was not found."


def _cut(path: Path, share: float) -> Path:
    data = path.read_bytes()
    path.write_bytes(data[:int(len(data) * share)])
    return path


def test_a_repaired_pdf_builds_with_a_note(tmp_path, capsys):
    # Half of this deck is gone, and PyMuPDF fills the missing slides with blank pages.
    code, out = run(capsys, "build", _cut(deck_pdf(tmp_path / "d.pdf", n=12), 0.5), *FULL)
    assert code == 0 and any("is damaged" in note for note in out["notes"])


def test_a_refused_damaged_pdf_is_called_damaged(tmp_path, capsys):
    code, out = run(capsys, "detect", _cut(handout_pdf(tmp_path / "h.pdf", n=12), 0.3))
    assert code == 1 and "h.pdf is damaged" in out["error"] and "mixed page sizes" not in out["error"]


def test_a_healthy_pdf_has_no_damage_note(tmp_path, capsys):
    assert not any("damaged" in note for note in run(capsys, "detect", deck_pdf(tmp_path / "d.pdf"))[1]["notes"])


def test_bad_option_is_json_too(tmp_path, capsys):
    code, out = run(capsys, "build", handout_pdf(tmp_path / "h.pdf"), *FULL, "--spacing", "40")
    assert code == 1 and "4 to 12" in out["error"]


def test_detect_reports_the_shape(tmp_path, capsys):
    code, out = run(capsys, "detect", deck_pdf(tmp_path / "d.pdf", n=7))
    assert (out["kind"], out["slide_count"], out["shape"]) == ("deck", 7, "16:9")


def test_layouts_list_includes_the_gallery(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(layouts, "STORE", tmp_path / "l.json")
    code, out = run(capsys, "layouts", "list")
    assert code == 0 and any(entry["name"] == "example 6" and entry["gallery"] for entry in out["layouts"])


def test_saving_over_a_layout_reports_the_one_it_replaced(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(layouts, "STORE", tmp_path / "l.json")
    _, first = run(capsys, "layouts", "save", "mine", *FULL)
    _, second = run(capsys, "layouts", "save", "mine", *FULL, "--spacing", "6")
    assert first["replaced"] is None
    assert second["replaced"] == options_of(FULL)


def test_preview_renders_first_and_last_and_marks_order(tmp_path):
    src = handout_pdf(tmp_path / "h.pdf", n=7)
    imgs = render_pages(src, ["1", "last"], tmp_path / "png", mark=detect(open_pdf(src)))
    assert len(imgs) == 2 and all(p.exists() and p.suffix == ".png" for p in imgs)


def test_preview_never_replaces_an_image(tmp_path):
    src = handout_pdf(tmp_path / "h.pdf")
    (tmp_path / "h-page-1.png").write_bytes(b"mine")
    images = render_pages(src, ["1"], tmp_path)
    assert (tmp_path / "h-page-1.png").read_bytes() == b"mine" and [p.name for p in images] == ["h-page-1_v2.png"]


@pytest.mark.skipif(sys.platform == "win32", reason="chmod does not lock a folder on Windows")
@pytest.mark.parametrize("inside", ["", "new"])
def test_preview_into_a_locked_folder_says_so(tmp_path, capsys, inside):
    src = handout_pdf(tmp_path / "h.pdf")
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        code = main(["preview", str(src), "--out-dir", str(locked / inside)])
    finally:
        locked.chmod(0o700)
    captured = capsys.readouterr()
    assert code == 1 and captured.err == ""
    assert json.loads(captured.out)["error"].startswith("Could not write to ") and "--out-dir" in captured.out


@pytest.mark.parametrize("command", ["build", "save"])
def test_typeable_box_on_both_sides_is_refused_plainly(tmp_path, capsys, monkeypatch, command):
    # Final review I4: layouts save accepted it, and build failed with "Something went wrong" and a traceback.
    monkeypatch.setattr(layouts, "STORE", tmp_path / "l.json")
    both = [a if a not in ("beside", "lines") else {"beside": "both", "lines": "box"}[a] for a in FULL]
    argv = ["build", handout_pdf(tmp_path / "h.pdf"), *both] if command == "build" else ["layouts", "save", "two boxes", *both]
    code = main([str(a) for a in argv])
    captured = capsys.readouterr()
    assert code == 1 and json.loads(captured.out)["error"].startswith("A typeable box works")
    assert captured.err == "" and not (tmp_path / "l.json").exists()
