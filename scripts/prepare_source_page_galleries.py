#!/usr/bin/env python3
"""Prepare verified full-page illustrations for otherwise unillustrated Volyn Atlas cards.

All source pages are rendered as complete PDF pages: no cropping, annotation,
watermark, retouching, or content editing. The output is stored in the shared
project asset tree and then copied into docs/atlas/assets by build_volyn_atlas.py.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import fitz
import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSET_ROOT = ROOT / "projects/volyn-history/assets/source-pages"
MANIFEST_PATH = ASSET_ROOT / "manifest.json"
BUILD_SPEC_VERSION = "2027-01-02-v1"
RENDER_SCALE = 2.2
WEBP_QUALITY = 90

SOURCES: list[dict[str, Any]] = [
    {
        "id": "hupalo-berestiane-2006",
        "title": "В. Гупало. Берестянські курганні могильники кінця X–XII століть",
        "citation": "Гупало В. Берестянські курганні могильники кінця X–XII століть. Львів, 2006. 108 с., 21 фото.",
        "urls": [
            "https://chtyvo.shron.org/authors/Hupalo_Vira/Berestianski_kurhanni_mohylnyky_kintsia_X-XII_st.pdf",
            "https://shron.org/server/api/core/bitstreams/f210989b-69d1-4cfb-890d-8f46bf23da00/content",
            "https://chtyvo.org.ua/authors/Hupalo_Vira/Berestianski_kurhanni_mohylnyky_kintsia_X-XII_st.pdf",
        ],
        "sha256": "61f911a5d1741a08cc70f4d55883f8632312f1cc6de36d2d8dff1272d654ffef",
        "page_count": 121,
        "pages": [
            {"pdf_page": 7, "print_page": None, "element": "Фото 1 — ров между валами городища Бичалка"},
            {"pdf_page": 8, "print_page": None, "element": "Фото 2–3 — внутренний вал и территория городища Бичалка"},
            {"pdf_page": 9, "print_page": 7, "element": "Рис. 2 — обзорная схема 14 местонахождений возле Берестян"},
            {"pdf_page": 10, "print_page": 8, "element": "Рис. 3 — керамика поселения Сермень; рис. 4 — отдельный план городища Майдан"},
            {"pdf_page": 11, "print_page": 9, "element": "Рис. 5 — материалы с поселения на территории села Берестяне"},
            {"pdf_page": 12, "print_page": 10, "element": "Рис. 6 — план городища Бичалка"},
            {"pdf_page": 13, "print_page": 11, "element": "Рис. 7–8 — план разведочного раскопа и материалы"},
            {"pdf_page": 14, "print_page": 12, "element": "Рис. 9 — материалы культурного слоя"},
            {"pdf_page": 15, "print_page": 13, "element": "Рис. 10 — керамика"},
            {"pdf_page": 16, "print_page": 14, "element": "Рис. 11 — керамика"},
            {"pdf_page": 17, "print_page": 15, "element": "Рис. 12 — материалы культурного слоя"},
        ],
    },
    {
        "id": "pryshchepa-pohorynnia-2006",
        "title": "Б. А. Прищепа. Слов’яно-руські фортеці IX–XIII ст. у Погоринні",
        "citation": "Прищепа Б. А. Слов’яно-руські фортеці IX–XIII ст. у Погоринні // Вісник Національного університету «Львівська політехніка». № 571. Львів, 2006. С. 105–112.",
        "urls": [
            "https://ena.lpnu.ua/bitstreams/e3115ea4-eb1d-48f4-9ee4-24a117131de1/download",
        ],
        "sha256": "3cb0fc82fe1a1060c283a8685e0fec6eed525e24b4e496145b985884af97d851",
        "page_count": 8,
        "pages": [
            {"pdf_page": 2, "print_page": 106, "element": "Рис. 1 — региональная схема городищ IX–XIII вв. Пункт 47 — Заріцьк"},
        ],
    },
    {
        "id": "klevan-museum-2020",
        "title": "О. Войтюк, Ю. Долженко. Работы в крипте Благовещенского костёла в Клевани",
        "citation": "Войтюк О., Долженко Ю. Роботи у крипті римсько-католицького Благовіщенського костелу в селищі Клевань // Наукові записки Рівненського обласного краєзнавчого музею. Вип. XVIII. Рівне, 2020. С. 21–25.",
        "urls": [
            "https://museum.rv.gov.ua/uploads/files/scientific-notes-of-the-rokm/2020/%D0%9D%D0%B0%D1%83%D0%BA%D0%BE%D0%B2%D1%96_%D0%B7%D0%B0%D0%BF%D0%B8%D1%81%D0%BA%D0%B8%20%D0%A0%D0%9E%D0%9A%D0%9C_%D0%92%D0%B8%D0%BF18(2020).pdf",
        ],
        "sha256": "0605b5e04f2a348e43448e1c5d81d44d975b9bfe5aafb2964ac0b07acb23415d",
        "page_count": 244,
        "pages": [
            {"pdf_page": 22, "print_page": 23, "element": "Рис. 6 — план крипты № 1 с обозначением погребений"},
        ],
    },
    {
        "id": "tersky-nadstublia-2009",
        "title": "С. В. Терський. Оборонні укріплення Надстублянщини",
        "citation": "Терський С. В. Оборонні укріплення Надстублянщини — волості княжого міста Пересопниці у X–XIII ст. // Вісник Національного університету «Львівська політехніка». № 652. Львів, 2009. С. 14–19.",
        "urls": [
            "https://ena.lpnu.ua/bitstreams/35205f37-9668-4aa7-b4d8-95c73c84c739/download",
        ],
        "sha256": None,
        "page_count": 6,
        "required_page_text": {"2": ["Рис. 1.", "Перемилівка-Лукарівка"]},
        "pages": [
            {"pdf_page": 2, "print_page": 15, "element": "Рис. 1 — региональная схема укреплений Надстублянщины; зона «Перемилівка-Лукарівка»"},
        ],
    },
    {
        "id": "adu-2023-peresopnytsia",
        "title": "В. Коцюбайло. Обследование памятников древнерусского времени в Пересопнице",
        "citation": "Коцюбайло В. Обстеження пам’яток давньоруської доби в с. Пересопниця // Археологічні дослідження в Україні, 2023. Київ, 2025. С. 128–129.",
        "urls": [
            "https://zenodo.org/records/18055819/files/ADU_2023%20%282%29.pdf?download=1",
        ],
        "sha256": None,
        "md5": "b3157171543c94276e4b9fd23ec45bcf",
        "page_count": 244,
        "required_page_text": {"128": ["Рис. 1.", "північна окраїна"]},
        "pages": [
            {"pdf_page": 128, "print_page": 128, "element": "Рис. 1 — обзорный план Пересопницы; позиция 6 подписана «північна окраїна»"},
        ],
    },
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def spec_fingerprint() -> str:
    payload = json.dumps(SOURCES, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(BUILD_SPEC_VERSION.encode("utf-8") + payload).hexdigest()


def image_name(page: dict[str, Any]) -> str:
    return f"page-{page['pdf_page']:03d}.webp"


def existing_assets_valid() -> bool:
    if not MANIFEST_PATH.exists():
        return False
    try:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception:
        return False
    if manifest.get("spec_fingerprint") != spec_fingerprint():
        return False
    expected = manifest.get("images", {})
    for source in SOURCES:
        for page in source["pages"]:
            rel = f"{source['id']}/{image_name(page)}"
            path = ASSET_ROOT / rel
            if not path.is_file() or rel not in expected:
                return False
            if sha256(path.read_bytes()) != expected[rel]:
                return False
    return True


def download_source(source: dict[str, Any]) -> bytes:
    errors: list[str] = []
    for url in source["urls"]:
        try:
            response = requests.get(
                url,
                timeout=(30, 240),
                headers={"User-Agent": "Volyn-Geohistorical-Atlas/1.0 (full-page source rendering)"},
                verify=source.get("verify_tls", True),
            )
            response.raise_for_status()
            data = response.content
            if not data.startswith(b"%PDF-"):
                raise RuntimeError(f"response is not a PDF (content-type={response.headers.get('Content-Type')})")
            actual = sha256(data)
            expected = source.get("sha256")
            if expected and actual.lower() != expected.lower():
                raise RuntimeError(f"SHA-256 mismatch: expected {expected}, got {actual}")
            expected_md5 = source.get("md5")
            if expected_md5:
                actual_md5 = hashlib.md5(data).hexdigest()
                if actual_md5.lower() != expected_md5.lower():
                    raise RuntimeError(f"MD5 mismatch: expected {expected_md5}, got {actual_md5}")
            doc = fitz.open(stream=data, filetype="pdf")
            count = len(doc)
            exact = source.get("page_count")
            minimum = source.get("page_count_min")
            if exact is not None and count != exact:
                raise RuntimeError(f"unexpected PDF page count: {count}, expected {exact}")
            if minimum is not None and count < minimum:
                raise RuntimeError(f"PDF has {count} pages, need at least {minimum}")
            for page_number, required_terms in source.get("required_page_text", {}).items():
                if int(page_number) < 1 or int(page_number) > count:
                    raise RuntimeError(f"required text check points to missing PDF page {page_number}")
                page_text = " ".join(doc.load_page(int(page_number) - 1).get_text("text").split())
                for term in required_terms:
                    if term not in page_text:
                        raise RuntimeError(f"PDF page {page_number} does not contain required verification text: {term}")
            doc.close()
            if not source.get("verify_tls", True):
                print(f"TLS NOTE {source['id']}: host certificate mismatch; download checked by page-count and required source-page text.")
            print(f"VERIFIED {source['id']}: {len(data):,} bytes, {count} pages, SHA-256={actual}")
            return data
        except Exception as exc:
            errors.append(f"{url}: {type(exc).__name__}: {exc}")
            print(f"SOURCE RETRY {source['id']}: {errors[-1]}")
    raise RuntimeError("No usable original PDF for " + source["id"] + "\n" + "\n".join(errors))


def render_source(source: dict[str, Any], data: bytes) -> dict[str, str]:
    doc = fitz.open(stream=data, filetype="pdf")
    out_dir = ASSET_ROOT / source["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for page_entry in source["pages"]:
        index = int(page_entry["pdf_page"]) - 1
        if index < 0 or index >= len(doc):
            raise RuntimeError(f"{source['id']}: PDF page {page_entry['pdf_page']} is out of range")
        page = doc.load_page(index)
        pix = page.get_pixmap(matrix=fitz.Matrix(RENDER_SCALE, RENDER_SCALE), alpha=False, annots=True)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        output = out_dir / image_name(page_entry)
        image.save(output, "WEBP", quality=WEBP_QUALITY, method=5)
        rel = output.relative_to(ASSET_ROOT).as_posix()
        hashes[rel] = sha256(output.read_bytes())
        print(
            f"RENDERED {source['id']} PDF p.{page_entry['pdf_page']} "
            f"/ print p.{page_entry.get('print_page')} -> {rel} "
            f"({image.width}x{image.height}, {output.stat().st_size:,} bytes)"
        )
    doc.close()
    return hashes


def prepare() -> None:
    ASSET_ROOT.mkdir(parents=True, exist_ok=True)
    if existing_assets_valid():
        print("Full-page source illustrations already exist and pass SHA-256 verification.")
        return

    all_hashes: dict[str, str] = {}
    sources_manifest: list[dict[str, Any]] = []
    for source in SOURCES:
        data = download_source(source)
        all_hashes.update(render_source(source, data))
        sources_manifest.append({
            "id": source["id"],
            "title": source["title"],
            "citation": source["citation"],
            "url": source["urls"][0],
            "sha256": sha256(data),
            "pdf_page_count": len(fitz.open(stream=data, filetype="pdf")),
            "pages": source["pages"],
        })

    manifest = {
        "build_spec_version": BUILD_SPEC_VERSION,
        "spec_fingerprint": spec_fingerprint(),
        "rendering": {
            "format": "WebP",
            "scale": RENDER_SCALE,
            "quality": WEBP_QUALITY,
            "page_handling": "complete PDF page; no crop, annotation, watermark, color or content editing",
            "technical_change": "PDF page rasterized to WebP solely for display in the browser",
        },
        "sources": sources_manifest,
        "images": all_hashes,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"MANIFEST: {len(all_hashes)} complete source pages stored under {ASSET_ROOT}")


if __name__ == "__main__":
    prepare()
