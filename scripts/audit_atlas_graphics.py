#!/usr/bin/env python3
"""Inventory local graphic assets referenced by archaeological object cards.

This script creates a technical source-to-card inventory. It does not infer
copyright or reuse permissions from a public PDF URL.
"""
from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CARDS = ROOT / "projects/volyn-history/objects"
ASSETS = ROOT / "projects/volyn-history/assets/cartography"
OUT_CSV = ROOT / "research/atlas-graphics-inventory-2027-01-01.csv"
OUT_MD = ROOT / "research/atlas-graphics-inventory-2027-01-01.md"

MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\((?:<([^>]+)>|([^)]+))\)")
HTML_IMAGE_RE = re.compile(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"'][^>]*>", re.I)
URL_RE = re.compile(r"https?://[^\s<>\])\"']+", re.I)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_target(raw: str) -> str:
    parts = urlsplit(raw.strip())
    if parts.scheme or parts.netloc:
        return raw.strip()
    return unquote(parts.path)


def extract_refs(card: Path):
    text = card.read_text(encoding="utf-8")
    refs = []
    for match in MD_IMAGE_RE.finditer(text):
        alt = match.group(1).strip()
        raw = match.group(2) or match.group(3) or ""
        target = clean_target(raw)
        if target:
            line = text.count("\n", 0, match.start()) + 1
            refs.append((alt, raw, target, line, text[max(0, match.start()-500):match.end()+500]))
    for match in HTML_IMAGE_RE.finditer(text):
        raw = match.group(1).strip()
        target = clean_target(raw)
        line = text.count("\n", 0, match.start()) + 1
        refs.append(("", raw, target, line, text[max(0, match.start()-500):match.end()+500]))
    return text, refs


def image_info(path: Path):
    if path.name == "volyn-map-sheet-xxviii-20-1915.jpg" and not path.exists():
        return "JPEG (reassembled from 13 Base64 parts at site build)", 11024, 9772
    if path.suffix.lower() == ".svg":
        return "SVG", None, None
    try:
        with Image.open(path) as image:
            return image.format or path.suffix.lstrip(".").upper(), image.width, image.height
    except Exception as exc:
        return f"UNREADABLE: {type(exc).__name__}", None, None


def main() -> None:
    card_files = sorted(CARDS.glob("*.md"))
    asset_files = sorted(p for p in ASSETS.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
    # This historical map is reconstructed by the site builder from 13
    # checked-in Base64 chunks and exists in the Pages asset tree, not as a
    # standalone binary in the source asset directory.
    chunks = sorted((ASSETS / "chunks").glob("1627c4db4da0419c7830.jpg.part*.b64"))
    reconstructed_map = ASSETS / "volyn-map-sheet-xxviii-20-1915.jpg"
    if len(chunks) == 13 and not reconstructed_map.exists():
        asset_files.append(reconstructed_map)
    assets_by_abs = {p.resolve(): p for p in asset_files}
    records: dict[Path, dict] = {}
    missing = []
    cards_with_images = set()
    total_refs = 0

    for card in card_files:
        text, refs = extract_refs(card)
        if refs:
            cards_with_images.add(card.name)
        source_urls = sorted(set(URL_RE.findall(text)))
        candidate_urls = {
            u.rstrip(".,;")
            for u in source_urls
            if re.search(r"\.(?:pdf|jpe?g|png|webp)(?:[?#]|$)", u, re.I)
        }
        for alt, raw, target, line, context in refs:
            total_refs += 1
            if target.startswith(("http://", "https://", "data:")):
                continue
            resolved = (card.parent / target).resolve()
            if not resolved.exists():
                if resolved == reconstructed_map and len(chunks) == 13:
                    item = records.setdefault(resolved, {
                        "cards": set(), "refs": 0, "alts": set(), "source_urls": set(),
                        "contexts": set(), "card_lines": set()
                    })
                    item["cards"].add(card.stem)
                    item["refs"] += 1
                    item["card_lines"].add(f"{card.stem}:{line}")
                    if alt:
                        item["alts"].add(alt)
                    item["source_urls"].update(candidate_urls)
                    snippet = " ".join(context.split())
                    if snippet:
                        item["contexts"].add(snippet[:380])
                    continue
                missing.append((card.name, line, raw))
                continue
            if resolved not in assets_by_abs:
                continue
            item = records.setdefault(resolved, {
                "cards": set(), "refs": 0, "alts": set(), "source_urls": set(),
                "contexts": set(), "card_lines": set()
            })
            item["cards"].add(card.stem)
            item["refs"] += 1
            item["card_lines"].add(f"{card.stem}:{line}")
            if alt:
                item["alts"].add(alt)
            item["source_urls"].update(candidate_urls)
            snippet = " ".join(context.split())
            if snippet:
                item["contexts"].add(snippet[:380])

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        fields = [
            "asset_path", "format", "width", "height", "bytes", "sha256",
            "referenced_by_cards", "reference_count", "card_lines",
            "alt_texts", "candidate_source_urls", "context_excerpts",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for asset in asset_files:
            item = records.get(asset.resolve(), {
                "cards": set(), "refs": 0, "alts": set(), "source_urls": set(),
                "contexts": set(), "card_lines": set()
            })
            fmt, width, height = image_info(asset)
            writer.writerow({
                "asset_path": asset.relative_to(ROOT).as_posix(),
                "format": fmt,
                "width": width or "",
                "height": height or "",
                "bytes": asset.stat().st_size if asset.exists() else 18979214,
                "sha256": digest(asset) if asset.exists() else "reassembled-at-site-build-from-13-checked-in-parts",
                "referenced_by_cards": "; ".join(sorted(item["cards"])),
                "reference_count": item["refs"],
                "card_lines": "; ".join(sorted(item["card_lines"])),
                "alt_texts": " | ".join(sorted(item["alts"])),
                "candidate_source_urls": " | ".join(sorted(item["source_urls"])),
                "context_excerpts": " || ".join(sorted(item["contexts"])),
            })

    used = sum(1 for p in asset_files if p.resolve() in records)
    orphaned = [p for p in asset_files if p.resolve() not in records]
    OUT_MD.write_text(
        "# Автоматический реестр локальных картографических изображений\n\n"
        "Дата генерации: 01.01.2027. Охват: Markdown-карточки археологических и исторических объектов "
        "и каталог projects/volyn-history/assets/cartography.\n\n"
        "## Итог\n\n"
        f"- Карточек объектов в исходном корпусе: {len(card_files)}.\n"
        f"- Карточек с локальными изображениями из assets/cartography: {len(cards_with_images)}.\n"
        f"- Файлов изображений в каталоге: {len(asset_files)}; используются в карточках: {used}; "
        f"без обнаруженных ссылок из карточек: {len(orphaned)}.\n"
        f"- Вставок изображений в карточках: {total_refs}; отсутствующих локальных файлов "
        f"по обнаруженным относительным ссылкам: {len(missing)}.\n\n"
        "## Файлы без обнаруженных карточных ссылок\n\n"
        + ("".join(f"- {p.relative_to(ROOT).as_posix()}\n" for p in orphaned) if orphaned else "- Нет.\n")
        + "\n## Неразрешённые локальные ссылки\n\n"
        + ("".join(f"- {card}:{line} → {target}\n" for card, line, target in missing) if missing else "- Нет.\n")
        + "\n## Полная таблица соответствий\n\n"
        "CSV содержит для каждого файла список карточек, альтернативные подписи, строки Markdown, "
        "кандидатные URL источников, контекстные фрагменты, размер, разрешение и SHA-256.\n\n"
        "Полный машиночитаемый реестр: atlas-graphics-inventory-2027-01-01.csv.\n\n"
        "## Ограничение\n\n"
        "Автоматический реестр фиксирует техническую привязку файлов к карточкам. Он не определяет "
        "правовой статус изображения. Для каждого источника отдельно проверяются применимость лицензии "
        "к конкретному выпуску/статье, условия NC/ND/SA, сторонние материалы и допустимость технической "
        "растеризации или обрезки.\n",
        encoding="utf-8",
    )

    print(f"CARDS={len(card_files)}")
    print(f"CARDS_WITH_CARTOGRAPHY={len(cards_with_images)}")
    print(f"ASSETS={len(asset_files)} USED={used} ORPHANED={len(orphaned)}")
    print(f"IMAGE_REFERENCES={total_refs} MISSING_LOCAL={len(missing)}")
    print(f"CSV={OUT_CSV.relative_to(ROOT)}")
    print(f"REPORT={OUT_MD.relative_to(ROOT)}")
    for p in orphaned:
        print(f"ORPHAN_CANDIDATE={p.relative_to(ROOT).as_posix()}")
    for card, line, target in missing:
        print(f"MISSING_LOCAL={card}:{line}:{target}")


if __name__ == "__main__":
    main()
