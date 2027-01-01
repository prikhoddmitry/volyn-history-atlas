#!/usr/bin/env python3
"""Build reader-facing galleries from source pages with verified reuse licenses.

The PDF originals are fetched from their public publisher/repository URLs on
first build, checked against publisher-source checksums, and rendered as full
PDF pages (no crops or content edits). Rendered WebP pages are stored in the
project asset tree and copied into the GitHub Pages site by build_volyn_atlas.py.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import tempfile
from pathlib import Path
from typing import Any

import fitz
import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSET_ROOT = ROOT / "projects/volyn-history/assets/licensed-publications"
SITE_CARDS = ROOT / "docs/atlas/cards"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
BUILD_SPEC_VERSION = "2027-01-01-v1"
RENDER_SCALE = 2.5
WEBP_QUALITY = 92

SOURCES: list[dict[str, Any]] = [
    {
        "id": "berestiane-sermen-hupalo-1995",
        "title": "В. Д. Гупало. Дослідження курганного могильника в урочищі Сермень біля села Берестяне",
        "citation": "Гупало В. Д. Дослідження курганного могильника в урочищі Сермень біля села Берестяне // Materiały i Sprawozdania Rzeszowskiego Ośrodka Archeologicznego. T. XVI. Rzeszów, 1995. S. 143–163.",
        "url": "https://msroa.muzeum.rzeszow.pl/wp-content/uploads/2021/07/6.-Hupalo_1.pdf",
        "publisher_page": "https://msroa.muzeum.rzeszow.pl/en/for-authors/",
        "license": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "license_url": LICENSE_URL,
        "checksum_algorithm": "sha256",
        "checksum": "8abf837396f8c44e5e6d1aadc865c1183636e2406c7ff29ea7d369145132edf7",
        "pdf_page_count": 21,
        "pages": [{"pdf_page": i, "printed_page": 142 + i} for i in range(1, 22)],
        "cards": {"berestiane-cat-08-kurgan-sermen.html": list(range(1, 22))},
    },
    {
        "id": "berestiane-maidan-hupalo-1996",
        "title": "В. Д. Гупало. Дослідження курганного могильника в урочищі Майдан біля села Берестяне",
        "citation": "Гупало В. Д. Дослідження курганного могильника в урочищі Майдан біля села Берестяне // Materiały i Sprawozdania Rzeszowskiego Ośrodka Archeologicznego. T. XVII. Rzeszów, 1996. S. 113–129.",
        "url": "https://msroa.muzeum.rzeszow.pl/wp-content/uploads/2021/09/8.Hupalo.pdf",
        "publisher_page": "https://msroa.muzeum.rzeszow.pl/en/2021/09/17/materials-and-reports-of-the-rzeszow-archeological-center-volume-17-1996/",
        "license": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "license_url": LICENSE_URL,
        "checksum_algorithm": "sha256",
        "checksum": "e89c7071362e19be47c7e6558321a3d3e2e79d5e9f6f49f9412d16649546ba8f",
        "pdf_page_count": 17,
        "pages": [{"pdf_page": i, "printed_page": 112 + i} for i in range(1, 18)],
        "cards": {"berestiane-cat-04-kurgan-maidan.html": list(range(1, 18))},
    },
    {
        "id": "berestiane-holovy-hupalo-1999",
        "title": "W. D. Hupało. Wyniki badań na cmentarzysku kurhanowym koło wsi Bereściany na Wołyniu",
        "citation": "Hupało W. D. Wyniki badań na cmentarzysku kurhanowym koło wsi Bereściany na Wołyniu // Materiały i Sprawozdania Rzeszowskiego Ośrodka Archeologicznego. T. XX. Rzeszów, 1999. S. 233–256.",
        "url": "https://msroa.muzeum.rzeszow.pl/wp-content/uploads/2021/07/8.-Hupalo.pdf",
        "publisher_page": "https://msroa.muzeum.rzeszow.pl/en/2021/09/17/materials-and-reports-of-the-rzeszow-archeological-center-volume-20-1999/",
        "license": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "license_url": LICENSE_URL,
        "checksum_algorithm": "sha256",
        "checksum": "a1954e7618df0fa24464dad9eba5b41fe71ea644528bdf0fa227791eb5655664",
        "pdf_page_count": 24,
        "pages": [{"pdf_page": i, "printed_page": 232 + i} for i in range(1, 25)],
        "cards": {"berestiane-cat-10-kurgan-holovy.html": list(range(1, 25))},
    },
    {
        "id": "peresopnytsia-tersky-msroa-1996",
        "title": "С. В. Терський. Підсумки археологічних досліджень дитинця та передмість городища Пересопниці на Волині",
        "citation": "Терський С. В. Підсумки археологічних досліджень дитинця та передмість городища Пересопниці на Волині // Materiały i Sprawozdania Rzeszowskiego Ośrodka Archeologicznego. T. XVII. Rzeszów, 1996. S. 305–309.",
        "url": "https://msroa.muzeum.rzeszow.pl/wp-content/uploads/2021/09/19.Tereskij.pdf",
        "publisher_page": "https://msroa.muzeum.rzeszow.pl/en/2021/09/17/materials-and-reports-of-the-rzeszow-archeological-center-volume-17-1996/",
        "license": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "license_url": LICENSE_URL,
        "checksum_algorithm": "sha256",
        "checksum": "14543a45d7e7e7b952ef4613ca45128e32e9c598b808fd63ae30e7eb146bd6f6",
        "pdf_page_count": 5,
        "pages": [{"pdf_page": i, "printed_page": 304 + i} for i in range(1, 6)],
        "cards": {"peresopnytsia-detynets-shpykhliar.html": list(range(1, 6))},
    },
    {
        "id": "peresopnytsia-adu-2023-zenodo",
        "title": "І. Білько, Б. Прищепа, В. Коцюбайло; В. Коцюбайло. Розвідки та обстеження в Пересопниці",
        "citation": "Білько І., Прищепа Б., Коцюбайло В. Розвідки в уроч. Пастівник у с. Пересопниця // Археологічні дослідження в Україні, 2023. Київ, 2025. С. 125–127; Коцюбайло В. Обстеження пам’яток давньоруської доби в с. Пересопниця. Там само. С. 128–129.",
        "url": "https://zenodo.org/records/18055819/files/ADU_2023%20%282%29.pdf?download=1",
        "publisher_page": "https://zenodo.org/records/18055819",
        "license": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "license_url": LICENSE_URL,
        "checksum_algorithm": "md5",
        "checksum": "b3157171543c94276e4b9fd23ec45bcf",
        "pdf_page_count_min": 129,
        "pages": [{"pdf_page": i, "printed_page": i} for i in range(125, 130)],
        "cards": {
            "peresopnytsia-pastivnyk-settlement-1.html": [125, 126, 127],
            "peresopnytsia-detynets-shpykhliar.html": [128, 129],
        },
        "card_notes": {
            "peresopnytsia-detynets-shpykhliar.html": "Страницы 128–129 — часть обзорного обследования Пересопницы: в тексте рассматриваются детинец, Пастівник и Мигор. Схема на с. 128 показывает девять пунктов обследования и не является отдельным планом детинца.",
        },
    },
]


def sha_bytes(data: bytes, algo: str) -> str:
    h = hashlib.new(algo)
    h.update(data)
    return h.hexdigest()


def spec_fingerprint() -> str:
    payload = json.dumps(SOURCES, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(BUILD_SPEC_VERSION.encode() + payload).hexdigest()


def expected_output_paths(source: dict[str, Any]) -> list[Path]:
    return [ASSET_ROOT / source["id"] / f"page-{p['pdf_page']:03d}-print-{p['printed_page']}.webp" for p in source["pages"]]


def existing_assets_valid() -> bool:
    manifest_path = ASSET_ROOT / "manifest.json"
    if not manifest_path.exists():
        return False
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    if manifest.get("spec_fingerprint") != spec_fingerprint():
        return False
    hashes = manifest.get("images", {})
    for source in SOURCES:
        for p in expected_output_paths(source):
            rel = p.relative_to(ASSET_ROOT).as_posix()
            if not p.exists() or rel not in hashes:
                return False
            if sha_bytes(p.read_bytes(), "sha256") != hashes[rel]:
                return False
    return True


def download_source(source: dict[str, Any], local_source_dir: Path | None = None) -> bytes:
    if local_source_dir:
        candidates = [
            local_source_dir / f"{source['id']}.pdf",
            local_source_dir / source["id"],
        ]
        for path in candidates:
            if path.is_file():
                data = path.read_bytes()
                break
        else:
            raise FileNotFoundError(f"Missing local source for {source['id']}; checked {candidates}")
    else:
        response = requests.get(
            source["url"],
            timeout=(25, 180),
            headers={"User-Agent": "Volyn-Geohistorical-Atlas/1.0; licensed page rendering"},
        )
        response.raise_for_status()
        data = response.content

    if not data.startswith(b"%PDF-"):
        raise RuntimeError(f"Download for {source['id']} is not a PDF")
    actual = sha_bytes(data, source["checksum_algorithm"])
    if actual.lower() != source["checksum"].lower():
        raise RuntimeError(
            f"Checksum mismatch for {source['id']}: expected {source['checksum']}, got {actual}; no pages published"
        )
    return data


def full_page_image(page: fitz.Page, doc: fitz.Document) -> Image.Image:
    """Extract a single page-sized scan without resampling; otherwise render full page."""
    images = page.get_images(full=True)
    if len(images) == 1:
        xref = images[0][0]
        rects = page.get_image_rects(xref)
        if len(rects) == 1:
            rect = rects[0]
            bounds = page.rect
            if rect.width >= bounds.width * 0.90 and rect.height >= bounds.height * 0.90:
                embedded = doc.extract_image(xref)
                image = Image.open(io.BytesIO(embedded["image"])).convert("RGB")
                sx = image.width / rect.width
                sy = image.height / rect.height
                canvas_w = max(1, round(bounds.width * sx))
                canvas_h = max(1, round(bounds.height * sy))
                canvas = Image.new("RGB", (canvas_w, canvas_h), "white")
                px = round((rect.x0 - bounds.x0) * sx)
                py = round((rect.y0 - bounds.y0) * sy)
                canvas.paste(image, (px, py))
                return canvas
    pix = page.get_pixmap(matrix=fitz.Matrix(RENDER_SCALE, RENDER_SCALE), alpha=False, annots=True)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def render_source(source: dict[str, Any], data: bytes) -> dict[str, str]:
    doc = fitz.open(stream=data, filetype="pdf")
    expected_count = source.get("pdf_page_count")
    if expected_count is not None and len(doc) != expected_count:
        raise RuntimeError(f"Unexpected PDF page count for {source['id']}: {len(doc)} != {expected_count}")
    min_count = source.get("pdf_page_count_min")
    if min_count is not None and len(doc) < min_count:
        raise RuntimeError(f"PDF {source['id']} has only {len(doc)} pages; need at least {min_count}")

    hashes: dict[str, str] = {}
    out_dir = ASSET_ROOT / source["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    for entry in source["pages"]:
        index = entry["pdf_page"] - 1
        if index < 0 or index >= len(doc):
            raise RuntimeError(f"PDF page out of range for {source['id']}: {entry['pdf_page']}")
        page = doc.load_page(index)
        image = full_page_image(page, doc)
        output = out_dir / f"page-{entry['pdf_page']:03d}-print-{entry['printed_page']}.webp"
        image.save(output, "WEBP", quality=WEBP_QUALITY, method=0)
        rel = output.relative_to(ASSET_ROOT).as_posix()
        hashes[rel] = sha_bytes(output.read_bytes(), "sha256")
        print(f"RENDERED {source['id']} PDF p.{entry['pdf_page']} / print p.{entry['printed_page']} => {rel} ({image.width}x{image.height})")
    doc.close()
    return hashes


def prepare(local_source_dir: Path | None = None) -> None:
    ASSET_ROOT.mkdir(parents=True, exist_ok=True)
    if not local_source_dir and existing_assets_valid():
        print("Licensed publication pages already exist and pass SHA-256 verification; reusing committed assets.")
        return

    all_hashes: dict[str, str] = {}
    for source in SOURCES:
        print(f"FETCH {source['id']}: {source['url']}")
        data = download_source(source, local_source_dir)
        print(f"VERIFIED {source['id']}: {len(data)} bytes; {source['checksum_algorithm']}={source['checksum']}")
        all_hashes.update(render_source(source, data))

    manifest = {
        "build_spec_version": BUILD_SPEC_VERSION,
        "spec_fingerprint": spec_fingerprint(),
        "rendering": {
            "format": "WebP",
            "fallback_render_scale": RENDER_SCALE,
            "quality": WEBP_QUALITY,
            "page_handling": "full PDF page; no crop, annotation, watermark, color or content editing",
            "technical_change": "PDF page rasterized to WebP solely for browser display",
        },
        "license_notice": "Each publication page is redistributed under the license stated for that source. Third-party material separately credited by a source remains subject to its own rights.",
        "sources": SOURCES,
        "images": all_hashes,
    }
    (ASSET_ROOT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"MANIFEST: {len(all_hashes)} full-page images written to {ASSET_ROOT}")


def gallery_html(source: dict[str, Any], page_entries: list[dict[str, Any]], card_note: str | None = None) -> str:
    source_id = html.escape(source["id"])
    title = html.escape(source["title"])
    citation = html.escape(source["citation"])
    original_url = html.escape(source["url"], quote=True)
    publisher_url = html.escape(source["publisher_page"], quote=True)
    license_url = html.escape(source["license_url"], quote=True)
    license_name = html.escape(source["license"])
    pages_html = []
    for p in page_entries:
        rel = f"../assets/licensed-publications/{source_id}/page-{p['pdf_page']:03d}-print-{p['printed_page']}.webp"
        rel_esc = html.escape(rel, quote=True)
        label = f"Печатная с. {p['printed_page']} · PDF-лист {p['pdf_page']}"
        alt = f"Полная страница источника: {source['title']}, печатная страница {p['printed_page']}"
        pages_html.append(
            f'<figure class="licensed-page"><a href="{rel_esc}" target="_blank" rel="noopener" aria-label="Открыть полную страницу {p["printed_page"]}">'
            f'<img src="{rel_esc}" alt="{html.escape(alt, quote=True)}" loading="lazy" decoding="async"></a>'
            f'<figcaption>{html.escape(label)}</figcaption></figure>'
        )
    note_html = f'<p class="licensed-gallery-note">{html.escape(card_note)}</p>' if card_note else ""
    return f'''<!-- LICENSED_GALLERY:{source_id} -->
<section class="licensed-gallery" id="licensed-{source_id}">
  <h2>Графические материалы: {title}</h2>
  <p class="licensed-attribution"><strong>Источник:</strong> {citation}<br>
  <a href="{original_url}" target="_blank" rel="noopener">Оригинальный PDF</a> ·
  <a href="{publisher_url}" target="_blank" rel="noopener">Страница издания</a> ·
  <a href="{license_url}" target="_blank" rel="license noopener">{license_name}</a></p>
  <p class="licensed-rights">Полные страницы воспроизведены без обрезки и содержательного редактирования. Единственное техническое преобразование — растеризация страниц PDF в WebP для отображения в браузере. Атрибуция дана по автору, названию, изданию и печатной пагинации.</p>
  {note_html}
  <div class="licensed-gallery-grid">{''.join(pages_html)}</div>
</section>'''


def inject() -> None:
    manifest_path = ASSET_ROOT / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Run prepare first: {manifest_path} not found")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_card: dict[str, list[tuple[dict[str, Any], list[dict[str, Any]], str | None]]] = {}
    for source in manifest["sources"]:
        page_lookup = {p["pdf_page"]: p for p in source["pages"]}
        for card, pdf_pages in source["cards"].items():
            entries = [page_lookup[n] for n in pdf_pages]
            note = source.get("card_notes", {}).get(card)
            by_card.setdefault(card, []).append((source, entries, note))

    css = '''
.licensed-gallery{margin:34px 0 8px;padding:20px;background:#f8faf6;border:1px solid #dfe7df;border-radius:11px}
.licensed-gallery h2{margin-top:0}
.licensed-attribution,.licensed-rights,.licensed-gallery-note{font-size:13px;line-height:1.55}
.licensed-attribution{color:#344c45}
.licensed-rights{color:#68766f}
.licensed-gallery-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin-top:18px;align-items:start}
.licensed-page{margin:0;padding:8px;background:#fff;border:1px solid #dedbcf;border-radius:7px}
.licensed-page a{display:block;line-height:0}
.licensed-page img{display:block;width:100%;height:auto;max-height:300px;object-fit:contain;background:#f1f0eb;margin:0;border:0;border-radius:3px}
.licensed-page figcaption{font-size:12px;line-height:1.4;text-align:center;color:#59675f;margin-top:8px}
@media(max-width:650px){.licensed-gallery{padding:13px}.licensed-gallery-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.licensed-page img{max-height:250px}}
'''

    for card_name, galleries in by_card.items():
        card_path = SITE_CARDS / card_name
        if not card_path.exists():
            raise FileNotFoundError(f"Target HTML card was not built: {card_path}")
        page_text = card_path.read_text(encoding="utf-8")
        snippets = []
        for source, entries, note in galleries:
            if f'<!-- LICENSED_GALLERY:{source["id"]} -->' in page_text:
                continue
            snippets.append(gallery_html(source, entries, note))
        if not snippets:
            print(f"SKIP already injected: {card_name}")
            continue
        if "</style>" in page_text and ".licensed-gallery-grid" not in page_text:
            page_text = page_text.replace("</style>", css + "\n</style>", 1)
        insertion = "\n" + "\n".join(snippets) + "\n"
        if "</article>" not in page_text:
            raise RuntimeError(f"Card lacks closing article element: {card_path}")
        page_text = page_text.replace("</article>", insertion + "</article>", 1)
        card_path.write_text(page_text, encoding="utf-8")
        print(f"INJECTED {len(snippets)} licensed gallery block(s) into {card_name}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "inject"))
    parser.add_argument("--local-source-dir", type=Path, default=None, help="Use local test PDFs named <source-id>.pdf")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.local_source_dir)
    else:
        inject()


if __name__ == "__main__":
    main()
