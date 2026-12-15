##############################################################################
#
# Name: scanner.py
#
# Function:
#       Scanner metadata: what to read from the file being annotated, the
#       scanner tags made from it, and the standard tags to clear so that
#       the scanner's settings aren't taken for the film shot's.
#
# Copyright notice and license:
#       See LICENSE.md
#
# Author:
#       Terry Moore
#
##############################################################################

import pathlib
import re

P = "XMP-AnnotateFilmScans:"
A = "XMP-AnalogExif:"

TAG_SCANNER_FNUMBER = P + "ScannerFNumber"

# Raw formats: vendor maker notes depend on IFD0 Make/Model, and
# DateTimeOriginal is the time the scanner took the picture.
RAW_SUFFIXES = frozenset({
    ".3fr", ".arw", ".cr2", ".cr3", ".crw", ".erf", ".iiq", ".kdc", ".mef",
    ".mos", ".mrw", ".nef", ".nrw", ".orf", ".pef", ".raf", ".rw2", ".rwl",
    ".sr2", ".srf", ".srw", ".x3f",
    })

# Raw formats tested with annotate-film-scans. The others are treated
# the same way, with a warning.
TESTED_RAW_SUFFIXES = frozenset({ ".arw", ".rw2" })

# exiftool arguments for the read pass, which uses -G1; file_values()
# turns its JSON keys into bare tag names. IFD0:ISO (Panasonic raw) keeps
# its group, apart from ExifIFD:ISO.
READ_TAGS = [
    "-IFD0:Make", "-IFD0:Model", "-IFD0:Software", "-IFD0:ISO",
    "-SerialNumber", "-InternalSerialNumber",
    "-LensModel", "-LensType",
    "-ExifIFD:FocalLength", "-ExifIFD:FNumber", "-ExifIFD:ExposureTime", "-ExifIFD:ISO",
    "-ExifIFD:DateTimeOriginal", "-ExifIFD:OffsetTimeOriginal",
    "-XMP:CreateDate",
    ]

# Standard tags that may hold the scanner's values. Each is cleared
# unless the settings or shot info give a value for the same tag name in
# the same family (EXIF or XMP).
CLEARABLE_TAGS = [
    "ExifIFD:ExposureTime", "ExifIFD:ShutterSpeedValue",
    "ExifIFD:FNumber", "ExifIFD:ApertureValue", "ExifIFD:MaxApertureValue",
    "ExifIFD:ISO", "IFD0:ISO",
    "ExifIFD:FocalLength", "ExifIFD:FocalLengthIn35mmFormat",
    "ExifIFD:LensMake", "ExifIFD:LensModel", "ExifIFD:LensInfo",
    "ExifIFD:LensSerialNumber", "ExifIFD:SerialNumber",
    "XMP-exif:ExposureTime", "XMP-exif:ShutterSpeedValue",
    "XMP-exif:FNumber", "XMP-exif:ApertureValue", "XMP-exif:MaxApertureValue",
    "XMP-exif:ISO",
    "XMP-exif:FocalLength", "XMP-exif:FocalLengthIn35mmFilm",
    "XMP-exifEX:LensMake", "XMP-exifEX:LensModel", "XMP-exifEX:LensSpecification",
    "XMP-exifEX:LensSerialNumber", "XMP-exifEX:BodySerialNumber",
    "XMP-aux:Lens", "XMP-aux:LensInfo", "XMP-aux:LensSerialNumber", "XMP-aux:SerialNumber",
    ]

# exiftool's -json= import deletes a tag whose value is this (with -f)
DELETE = "-"

_NO_LENS = re.compile(r"no[- ]lens|^unknown|^n/a$|^none$|^-*$", flags=re.IGNORECASE)

# JSON keys that keep their group in file_values()
_GROUP_KEPT = frozenset({ "IFD0:ISO" })

def file_values(raw: dict) -> dict:
    """ the read pass's JSON object (-G1 keys), keyed by bare tag name """
    result = {}
    for key, value in raw.items():
        result[key if key in _GROUP_KEPT else key.rpartition(":")[2]] = value
    return result

def is_raw(path: pathlib.Path) -> bool:
    return path.suffix.lower() in RAW_SUFFIXES

def is_untested_raw(path: pathlib.Path) -> bool:
    return is_raw(path) and path.suffix.lower() not in TESTED_RAW_SUFFIXES

def keeps_ifd0_make(path: pathlib.Path, file_values: dict) -> bool:
    """ True if IFD0 Make/Model must not change (raw files and Sony DNGs) """
    if is_raw(path):
        return True
    return path.suffix.lower() == ".dng" and _text(file_values.get("Make")).upper() == "SONY"

def _text(value) -> str:
    return "" if value is None else str(value).strip()

def _positive(value) -> float | None:
    """ a number from a value like 8, "8.0" or "100.0 mm"; None if absent or 0 """
    match = re.match(r"\s*(\d+(\.\d*)?)", _text(value))
    if match is None:
        return None
    number = float(match.group(1))
    return number if number > 0 else None

def _with_offset(date: str, offset: str) -> str:
    return date + offset if date != "" and offset != "" else date

def scan_date(path: pathlib.Path, file_values: dict) -> str:
    """ when the scan was made, as exiftool date text; "" if unknown """
    dto = _with_offset(_text(file_values.get("DateTimeOriginal")),
                       _text(file_values.get("OffsetTimeOriginal")))
    if is_raw(path):
        return dto
    # Converted files carry the conversion time in XMP CreateDate; their
    # DateTimeOriginal, if any, may be shifted (Lightroom DNG from TIFF).
    return _text(file_values.get("CreateDate")) or dto

def scanner_tags(path: pathlib.Path, file_values: dict) -> dict:
    """ the scanner tags to write, from what the file says about its scanner """
    result = {}
    def put(tag: str, value) -> None:
        if value is not None and value != "":
            result[tag] = value

    make = _text(file_values.get("Make"))
    model = _text(file_values.get("Model"))
    if model != "":
        put(A + "ScannerMaker", make)
        put(A + "Scanner", model)
    else:
        # without a model, Make isn't a reliable maker name (drum scans
        # put scanner settings there)
        put(P + "ScannerNotes", make)
    put(A + "ScannerSoftware", _text(file_values.get("Software")))

    put(P + "ScannerSerialNumber",
        _text(file_values.get("SerialNumber")) or _text(file_values.get("InternalSerialNumber")))

    for lens in ( _text(file_values.get("LensModel")), _text(file_values.get("LensType")) ):
        if not _NO_LENS.search(lens):
            put(P + "ScannerLens", lens)
            break

    put(P + "ScannerFocalLength", _positive(file_values.get("FocalLength")))
    put(P + "ScannerFNumber", _positive(file_values.get("FNumber")))
    if _positive(file_values.get("ExposureTime")) is not None:
        put(P + "ScannerExposureTime", _text(file_values.get("ExposureTime")))
    # IFD0:ISO, where present, is the raw ISO; writing the film's
    # EXIF:ISO overwrites it
    iso = _positive(file_values.get("IFD0:ISO")) or _positive(file_values.get("ISO"))
    put(P + "ScannerISO", int(iso) if iso is not None else None)

    date = scan_date(path, file_values)
    put(P + "ScanDate", date)
    put("XMP-exif:DateTimeDigitized", date)
    return result

def scan_lens_tags(lens_entry: dict) -> dict:
    """ scanner tags for a scanning lens given as a lens settings entry """
    result = {}
    name = " ".join(
                _text(lens_entry[tag])
                for tag in ("XMP:LensManufacturer", "XMP:LensModel")
                if _text(lens_entry.get(tag)) != ""
                )
    if name != "":
        result[P + "ScannerLens"] = name
    focal = _positive(lens_entry.get("EXIF:FocalLength"))
    if focal is not None:
        result[P + "ScannerFocalLength"] = focal
    return result

def _family(group: str) -> str | None:
    if group.upper() in ("EXIF", "EXIFIFD", "IFD0"):
        return "EXIF"
    if group.upper().startswith("XMP"):
        return "XMP"
    return None

def clear_unset_tags(settings: dict) -> dict:
    """ deletions for the CLEARABLE_TAGS that settings don't set """
    written = set()
    for key in settings:
        group, _, name = key.rpartition(":")
        family = _family(group)
        if family is not None:
            written.add((family, name.lower()))

    result = {}
    for tag in CLEARABLE_TAGS:
        group, _, name = tag.rpartition(":")
        if (_family(group), name.lower()) not in written:
            result[tag] = DELETE
    return result
