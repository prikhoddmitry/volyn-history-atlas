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
PDF_URLS = [
    "https://shron.org/server/api/core/bitstreams/f210989b-69d1-4cfb-890d-8f46bf23da00/content",
    "https://chtyvo.shron.org/authors/Hupalo_Vira/Berestianski_kurhanni_mohylnyky_kintsia_X-XII_st.pdf",
]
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
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
        "Referer": "https://chtyvo.shron.org/authors/Hupalo_Vira/Berestianski_kurhanni_mohylnyky_kintsia_X-XII_st/",
    }
    last_error = None
    with tempfile.NamedTemporaryFile(prefix="hupalo-2006-", suffix=".pdf") as tmp:
        for source_url in PDF_URLS:
            try:
                digest = hashlib.sha256()
                total = 0
                response = requests.get(
                    source_url, headers=headers, stream=True, timeout=(30, 180),
                    allow_redirects=True,
                )
                if response.status_code != 200:
                    last_error = f"HTTP {response.status_code} from {source_url}"
                    print(f"Source endpoint unavailable: {last_error}")
                    response.close()
                    continue
                tmp.seek(0)
                tmp.truncate(0)
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    total += len(chunk)
                    digest.update(chunk)
                    tmp.write(chunk)
                response.close()
                tmp.flush()
                actual_sha = digest.hexdigest()
                if actual_sha != EXPECTED_SHA256:
                    last_error = (
                        f"SHA-256 mismatch from {source_url}: {actual_sha}"
                    )
                    print(f"Refusing unverified source: {last_error}")
                    continue
                print(f"Verified source download from {source_url}")
                break
            except requests.RequestException as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                print(f"Source endpoint failed: {source_url}: {last_error}")
        else:
            raise RuntimeError(
                "Could not retrieve the exact verified Hupalo 2006 PDF from "
                f"the available source URLs. Last error: {last_error}"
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
