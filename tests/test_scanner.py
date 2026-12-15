##############################################################################
#
# Name: test_scanner.py
#
# Function:
#       Tests for annotate_film_scans.scanner
#
# Copyright notice and license:
#       See LICENSE.md
#
# Author:
#       Terry Moore
#
##############################################################################

import pathlib

import pytest

from annotate_film_scans import scanner

P = "XMP-AnnotateFilmScans:"
A = "XMP-AnalogExif:"

# what _read_scanner() returns for the sample files in #19
RW2 = {
    "Make": "Panasonic", "Model": "DMC-GX85", "Software": "Ver.1.2",
    "InternalSerialNumber": "(XGR) 2017:09:15 no. 0158",
    "LensType": "NO-LENS", "FocalLength": "0.0 mm", "FNumber": 0,
    "ExposureTime": "1/1600", "ISO": 200,
    "DateTimeOriginal": "2026:09:26 00:01:10",
    }
ARW = {
    "Make": "SONY", "Model": "ILCE-7RM4", "Software": "ILCE-7RM4 v1.20",
    "InternalSerialNumber": "4dff00006309",
    "LensModel": "Zeiss ZE 100/2 T*",
    "LensType": "Voigtlander or Carl Zeiss Lens + Canon EF Adapter",
    "FocalLength": "100.0 mm", "FNumber": 8.0, "ExposureTime": "1/13", "ISO": 100,
    "DateTimeOriginal": "2026:07:20 23:14:31", "OffsetTimeOriginal": "-04:00",
    }
G2P_TIF = {
    "Make": "Panasonic", "Model": "DMC-GX85",
    "Software": "Adobe Photoshop 27.9 (Macintosh)",
    "FocalLength": "0.0 mm", "FNumber": 0, "ExposureTime": "1/1600", "ISO": 200,
    "CreateDate": "2026:09:26 00:47:20-04:00",
    }
LR_DNG = {
    "Make": "Panasonic", "Model": "DMC-GX85",
    "Software": "Adobe Photoshop Lightroom Classic 15.5 (Macintosh)",
    "ExposureTime": "1/1600", "ISO": 200,
    "DateTimeOriginal": "2026:09:25 21:47:20",
    "CreateDate": "2026:09:26 00:47:20-04:00",
    }
DRUM = {
    "Make": "NewcolorV2 3.040004015 1.040004015 2.9600105286 2.9600105286 0.47502198815",
    "Software": "Adobe Photoshop CS5 Windows",
    "CreateDate": "2025:12:26 14:25:44-07:00",
    }

def tags(name: str, values: dict) -> dict:
    return scanner.scanner_tags(pathlib.Path(name), values)

class TestKeepsIfd0Make:
    @pytest.mark.parametrize("name", [ "a.ARW", "a.rw2", "a.NEF", "a.cr3" ])
    def test_raw(self, name):
        assert scanner.keeps_ifd0_make(pathlib.Path(name), {})

    def test_sony_dng(self):
        assert scanner.keeps_ifd0_make(pathlib.Path("a.dng"), { "Make": "SONY" })

    def test_other_dng(self):
        assert not scanner.keeps_ifd0_make(pathlib.Path("a.dng"), { "Make": "Panasonic" })

    def test_tif(self):
        assert not scanner.keeps_ifd0_make(pathlib.Path("a.tif"), { "Make": "SONY" })

class TestUntestedRaw:
    @pytest.mark.parametrize("name", [ "a.ARW", "a.rw2", "a.dng", "a.tif", "a.jpg" ])
    def test_tested_or_not_raw(self, name):
        assert not scanner.is_untested_raw(pathlib.Path(name))

    @pytest.mark.parametrize("name", [ "a.NEF", "a.cr3", "a.raf" ])
    def test_untested(self, name):
        assert scanner.is_untested_raw(pathlib.Path(name))

class TestScannerTags:
    def test_rw2(self):
        t = tags("_1010676.RW2", RW2)
        assert t == {
            A + "ScannerMaker": "Panasonic",
            A + "Scanner": "DMC-GX85",
            A + "ScannerSoftware": "Ver.1.2",
            P + "ScannerSerialNumber": "(XGR) 2017:09:15 no. 0158",
            P + "ScannerExposureTime": "1/1600",
            P + "ScannerISO": 200,
            P + "ScanDate": "2026:09:26 00:01:10",
            "XMP-exif:DateTimeDigitized": "2026:09:26 00:01:10",
            }

    def test_arw(self):
        t = tags("_DSC5737.ARW", ARW)
        assert t[P + "ScannerLens"] == "Zeiss ZE 100/2 T*"
        assert t[P + "ScannerFocalLength"] == 100.0
        assert t[P + "ScannerFNumber"] == 8.0
        assert t[P + "ScanDate"] == "2026:07:20 23:14:31-04:00"

    def test_converted_file_uses_xmp_createdate(self):
        t = tags("_1010676_48Bit_g2p0001.tif", G2P_TIF)
        assert t[P + "ScanDate"] == "2026:09:26 00:47:20-04:00"
        assert P + "ScannerFocalLength" not in t
        assert P + "ScannerFNumber" not in t

    def test_lightroom_dng_ignores_shifted_dto(self):
        t = tags("_1010676_48Bit_g2p0001.dng", LR_DNG)
        assert t[P + "ScanDate"] == "2026:09:26 00:47:20-04:00"

    def test_jpeg_without_xmp_uses_dto(self):
        t = tags("a.jpg", { "DateTimeOriginal": "2026:01:02 03:04:05", "OffsetTimeOriginal": "+01:00" })
        assert t[P + "ScanDate"] == "2026:01:02 03:04:05+01:00"

    def test_drum_scan_make_is_not_a_maker(self):
        t = tags("x_Negative.tif", DRUM)
        assert A + "ScannerMaker" not in t
        assert A + "Scanner" not in t
        assert t[P + "ScannerNotes"] == DRUM["Make"]
        assert t[A + "ScannerSoftware"] == "Adobe Photoshop CS5 Windows"

    def test_ifd0_iso_preferred(self):
        t = tags("a.rw2", { "IFD0:ISO": 200, "ISO": 400 })
        assert t[P + "ScannerISO"] == 200

    def test_ifd0_iso_alone(self):
        t = tags("a.rw2", { "IFD0:ISO": 200 })
        assert t[P + "ScannerISO"] == 200

    def test_serial_number_preferred(self):
        t = tags("a.jpg", { "SerialNumber": "123", "InternalSerialNumber": "abc" })
        assert t[P + "ScannerSerialNumber"] == "123"

    @pytest.mark.parametrize("lens", [ "NO-LENS", "Unknown (0)", "E-Mount, T-Mount, Other Lens or no lens", "n/a", "" ])
    def test_no_lens(self, lens):
        assert P + "ScannerLens" not in tags("a.jpg", { "LensModel": lens })

    def test_lens_type_fallback(self):
        t = tags("a.jpg", { "LensType": "Lumix G Macro 30mm F2.8" })
        assert t[P + "ScannerLens"] == "Lumix G Macro 30mm F2.8"

    def test_empty(self):
        assert tags("a.jpg", {}) == {}

class TestScanLensTags:
    def test_lens_entry(self):
        entry = {
            "XMP:LensManufacturer": "Panasonic", "XMP:LensModel": "Lumix G Macro 30mm F2.8",
            "EXIF:FocalLength": "30.0 mm", "EXIF:MaxApertureValue": 2.8,
            }
        assert scanner.scan_lens_tags(entry) == {
            P + "ScannerLens": "Panasonic Lumix G Macro 30mm F2.8",
            P + "ScannerFocalLength": 30.0,
            }

    def test_empty_entry(self):
        assert scanner.scan_lens_tags({}) == {}

class TestClearUnsetTags:
    def test_nothing_set(self):
        cleared = scanner.clear_unset_tags({})
        for tag in ( "ExifIFD:ExposureTime", "ExifIFD:FNumber", "ExifIFD:ISO", "IFD0:ISO",
                     "ExifIFD:FocalLength", "ExifIFD:LensModel", "ExifIFD:LensInfo",
                     "ExifIFD:SerialNumber", "XMP-aux:Lens" ):
            assert cleared[tag] == "-"

    def test_same_tag_any_group_in_family(self):
        cleared = scanner.clear_unset_tags({
            "ExifIFD:ExposureTime": "1/125",
            "EXIF:ISO": 400,
            "XMP:LensModel": "FD 50mm f/1.4",
            })
        assert "ExifIFD:ExposureTime" not in cleared
        assert "ExifIFD:ISO" not in cleared
        assert "IFD0:ISO" not in cleared
        assert "XMP-exifEX:LensModel" not in cleared
        # the same name in the other family is still cleared
        assert cleared["XMP-exif:ISO"] == "-"
        assert cleared["ExifIFD:LensModel"] == "-"
        assert cleared["ExifIFD:FNumber"] == "-"

    def test_scanner_tags_dont_count(self):
        cleared = scanner.clear_unset_tags({ P + "ScannerFNumber": 8.0 })
        assert cleared["ExifIFD:FNumber"] == "-"

class TestFileValues:
    def test_groups_removed(self):
        raw = {
            "SourceFile": "a.rw2",
            "IFD0:Make": "Panasonic",
            "IFD0:ISO": 200,
            "ExifIFD:ISO": 400,
            "Panasonic:InternalSerialNumber": "x",
            }
        assert scanner.file_values(raw) == {
            "SourceFile": "a.rw2",
            "Make": "Panasonic",
            "IFD0:ISO": 200,
            "ISO": 400,
            "InternalSerialNumber": "x",
            }
