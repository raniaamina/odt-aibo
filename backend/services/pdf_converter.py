import subprocess
from pathlib import Path


class LibreOfficeNotFoundError(RuntimeError):
    pass


def convert_odt_to_pdf(odt_path: Path, out_dir: Path) -> Path:
    """Convert ODT to PDF using LibreOffice headless. Returns path to generated PDF."""
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(
            [
                "libreoffice", "--headless",
                "--convert-to", "pdf",
                "--outdir", str(out_dir),
                str(odt_path),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except FileNotFoundError as e:
        raise LibreOfficeNotFoundError(
            "LibreOffice is not installed. Install it to enable PDF export."
        ) from e
    if result.returncode != 0:
        raise RuntimeError(f"LibreOffice conversion failed: {result.stderr}")
    pdf_name = odt_path.stem + ".pdf"
    pdf_path = out_dir / pdf_name
    if not pdf_path.exists():
        raise RuntimeError(f"Expected PDF at {pdf_path} but it does not exist")
    return pdf_path
