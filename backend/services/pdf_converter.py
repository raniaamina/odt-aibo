import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

_lo_lock = threading.Lock()


class LibreOfficeNotFoundError(RuntimeError):
    pass


def _clean_subprocess_env(lo_bin: str) -> dict[str, str]:
    """Restore clean host environment when running inside a venv or PyInstaller bundle."""
    env = os.environ.copy()
    meipass = getattr(sys, "_MEIPASS", None)

    if "LD_LIBRARY_PATH_ORIG" in env:
        orig_ld = env.pop("LD_LIBRARY_PATH_ORIG")
        if orig_ld:
            env["LD_LIBRARY_PATH"] = orig_ld
        else:
            env.pop("LD_LIBRARY_PATH", None)
    elif meipass and "LD_LIBRARY_PATH" in env:
        parts = [p for p in env["LD_LIBRARY_PATH"].split(os.pathsep) if p != meipass]
        if parts:
            env["LD_LIBRARY_PATH"] = os.pathsep.join(parts)
        else:
            env.pop("LD_LIBRARY_PATH", None)

    if meipass:
        for var in ("OPENSSL_MODULES", "TCL_LIBRARY", "TK_LIBRARY", "GDK_PIXBUF_MODULE_FILE", "QT_PLUGIN_PATH"):
            if var in env and meipass in env[var]:
                env.pop(var, None)
        if "XDG_DATA_DIRS" in env:
            cleaned = [p for p in env["XDG_DATA_DIRS"].split(os.pathsep) if meipass not in p]
            if cleaned:
                env["XDG_DATA_DIRS"] = os.pathsep.join(cleaned)
            else:
                env.pop("XDG_DATA_DIRS", None)

    # Use a clean system PATH (avoid venv/conda/pyenv/MEIPASS shims interfering with LibreOffice)
    lo_dir = str(Path(lo_bin).parent)
    sys_paths = ["/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin"]
    if lo_dir not in sys_paths:
        sys_paths.insert(0, lo_dir)
    env["PATH"] = os.pathsep.join(sys_paths)

    return env


def convert_odt_to_pdf(odt_path: Path, out_dir: Path) -> Path:
    """Convert ODT to PDF using LibreOffice headless. Returns path to generated PDF."""
    lo_bin = shutil.which("libreoffice")
    if not lo_bin:
        raise LibreOfficeNotFoundError(
            "LibreOffice is not installed. Install it to enable PDF export."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    with _lo_lock, tempfile.TemporaryDirectory(prefix="lo_profile_") as profile_dir:
        try:
            result = subprocess.run(
                [
                    lo_bin,
                    f"-env:UserInstallation=file://{profile_dir}",
                    "--headless",
                    "--norestore",
                    "--convert-to", "pdf",
                    "--outdir", str(out_dir),
                    str(odt_path),
                ],
                capture_output=True,
                text=True,
                timeout=120,
                env=_clean_subprocess_env(lo_bin),
            )
        except FileNotFoundError as e:
            raise LibreOfficeNotFoundError(
                "LibreOffice is not installed. Install it to enable PDF export."
            ) from e
    if result.returncode != 0:
        raise RuntimeError(f"LibreOffice conversion failed: {result.stderr or result.stdout}")
    pdf_name = odt_path.stem + ".pdf"
    pdf_path = out_dir / pdf_name
    if not pdf_path.exists():
        raise RuntimeError(f"Expected PDF at {pdf_path} but it does not exist")
    return pdf_path
