##############################################################################
#
# Name: test_app_run.py
#
# Function:
#       End-to-end tests: run the app on a tiny JPEG and read the result
#       back with exiftool.
#
# Copyright notice and license:
#       See LICENSE.md
#
# Author:
#       Terry Moore
#
##############################################################################

import base64
import json
import pathlib
import shutil
import subprocess

import pytest

from annotate_film_scans.app import App
from annotate_film_scans import settings as S

pytestmark = pytest.mark.skipif(shutil.which("exiftool") is None, reason="exiftool not installed")

# a valid 1x1 JPEG
TINY_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////"
    "////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBAB"
    "AAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="
    )

SETTINGS = {
    "camera": {
        "SLR": { "IFD0:Make": "Canon", "IFD0:Model": "F-1", "XMP-AnalogExif:FilmType": "135" },
        },
    "lens": {
        "FD 50": {
            "XMP:LensManufacturer": "Canon", "XMP:LensModel": "FD 50mm f/1.4",
            "EXIF:FocalLength": "50.0 mm", "EXIF:MaxApertureValue": 1.4,
            },
        },
    "author": { "Me": { "XMP:Creator": "Pat Example", "XMP:Rights": "All rights reserved" } },
    "defaults": { "author": "Me" },
    }

def run_app(tmp_path, monkeypatch, csv_text: str, scan_tags: dict | None = None, extra_args: list = []) -> dict:
    """ annotate one tiny JPEG per csv_text; return its tags (-G1)

    scan_tags, if given, are written to the JPEG first, as a scanner would.
    """
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "settings.json").write_text(json.dumps(SETTINGS))
    monkeypatch.setenv(S.ENV_SETTINGS_DIR, str(cfg))
    out = tmp_path / "out"
    out.mkdir()
    img = tmp_path / "scan.jpg"
    img.write_bytes(TINY_JPEG)
    if scan_tags is not None:
        subprocess.run(
            [ "exiftool", "-overwrite_original", "-json=-", str(img) ],
            input=json.dumps(scan_tags), capture_output=True, check=True, text=True
            )
    csv = tmp_path / "shots.csv"
    csv.write_text(csv_text)

    app = App([ "-d", str(out), "-s", str(csv), *extra_args, str(img) ])
    assert app.run() == 0

    outputs = list(out.iterdir())
    assert [ p.name for p in outputs ] == [ "001-scan.jpg" ]
    result = subprocess.run(
        [ "exiftool", "-config", str(app.exiftool_config), "-json", "-G1", "-a", str(outputs[0]) ],
        capture_output=True, check=True, text=True
        )
    return json.loads(result.stdout)[0]

CSV = (
    "--\nCamera: SLR\nFilm: Tri-X 400\n--\n"
    "Frame,Exposure,Aperture,Date,Time\n"
    "1,1/125,f/8,2026-09-24,09:49-04:00\n"
    )

class TestRun:
    def test_camera_without_lens(self, tmp_path, monkeypatch):
        # the default "fixed" lens has no tags; this used to crash
        tags = run_app(tmp_path, monkeypatch, CSV)
        assert tags["IFD0:Make"] == "Canon"
        assert "ExifIFD:LensModel" not in tags

    def test_lens(self, tmp_path, monkeypatch):
        tags = run_app(tmp_path, monkeypatch,
            CSV.replace("Camera: SLR\n", "Camera: SLR\nLens: FD 50\n"))
        assert tags["ExifIFD:LensModel"] == "Canon FD 50mm f/1.4"
        assert tags["ExifIFD:LensInfo"] == "50mm f/1.4"

    def test_capture_time_and_exposure(self, tmp_path, monkeypatch):
        tags = run_app(tmp_path, monkeypatch, CSV)
        assert tags["ExifIFD:DateTimeOriginal"] == "2026:09:24 09:49:00"
        assert tags["ExifIFD:OffsetTimeOriginal"] == "-04:00"
        assert tags["XMP-photoshop:DateCreated"] == "2026:09:24 09:49:00-04:00"
        assert tags["ExifIFD:ExposureTime"] == "1/125"
        assert tags["ExifIFD:FNumber"] == 8.0

    def test_custom_namespaces_written(self, tmp_path, monkeypatch):
        tags = run_app(tmp_path, monkeypatch, CSV)
        assert tags["XMP-AnalogExif:Film"] == "Kodak Tri-X 400"
        assert tags["XMP-AnalogExif:FilmType"] == 135
        assert "XMP-AnnotateFilmScans:AnnotateFilmScansVersion" in tags

    def test_author(self, tmp_path, monkeypatch):
        tags = run_app(tmp_path, monkeypatch, CSV)
        assert tags["XMP-dc:Creator"] == "Pat Example"
        assert tags["IFD0:Artist"] == "Pat Example"
        assert tags["IFD0:Copyright"] == "Copyright Pat Example"

#### scanner metadata (#19) ####

P = "XMP-AnnotateFilmScans:"

# a camera scan, as the scanning camera wrote it
SCAN = {
    "IFD0:Make": "Sony", "IFD0:Model": "ILCE-7RM4",
    "IFD0:Software": "Adobe Photoshop 27.8 (Macintosh)",
    "ExifIFD:SerialNumber": "4dff00006309",
    "ExifIFD:LensModel": "Zeiss ZE 100/2 T*",
    "ExifIFD:FocalLength": 100, "ExifIFD:FNumber": 8,
    "ExifIFD:ExposureTime": "1/13", "ExifIFD:ISO": 100,
    "XMP-xmp:CreateDate": "2026:07:21 00:19:07-04:00",
    }

# film camera, film and date only: no exposure, aperture or lens
CSV_BARE = (
    "--\nCamera: SLR\nFilm: Tri-X 400\n--\n"
    "Frame,Date,Time\n"
    "1,2026-09-24,09:49-04:00\n"
    )

NO_LENS_SCAN = dict(SCAN, **{ "ExifIFD:LensModel": "NO-LENS", "ExifIFD:FocalLength": 0, "ExifIFD:FNumber": 0 })

SCAN_SETTINGS_LENS = {
    "XMP:LensManufacturer": "Panasonic", "XMP:LensModel": "Lumix G Macro 30mm F2.8",
    "EXIF:FocalLength": "30.0 mm", "EXIF:MaxApertureValue": 2.8,
    }

class TestScanner:
    def test_scanner_values_kept(self, tmp_path, monkeypatch):
        tags = run_app(tmp_path, monkeypatch, CSV_BARE, SCAN)
        assert tags["XMP-AnalogExif:ScannerMaker"] == "Sony"
        assert tags["XMP-AnalogExif:Scanner"] == "ILCE-7RM4"
        assert tags["XMP-AnalogExif:ScannerSoftware"] == "Adobe Photoshop 27.8 (Macintosh)"
        assert tags[P + "ScannerSerialNumber"] == "4dff00006309"
        assert tags[P + "ScannerLens"] == "Zeiss ZE 100/2 T*"
        assert tags[P + "ScannerFocalLength"] == 100
        assert tags[P + "ScannerFNumber"] == 8
        assert tags[P + "ScannerExposureTime"] == "1/13"
        assert tags[P + "ScannerISO"] == 100
        assert tags[P + "ScanDate"] == "2026:07:21 00:19:07-04:00"
        assert tags["XMP-exif:DateTimeDigitized"] == "2026:07:21 00:19:07-04:00"

    def test_scanner_values_cleared_from_standard_tags(self, tmp_path, monkeypatch):
        tags = run_app(tmp_path, monkeypatch, CSV_BARE, SCAN)
        for tag in ( "ExifIFD:ExposureTime", "ExifIFD:FNumber", "ExifIFD:FocalLength",
                     "ExifIFD:LensModel", "ExifIFD:SerialNumber" ):
            assert tag not in tags
        # the film supplies ISO
        assert tags["ExifIFD:ISO"] == 400

    def test_shot_values_replace_scanner_values(self, tmp_path, monkeypatch):
        tags = run_app(tmp_path, monkeypatch,
            CSV.replace("Camera: SLR\n", "Camera: SLR\nLens: FD 50\n"), SCAN)
        assert tags["ExifIFD:ExposureTime"] == "1/125"
        assert tags["ExifIFD:FNumber"] == 8.0
        assert tags["ExifIFD:LensModel"] == "Canon FD 50mm f/1.4"
        assert tags["ExifIFD:FocalLength"] == "50.0 mm"
        assert tags[P + "ScannerLens"] == "Zeiss ZE 100/2 T*"

    def test_comment_has_no_deletions(self, tmp_path, monkeypatch):
        tags = run_app(tmp_path, monkeypatch, CSV_BARE, SCAN)
        comment = tags["IFD0:XPComment"]
        assert "ScannerLens: Zeiss ZE 100/2 T*." in comment
        assert ": -." not in comment

    def test_scan_lens_and_aperture_fill_gaps(self, tmp_path, monkeypatch):
        SETTINGS["lens"]["Macro 30"] = SCAN_SETTINGS_LENS
        try:
            tags = run_app(tmp_path, monkeypatch,
                CSV_BARE.replace("Film:", "ScanLens: Macro 30\nScanAperture: f/5.6\nFilm:"),
                NO_LENS_SCAN)
        finally:
            del SETTINGS["lens"]["Macro 30"]
        assert tags[P + "ScannerLens"] == "Panasonic Lumix G Macro 30mm F2.8"
        assert tags[P + "ScannerFocalLength"] == 30
        assert tags[P + "ScannerFNumber"] == 5.6

    def test_file_values_win(self, tmp_path, monkeypatch):
        SETTINGS["lens"]["Macro 30"] = SCAN_SETTINGS_LENS
        try:
            tags = run_app(tmp_path, monkeypatch, CSV_BARE, SCAN,
                extra_args=[ "--scan-lens", "Macro 30", "--scan-aperture", "f/5.6" ])
        finally:
            del SETTINGS["lens"]["Macro 30"]
        assert tags[P + "ScannerLens"] == "Zeiss ZE 100/2 T*"
        assert tags[P + "ScannerFocalLength"] == 100
        assert tags[P + "ScannerFNumber"] == 8

    def test_make_without_model(self, tmp_path, monkeypatch):
        make = "NewcolorV2 3.040004015 1.040004015"
        tags = run_app(tmp_path, monkeypatch, CSV_BARE, { "IFD0:Make": make })
        assert "XMP-AnalogExif:ScannerMaker" not in tags
        assert tags[P + "ScannerNotes"] == make

class TestUntestedRawWarning:
    def test_once_per_suffix(self, tmp_path, monkeypatch, capsys):
        cfg = tmp_path / "cfg"
        cfg.mkdir()
        (cfg / "settings.json").write_text(json.dumps(SETTINGS))
        monkeypatch.setenv(S.ENV_SETTINGS_DIR, str(cfg))
        (tmp_path / "out").mkdir()
        img = tmp_path / "scan.jpg"
        img.write_bytes(TINY_JPEG)
        csv = tmp_path / "shots.csv"
        csv.write_text(CSV)
        app = App([ "-d", str(tmp_path / "out"), "-s", str(csv), str(img) ])
        for name in ( "a.NEF", "b.nef", "c.CR3", "d.ARW", "e.tif" ):
            app._warn_untested_raw(pathlib.Path(name))
        err = capsys.readouterr().err
        assert err.count("warning:") == 2
        assert ".nef" in err and ".cr3" in err
