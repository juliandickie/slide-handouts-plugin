import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pymupdf
import pytest

from slide_handouts import convert as convert_module
from slide_handouts.convert import convert, find_converters, sweep_old_temp
from slide_handouts.detect import RefusedError

REAL = Path(__file__).parent / "fixtures" / "real"


@pytest.mark.parametrize("app, kind", [("PowerPoint", "presentations"), ("Keynote", "documents")])
def test_a_deck_that_was_already_open_is_left_open(app, kind):
    # Final review I2: opening an already-open deck returns the person's window, and "close saving no" then
    # dropped their unsaved edits. Close only a deck the script opened itself: the count of open ones went up.
    script = convert_module.MAC_SCRIPTS[app]
    lines = [line.strip() for line in script.splitlines()]
    count = lines.index(f"set openBefore to count of {kind}")
    opened = next(i for i, line in enumerate(lines) if line.startswith(("open ", "set d to open ")))
    closes = [line for line in lines if " saving no" in line]
    assert count < opened and closes and all(line.startswith(f"if (count of {kind}) > openBefore then close ") for line in closes)


@pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("osacompile"), reason="needs macOS osacompile")
@pytest.mark.parametrize("app", ["PowerPoint", "Keynote"])
def test_mac_scripts_compile(app, tmp_path):
    # A reserved word ("before") once broke both scripts while every text check passed.
    result = subprocess.run(["osacompile", "-o", str(tmp_path / "s.scpt"), "-"], input=convert_module.MAC_SCRIPTS[app],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_sweep_removes_only_old_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    old, new, other = (tmp_path / n for n in ("slide-handouts-old", "slide-handouts-new", "keep-me"))
    for d in (old, new, other):
        d.mkdir()
    os.utime(old, (time.time() - 2 * 86400,) * 2)
    os.utime(other, (time.time() - 2 * 86400,) * 2)
    sweep_old_temp()
    assert not old.exists() and new.exists() and other.exists()


@pytest.mark.parametrize("name", ["talk.pdf", "notes.docx", "talk"])
def test_only_slide_app_files_are_converted(tmp_path, monkeypatch, name):
    monkeypatch.setattr(convert_module, "find_converters", lambda: ["PowerPoint"])
    monkeypatch.setattr(convert_module, "_run", _fake_app(b"%PDF-1.4 converted"))
    (tmp_path / name).write_bytes(b"x")
    with pytest.raises(RefusedError, match="not a PowerPoint or Keynote file"):
        convert(tmp_path / name)


def test_finds_an_app_in_the_home_applications_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module.sys, "platform", "darwin")
    monkeypatch.setattr(convert_module, "MAC_APPS", {"PowerPoint": tmp_path / "none" / "Microsoft PowerPoint.app",
                                                     "Keynote": tmp_path / "none" / "Keynote.app"})
    monkeypatch.setattr(convert_module.Path, "home", lambda: tmp_path)
    assert find_converters() == []
    (tmp_path / "Applications" / "Keynote.app").mkdir(parents=True)
    assert find_converters() == ["Keynote"]


def test_no_converter_says_how_to_export(monkeypatch, tmp_path):
    monkeypatch.setattr(convert_module, "find_converters", lambda: [])
    deck = tmp_path / "talk.pptx"
    deck.write_bytes(b"x")
    with pytest.raises(RefusedError, match="export a PDF"):
        convert(deck)


@pytest.mark.skipif(sys.platform != "darwin", reason="Apple Events are macOS only")
def test_permission_refusal_names_the_setting(monkeypatch, tmp_path):
    monkeypatch.setattr(convert_module, "find_converters", lambda: ["PowerPoint"])
    refusal = subprocess.CompletedProcess([], 1, "", "execution error: Not authorized to send Apple events to Microsoft PowerPoint. (-1743)")
    monkeypatch.setattr(convert_module.subprocess, "run", lambda *a, **k: refusal)
    deck = tmp_path / "talk.pptx"
    deck.write_bytes(b"x")
    with pytest.raises(RefusedError, match="Privacy and Security, Automation"):
        convert(deck)


def test_windows_script_goes_in_the_private_work_folder(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr(convert_module.sys, "platform", "win32")
    monkeypatch.setattr(convert_module.subprocess, "run", lambda cmd, **k: commands.append(cmd))
    work, decks = tmp_path / "work", tmp_path / "decks"
    work.mkdir()
    decks.mkdir()
    convert_module._run("PowerPoint", decks / "talk.pptx", decks / "talk (landing).pdf", work)
    script = Path(commands[0][commands[0].index("-File") + 1])
    assert script.parent == work and not any(p.suffix == ".ps1" for p in decks.iterdir())


def test_windows_script_quits_only_a_powerpoint_it_started():
    # PowerPoint runs as one process, so Quit would also close the decks a person has open.
    lines = [line.strip() for line in convert_module.WINDOWS_SCRIPT.splitlines()]
    seen = next(i for i, line in enumerate(lines) if line.startswith("$wasRunning = "))
    started = next(i for i, line in enumerate(lines) if "New-Object -ComObject PowerPoint.Application" in line)
    assert seen < started and [line for line in lines if "Quit()" in line] == ["if (-not $wasRunning) { $app.Quit() }"]
    assert lines.index("} finally {") < lines.index("if (-not $wasRunning) { $app.Quit() }")


def _fake_app(writes: bytes | None, timeout: bool = False):
    def run(app, src, landing, work):
        if writes is not None:
            landing.write_bytes(writes)
        if timeout:
            raise subprocess.TimeoutExpired("osascript", 300)
        return subprocess.CompletedProcess([], 0, "", "")
    return run


def test_saved_beside_the_deck_then_moved_away(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "find_converters", lambda: ["PowerPoint"])
    monkeypatch.setattr(convert_module, "_run", _fake_app(b"%PDF-1.4 converted"))
    deck = tmp_path / "talk.pptx"
    deck.write_bytes(b"x")
    (tmp_path / "talk.pdf").write_bytes(b"keep me")
    pdf, app = convert(deck)
    assert pdf.read_bytes() == b"%PDF-1.4 converted" and pdf.parent != tmp_path and pdf.name == "talk.pdf"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["talk.pdf", "talk.pptx"]
    assert (tmp_path / "talk.pdf").read_bytes() == b"keep me"


def test_a_very_long_deck_name_converts(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "find_converters", lambda: ["PowerPoint"])
    monkeypatch.setattr(convert_module, "_run", _fake_app(b"%PDF-1.4 converted"))
    deck = tmp_path / ("a" * 245 + ".pptx")
    deck.write_bytes(b"x")
    pdf, _ = convert(deck)
    assert pdf.read_bytes() == b"%PDF-1.4 converted" and [p.name for p in tmp_path.iterdir()] == [deck.name]


def test_a_timeout_leaves_nothing_beside_the_deck(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_module, "find_converters", lambda: ["Keynote"])
    monkeypatch.setattr(convert_module, "_run", _fake_app(b"partial", timeout=True))
    deck = tmp_path / "talk.pptx"
    deck.write_bytes(b"x")
    with pytest.raises(RefusedError, match="Grant File Access"):
        convert(deck)
    assert [p.name for p in tmp_path.iterdir()] == ["talk.pptx"]


@pytest.mark.skipif(os.environ.get("SLIDE_HANDOUTS_LIVE") != "1",
                    reason="drives PowerPoint or Keynote; a new folder needs a person to grant file access")
@pytest.mark.parametrize("app", find_converters() or [pytest.param(None, marks=pytest.mark.skip(reason="no converter here"))])
def test_converts_without_touching_a_pdf_beside_the_deck(app, monkeypatch):
    # Run with SLIDE_HANDOUTS_LIVE=1 while someone can click Select in the app's Grant File Access window.
    # A folder in the repo, not pytest's tmp_path: sandboxed PowerPoint and Keynote cannot reach the system temp folder.
    folder = Path(__file__).parent / "out" / f"convert-{app}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    monkeypatch.setattr(convert_module, "find_converters", lambda: [app])
    deck = folder / "example-deck.pptx"
    shutil.copy(REAL / "example-deck.pptx", deck)
    (folder / "example-deck.pdf").write_bytes(b"keep me")
    pdf, used = convert(deck)
    assert used == app and pdf.parent != folder and pdf.name == "example-deck.pdf"
    assert (folder / "example-deck.pdf").read_bytes() == b"keep me"
    assert sorted(p.name for p in folder.iterdir()) == ["example-deck.pdf", "example-deck.pptx"]
    assert pymupdf.open(pdf).page_count in (11, 13)
