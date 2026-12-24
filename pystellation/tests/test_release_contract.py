from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "suite-pythoine-component.json"
SOURCE_MANIFEST = ROOT / "pystellation" / "SOURCE_MANIFEST.sha256"
VERSION = "0.3.5"


def _load_json_without_duplicate_keys(path: Path) -> dict:
    def hook(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=hook)


def _normalised_text_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


def _source_manifest_entries() -> dict[str, str]:
    entries: dict[str, str] = {}
    for line in SOURCE_MANIFEST.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, sep, rel = line.partition("  ")
        assert sep == "  "
        assert len(digest) == 64
        assert rel not in entries
        entries[rel] = digest
    return entries


def test_root_structure_matches_release_contract():
    assert sorted(p.name for p in ROOT.iterdir() if p.is_file()) == [
        "LICENSE",
        "README.md",
        "main.py",
        "suite-pythoine-component.json",
    ]
    assert sorted(p.name for p in ROOT.iterdir() if p.is_dir()) == ["pystellation"]
    assert (ROOT / "pystellation" / "__init__.py").is_file()
    assert not (ROOT / "run.py").exists()
    assert not (ROOT / "src").exists()
    assert not (ROOT / "tests").exists()
    assert (ROOT / "pystellation" / "requirements.txt").is_file()
    assert (ROOT / "pystellation" / "pystellation.sh").is_file()
    assert (ROOT / "pystellation" / "README-0.2.8.md").is_file()


def test_component_manifest_is_authoritative_and_valid():
    data = _load_json_without_duplicate_keys(MANIFEST_PATH)
    assert data["id"] == "pystellation"
    assert data["name"] == "Pystellation"
    assert data["version"] == VERSION
    assert data["publisher_id"] == "brunonlinespace"
    assert data["component_kind"] == "extension"
    assert data["portable_command"] == ["main.py"]
    assert data["desktop_id"] == "pystellation"
    assert data["appstream_id"] == "io.github.brunonlinespace.pystellation"
    assert data["repository"] == "https://github.com/pythoine/pystellation"
    assert data["capabilities"] == {"routing": False, "open": False, "create": False}
    assert data["extensions"] == []


def test_version_interface_works_without_site_packages():
    result = subprocess.run(
        [sys.executable, "-S", str(ROOT / "main.py"), "--version"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout == f"Pystellation {VERSION}\n"
    assert result.stderr == ""


def test_readme_has_one_designated_current_release():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.count("Current release:") == 1
    assert f"Current release: **{VERSION}**" in readme


def test_approved_gplv3_license_is_present():
    license_path = ROOT / "LICENSE"
    assert license_path.is_file()
    assert _normalised_text_sha256(license_path) == (
        "972a178adadacfbdddec346b16d45fd4ed9937ec5e4a5bb46d8685ba4e73a0b1"
    )


def test_dependency_declaration_is_unambiguous():
    assert (ROOT / "pystellation" / "requirements.txt").read_text(encoding="utf-8").splitlines() == ["PySide6>=6.7"]
    assert not (ROOT / "pyproject.toml").exists()
    assert not (ROOT / "requirements.txt").exists()


def _assert_valid_png(path: Path) -> None:
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    offset = 8
    seen_ihdr = False
    seen_iend = False
    idat = bytearray()
    while offset < len(data):
        assert offset + 12 <= len(data)
        length = int.from_bytes(data[offset:offset + 4], "big")
        kind = data[offset + 4:offset + 8]
        payload_start = offset + 8
        payload_end = payload_start + length
        assert payload_end + 4 <= len(data)
        payload = data[payload_start:payload_end]
        expected_crc = int.from_bytes(data[payload_end:payload_end + 4], "big")
        assert zlib.crc32(kind + payload) & 0xFFFFFFFF == expected_crc
        if kind == b"IHDR":
            assert not seen_ihdr and length == 13
            width = int.from_bytes(payload[0:4], "big")
            height = int.from_bytes(payload[4:8], "big")
            assert width > 0 and height > 0
            seen_ihdr = True
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            assert length == 0
            seen_iend = True
            offset = payload_end + 4
            break
        offset = payload_end + 4
    assert seen_ihdr and seen_iend and idat
    assert offset == len(data)
    assert zlib.decompress(bytes(idat))


def test_declared_icon_exists_and_decodes():
    data = _load_json_without_duplicate_keys(MANIFEST_PATH)
    icon_rel = data["icon"]
    icon_path = ROOT / icon_rel
    assert icon_rel == "pystellation/assets/pystellation_logo.png"
    assert icon_path.is_file()
    _assert_valid_png(icon_path)


def test_source_manifest_has_complete_verified_coverage():
    entries = _source_manifest_entries()
    actual_files = {
        path.relative_to(ROOT).as_posix()
        for path in ROOT.rglob("*")
        if path.is_file() and path != SOURCE_MANIFEST
    }
    assert set(entries) == actual_files
    assert SOURCE_MANIFEST.relative_to(ROOT).as_posix() not in entries
    for rel, expected in entries.items():
        assert ".." not in Path(rel).parts
        path = ROOT / rel
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        assert actual == expected


def test_release_tree_has_no_python_cache_or_build_artifacts():
    names = {path.name for path in ROOT.rglob("*")}
    assert "__pycache__" not in names
    assert ".pytest_cache" not in names
    assert "build" not in names
    assert "dist" not in names
    assert not list(ROOT.rglob("*.pyc"))
    assert not list(ROOT.rglob("*.pyo"))


def test_main_py_is_executable_on_posix():
    if os.name == "posix":
        assert os.access(ROOT / "main.py", os.X_OK)
