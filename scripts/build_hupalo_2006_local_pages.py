#!/usr/bin/env python3
"""Save selected full-page scans from Hupalo (2006) for the Maydan hillfort card.

The source PDF is downloaded only during the first build. The saved page images
are retained in the repository; the complete monograph PDF is never committed.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile

import fitz
import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "projects/volyn-history/assets/external-source-pages"
PDF_URL = "https://shron.org/server/api/core/bitstreams/f210989b-69d1-4cfb-890d-8f46bf23da00/content"
EXPECTED_SHA256 = "61f911a5d1741a08cc70f4d55883f8632312f1cc6de36d2d8dff1272d654ffef"
PAGES = {
    9: "hupalo-2006-berestiane-pdf-page-009.webp",
    10: "hupalo-2006-berestiane-pdf-page-010.webp",
}
MAX_SIZE = (1800, 2800)


def valid_webp(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 20_000:
        return False
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    outputs = [DEST / name for name in PAGES.values()]
    if all(valid_webp(path) for path in outputs):
        print("Selected Hupalo 2006 PDF page images already exist; skipping re-download.")
        return

    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(prefix="hupalo-2006-", suffix=".pdf") as tmp:
        response = requests.get(PDF_URL, stream=True, timeout=(30, 180))
        response.raise_for_status()
        total = 0
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            digest.update(chunk)
            tmp.write(chunk)
        tmp.flush()

        actual_sha = digest.hexdigest()
        if actual_sha != EXPECTED_SHA256:
            raise RuntimeError(
                "Downloaded source PDF SHA-256 mismatch: "
                f"expected {EXPECTED_SHA256}, got {actual_sha}; refusing to render."
            )

        doc = fitz.open(tmp.name)
        if len(doc) != 121:
            raise RuntimeError(f"Unexpected source PDF page count: {len(doc)} (expected 121).")

        for page_number, filename in PAGES.items():
            page = doc[page_number - 1]
            pix = page.get_pixmap(matrix=fitz.Matrix(150 / 72, 150 / 72), alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            image.thumbnail(MAX_SIZE, Image.Resampling.LANCZOS)
            target = DEST / filename
            image.save(target, "WEBP", quality=94, method=6)
            if not valid_webp(target):
                raise RuntimeError(f"Rendered page image failed validation: {target}")
            print(
                f"Saved physical PDF page {page_number} as {target.relative_to(ROOT)} "
                f"({image.width}x{image.height}, {target.stat().st_size:,} bytes)."
            )

        doc.close()
        print(
            f"Verified source PDF: {total:,} bytes, SHA-256 {actual_sha}; "
            "only physical pages 9 and 10 were rendered."
        )


if __name__ == "__main__":
    main()
