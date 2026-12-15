##############################################################################
#
# Name: test_exiftool_version.py
#
# Function:
#       Tests for the minimum exiftool version check.
#
# Copyright notice and license:
#       See LICENSE.md
#
# Author:
#       Terry Moore
#
##############################################################################

import json
import os
import stat

import pytest

from annotate_film_scans.app import App
from annotate_film_scans import settings as S

def make_app(tmp_path, monkeypatch, version: str | None) -> App:
    """ an App whose PATH holds only a fake exiftool printing version """
    bindir = tmp_path / "bin"
    bindir.mkdir()
    if version is not None:
        fake = bindir / "exiftool"
        fake.write_text(f"#!/bin/sh\necho {version}\n")
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(bindir))
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "settings.json").write_text(json.dumps({ "defaults": {} }))
    monkeypatch.setenv(S.ENV_SETTINGS_DIR, str(cfg))
    out = tmp_path / "out"
    out.mkdir()
    img = tmp_path / "scan.jpg"
    img.write_bytes(b"")
    csv = tmp_path / "shots.csv"
    csv.write_text("Frame,Date,Time\n1,2026-09-24,09:49-04:00\n")
    return App([ "-d", str(out), "-s", str(csv), str(img) ])

@pytest.mark.skipif(os.name == "nt", reason="fake exiftool is a shell script")
class TestExiftoolVersion:
    @pytest.mark.parametrize("version", [ "13.55", "13.67", "12.99" ])
    def test_too_old(self, tmp_path, monkeypatch, version):
        app = make_app(tmp_path, monkeypatch, version)
        with pytest.raises(App.Error, match=f"exiftool {version} .*13.68"):
            app.run()

    def test_missing(self, tmp_path, monkeypatch):
        app = make_app(tmp_path, monkeypatch, None)
        with pytest.raises(App.Error, match="exiftool"):
            app.run()

    def test_unparseable(self, tmp_path, monkeypatch):
        app = make_app(tmp_path, monkeypatch, "garbage")
        with pytest.raises(App.Error, match="garbage"):
            app.run()

    def test_checked_once(self, tmp_path, monkeypatch):
        app = make_app(tmp_path, monkeypatch, "13.68")
        calls = []
        monkeypatch.setattr(app, "_check_exiftool_version", lambda: calls.append(1))
        app._exiftool()
        app._exiftool()
        assert calls == [1]

    def test_not_checked_before_exiftool_runs(self, tmp_path, monkeypatch):
        app = make_app(tmp_path, monkeypatch, "13.55")
        assert not app.exiftool_version_checked

class TestParse:
    @pytest.mark.parametrize("text,expected", [
        ("13.68\n", (13, 68)), ("13.100", (13, 100)), ("14.0", (14, 0)), ("13.68.1", (13, 68, 1)),
        ])
    def test_parse(self, text, expected):
        assert App._parse_exiftool_version(text) == expected

    def test_newer_ok(self):
        assert App._parse_exiftool_version("13.100") >= App.MIN_EXIFTOOL_VERSION
