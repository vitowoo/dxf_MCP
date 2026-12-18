"""DWG <-> DXF conversion helpers using ODA File Converter or LibreDWG."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

DXF_VERSION_TO_ODA = {
    "R12": "ACAD12",
    "R2000": "ACAD2000",
    "R2004": "ACAD2004",
    "R2007": "ACAD2007",
    "R2010": "ACAD2010",
    "R2013": "ACAD2013",
    "R2018": "ACAD2018",
}

ConversionBackend = Literal["oda", "libredwg"]


class ConverterUnavailableError(RuntimeError):
    """Raised when a DWG operation is requested but no converter binary is found."""


def _find_oda_executable() -> str | None:
    env_path = os.environ.get("ODA_FILE_CONVERTER_PATH")
    if env_path and Path(env_path).is_file():
        return env_path

    found = shutil.which("ODAFileConverter")
    if found:
        return found

    system = platform.system()
    candidates: list[Path] = []
    if system == "Windows":
        for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), r"C:\Program Files (x86)"):
            oda_dir = Path(root) / "ODA"
            if oda_dir.is_dir():
                candidates.extend(sorted(oda_dir.glob("ODAFileConverter*/ODAFileConverter.exe"), reverse=True))
    elif system == "Darwin":
        candidates.append(Path("/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter"))
    else:
        candidates.extend([
            Path("/usr/bin/ODAFileConverter"),
            Path("/usr/local/bin/ODAFileConverter"),
            Path("/opt/ODAFileConverter/ODAFileConverter"),
        ])

    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def _find_libredwg_tool(name: str) -> str | None:
    bin_dir = os.environ.get("LIBREDWG_BIN_DIR")
    if bin_dir:
        exe = Path(bin_dir) / (f"{name}.exe" if platform.system() == "Windows" else name)
        if exe.is_file():
            return str(exe)
    return shutil.which(name)


def get_converter_status() -> dict[str, object]:
    """Return detection status for available DWG <-> DXF conversion backends."""
    oda = _find_oda_executable()
    dwg2dxf = _find_libredwg_tool("dwg2dxf")
    dxf2dwg = _find_libredwg_tool("dxf2dwg")

    can_read_dwg = bool(oda or dwg2dxf)
    can_write_dwg = bool(oda or dxf2dwg)

    preferred_read: ConversionBackend | None = "oda" if oda else ("libredwg" if dwg2dxf else None)
    preferred_write: ConversionBackend | None = "oda" if oda else ("libredwg" if dxf2dwg else None)

    return {
        "dxf_native": True,
        "dwg_read_supported": can_read_dwg,
        "dwg_write_supported": can_write_dwg,
        "preferred_read_backend": preferred_read,
        "preferred_write_backend": preferred_write,
        "backends": {
            "oda_file_converter": {"available": bool(oda), "path": oda},
            "libredwg_dwg2dxf": {"available": bool(dwg2dxf), "path": dwg2dxf},
            "libredwg_dxf2dwg": {"available": bool(dxf2dwg), "path": dxf2dwg},
        },
        "setup_hint": (
            None
            if (can_read_dwg and can_write_dwg)
            else (
                "Install ODA File Converter (https://www.opendesign.com/guestfiles/oda_file_converter) "
                "or LibreDWG (dwg2dxf / dxf2dwg), or set ODA_FILE_CONVERTER_PATH / LIBREDWG_BIN_DIR."
            )
        ),
    }


def _run_oda(input_path: Path, output_path: Path, out_format: Literal["DXF", "DWG"], version: str) -> None:
    oda = _find_oda_executable()
    if not oda:
        raise ConverterUnavailableError(
            "ODA File Converter not found. Set ODA_FILE_CONVERTER_PATH or install ODA File Converter."
        )

    oda_version = DXF_VERSION_TO_ODA.get(version.upper(), "ACAD2018")
    with tempfile.TemporaryDirectory(prefix="oda_in_") as in_dir, tempfile.TemporaryDirectory(
        prefix="oda_out_"
    ) as out_dir:
        staged_in = Path(in_dir) / input_path.name
        shutil.copy2(input_path, staged_in)

        cmd = [
            oda,
            in_dir,
            out_dir,
            oda_version,
            out_format,
            "0",  # recurse subfolders
            "1",  # audit
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"ODA File Converter failed (exit {result.returncode}): {result.stderr or result.stdout}")

        target_ext = f".{out_format.lower()}"
        candidates = list(Path(out_dir).glob(f"*{target_ext}"))
        if not candidates:
            raise RuntimeError(
                f"ODA File Converter produced no {out_format} output. stdout={result.stdout!r}, stderr={result.stderr!r}"
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(candidates[0], output_path)


def dwg_to_dxf(dwg_path: str | Path, dxf_output_path: str | Path, target_version: str = "R2018") -> Path:
    """Convert a DWG file to DXF using the best available backend."""
    src = Path(dwg_path).expanduser().resolve()
    dst = Path(dxf_output_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"DWG file not found: {src}")

    if _find_oda_executable():
        _run_oda(src, dst, "DXF", target_version)
        return dst

    dwg2dxf = _find_libredwg_tool("dwg2dxf")
    if dwg2dxf:
        dst.parent.mkdir(parents=True, exist_ok=True)
        cmd = [dwg2dxf, "-y", "-o", str(dst), str(src)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        if result.returncode != 0 or not dst.is_file():
            raise RuntimeError(f"dwg2dxf failed (exit {result.returncode}): {result.stderr or result.stdout}")
        return dst

    raise ConverterUnavailableError(
        "Cannot read .dwg files because neither ODA File Converter nor LibreDWG (dwg2dxf) is installed. "
        "Install ODA File Converter or LibreDWG, or set ODA_FILE_CONVERTER_PATH / LIBREDWG_BIN_DIR."
    )


def dxf_to_dwg(dxf_path: str | Path, dwg_output_path: str | Path, target_version: str = "R2018") -> Path:
    """Convert a DXF file to DWG using the best available backend."""
    src = Path(dxf_path).expanduser().resolve()
    dst = Path(dwg_output_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"DXF file not found: {src}")

    if _find_oda_executable():
        _run_oda(src, dst, "DWG", target_version)
        return dst

    dxf2dwg = _find_libredwg_tool("dxf2dwg")
    if dxf2dwg:
        dst.parent.mkdir(parents=True, exist_ok=True)
        cmd = [dxf2dwg, "-y", "-o", str(dst), str(src)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        if result.returncode != 0 or not dst.is_file():
            raise RuntimeError(f"dxf2dwg failed (exit {result.returncode}): {result.stderr or result.stdout}")
        return dst

    raise ConverterUnavailableError(
        "Cannot write .dwg files because neither ODA File Converter nor LibreDWG (dxf2dwg) is installed. "
        "Install ODA File Converter or LibreDWG, or set ODA_FILE_CONVERTER_PATH / LIBREDWG_BIN_DIR."
    )
