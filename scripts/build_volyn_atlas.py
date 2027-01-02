#!/usr/bin/env python3
"""Generate one standalone HTML page per archaeological/history Markdown card."""
from __future__ import annotations
import base64
import binascii
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit
import markdown

# Editorial metadata used to manage the research project is kept in source
# Markdown but omitted from public HTML cards.
TECHNICAL_LABELS = (
    r"рабочий код(?: проекта| проєкту)?",
    r"робочий код(?: проєкту)?",
    r"внутренний код(?: проекта)?",
    r"внутрішній код(?: проєкту)?",
    r"код карточки",
    r"код картки",
    r"тип карточки",
    r"тип картки",
    r"уровень карточки",
    r"рівень картки",
    r"в рамках проекта",
    r"у рамках проєкту",
    r"основной хронологический статус проекта",
    r"основний хронологічний статус проєкту",
    r"датировка в рамках проекта",
    r"датування в межах проєкту",
    r"основная датировка проекта",
    r"основна датировка проєкту",
    r"хронологический статус проекта",
    r"хронологічний статус проєкту",
    r"проектный период",
    r"період у межах проєкту",
)
TECHNICAL_LABEL_PATTERN = "|".join(f"(?:{label})" for label in TECHNICAL_LABELS)
TECHNICAL_FIELD_RE = re.compile(
    r"<strong>\s*(?P<label>" + TECHNICAL_LABEL_PATTERN +
    r")\s*:?\s*</strong>.*?(?:<br\s*/?>|(?=<strong\b|</p>))",
    re.I | re.S,
)
TECHNICAL_SECTION_RE = re.compile(
    r"<h2\b[^>]*>\s*(?:\d+(?:\.\d+)*[.)]?\s*)?(?:Хронологическое решение|"
    r"Источниковые ограничения(?:\s+и\s+исследовательские задачи)?|"
    r"Исследовательские задачи|Хронологический статус в проекте|"
    r"Хронологічний статус у проєкті|Внутренние технические заметки|"
    r"Внутрішні технічні нотатки|Редакторские заметки|Редакторські нотатки)"
    r"\s*</h2>.*?(?=<h2\b|$)",
    re.I | re.S,
)

# Research TODO lists are retained in Markdown but omitted from reader-facing HTML.
# If an unresolved-questions section ends with a concise card-status paragraph,
# preserve that factual qualification while removing only the internal task list.
EDITORIAL_STATUS_SECTION_RE = re.compile(
    r"<h2\b[^>]*>\s*(?:\d+(?:\.\d+)*[.)]?\s*)?(?:"
    r"Нерешённые вопросы(?:\s+и\s+дальнейшая проверка)?|"
    r"Статус и дальнейшие источниковые задачи)\s*</h2>.*?(?=<h2\b|$)",
    re.I | re.S,
)
EDITORIAL_STATUS_PARAGRAPH_RE = re.compile(
    r"<p>\s*<strong>\s*Статус(?: карточки)?\s*:?\s*</strong>.*?</p>",
    re.I | re.S,
)
EDITORIAL_SECTION_RE = re.compile(
    r"<h2\b[^>]*>\s*(?:\d+(?:\.\d+)*[.)]?\s*)?(?:"
    r"Следующие исследовательские действия|Следующие проверки|"
    r"Нерешённые вопросы(?:\s+и\s+дальнейшая проверка)?|"
    r"Статус и дальнейшие источниковые задачи|"
    r"Архивные шифры для дальнейшей проверки|Исследовательская рукопись)"
    r"\s*</h2>.*?(?=<h2\b|$)",
    re.I | re.S,
)
EDITORIAL_SUBSECTION_RE = re.compile(
    r"<h3\b[^>]*>\s*(?:\d+(?:\.\d+)*[.)]?\s*)?(?:"
    r"Следующий этап|Следующие проверки|Решение для атласа|"
    r"Что проверить в первую очередь)"
    r"\s*</h3>.*?(?=<h3\b|<h2\b|$)",
    re.I | re.S,
)
EDITORIAL_DECISION_PARAGRAPH_RE = re.compile(
    r"<p>\s*<strong>\s*Решение для атласа\s*: ?\s*</strong>.*?</p>",
    re.I | re.S,
)



# Public HTML cards omit editorial sections listing unresolved questions and
# limitations. The source Markdown is preserved verbatim in the repository.
PUBLIC_QUESTION_SECTION_TITLES = (
    r"Нереш[её]нные\s+вопросы(?:\s+и\s+ограничения)?",
    r"Открытые\s+вопросы(?:\s+и\s+ограничения)?",
    r"Невирішені\s+питання(?:\s+та\s+обмеження)?",
    r"Відкриті\s+питання(?:\s+та\s+обмеження)?",
    r"Unresolved\s+questions(?:\s+and\s+limitations)?",
    r"Open\s+questions(?:\s+and\s+limitations)?",
)
PUBLIC_QUESTION_SECTION_TITLE_RE = "|".join(
    f"(?:{title})" for title in PUBLIC_QUESTION_SECTION_TITLES
)

# Chytvo/Shron-hosted PDF endpoints are unreliable for the public site.
# Keep source citations and readable link labels, but remove all links/embeds
# to those hosts from every generated HTML card. Source Markdown is untouched.
UNAVAILABLE_SOURCE_HOST_RE = re.compile(
    r"(?:chytvo\.(?:com|net)|shron\.org)",
    re.I,
)
UNAVAILABLE_SOURCE_BRAND_RE = re.compile(r"(?:Chytvo|Shron)", re.I)


def strip_unavailable_source_hosts(body: str) -> tuple[str, int]:
    """Remove unavailable Chytvo/Shron references and viewers from public HTML."""
    removed = 0

    # These notes only explain the now-removed external PDF viewer.
    body, count = re.subn(
        r'<p\b(?=[^>]*class=["\'][^"\']*source-pdf-note[^"\']*["\'])[^>]*>.*?</p>',
        "",
        body,
        flags=re.I | re.S,
    )
    removed += count

    # Remove list entries that are only calls to open the full external PDF.
    body, count = re.subn(
        r'<li\b[^>]*>\s*(?:<a\b[^>]*>)?\s*Открыть\s+полный\s+оригинальный\s+PDF.*?</li>',
        "",
        body,
        flags=re.I | re.S,
    )
    removed += count

    def strip_anchor(match: re.Match[str]) -> str:
        nonlocal removed
        if UNAVAILABLE_SOURCE_HOST_RE.search(match.group(0)):
            removed += 1
            return match.group("label")
        return match.group(0)

    body = re.sub(
        r'<a\b(?P<attrs>[^>]*)>(?P<label>.*?)</a>',
        strip_anchor,
        body,
        flags=re.I | re.S,
    )

    def strip_embedded(match: re.Match[str]) -> str:
        nonlocal removed
        if UNAVAILABLE_SOURCE_HOST_RE.search(match.group(0)):
            removed += 1
            return ""
        return match.group(0)

    body = re.sub(
        r'<(?P<tag>iframe|embed|object|source)\b[^>]*?(?:>.*?</(?P=tag)\s*>|/?>)',
        strip_embedded,
        body,
        flags=re.I | re.S,
    )
    # Remove the now-empty viewer container and its immediately preceding
    # heading when that heading explicitly described the external PDF viewer.
    body, count = re.subn(
        r'<h[23]\b[^>]*>[^<]*(?:просмотр|viewer)[^<]*(?:PDF|планов|фотографий)[^<]*</h[23]>\s*'
        r'<div\b[^>]*class=["\'][^"\']*source-pdf-viewer[^"\']*["\'][^>]*>.*?</div>',
        "",
        body,
        flags=re.I | re.S,
    )
    removed += count
    # Remove bare URLs and any remaining provider-name mentions in text.
    body, bare = re.subn(
        r"https?://[^\s<>\"']*(?:chytvo\.(?:com|net)|shron\.org)[^\s<>\"']*",
        "",
        body,
        flags=re.I,
    )
    removed += bare
    body, brand = UNAVAILABLE_SOURCE_BRAND_RE.subn("внешнем архиве", body)
    removed += brand
    body = re.sub(r"<p>\s*</p>", "", body, flags=re.I)
    return body, removed


def strip_public_question_sections(body: str) -> tuple[str, int]:
    """Remove unresolved-question/limitations sections from generated HTML only."""
    removed = 0
    for level in ("h2", "h3"):
        next_heading = r"(?=<h2\b|$)" if level == "h2" else r"(?=<h[23]\b|$)"
        pattern = re.compile(
            rf"<{level}\b[^>]*>\s*(?:<a[^>]*>)?\s*"
            rf"(?:\d+(?:\.\d+)*[.)]?\s*)?"
            rf"(?:{PUBLIC_QUESTION_SECTION_TITLE_RE})\s*"
            rf"(?:</a>)?\s*</{level}>.*?{next_heading}",
            re.I | re.S,
        )
        body, count = pattern.subn("", body)
        removed += count
    body = re.sub(r"<p>\s*(?:(?:<br\s*/?>)\s*)*</p>", "", body, flags=re.I)
    return body, removed


# Reader-facing Berestiane cards omit internal audit appendices and duplicated
# figure indexes. The complete research record remains in source Markdown.
BERESTIANE_HIDDEN_H2 = {
    "berestiane-archaeological-complex.md": [
        "Исторический контекст",
        "Отдельные карточки каталожных записей",
        "Сопоставление графики и проверка дублирования",
        "Графический указатель курганных групп",
        "Итоги полной проверки монографии Гупало (2006)",
    ],
    "berestiane-cat-04-kurgan-maidan.md": [
        "Графический указатель планов, профилей и фотографий",
        "Итоги постраничной проверки монографии Гупало (2006)",
    ],
    "berestiane-cat-08-kurgan-sermen.md": [
        "Графический указатель планов и фотографий",
        "Итоги постраничной проверки первичной публикации (1995)",
        "Итоги постраничной проверки монографии (2006)",
    ],
    "berestiane-cat-10-kurgan-holovy.md": [
        "Графический указатель планов и фотографий",
        "Итоги постраничной проверки первичной публикации (1999)",
    ],
}

def strip_reader_redundancy(body: str, filename: str) -> tuple[str, list[str]]:
    """Hide editorial audit material from public HTML, preserving source Markdown."""
    removed: list[str] = []
    for heading in BERESTIANE_HIDDEN_H2.get(filename, []):
        pattern = re.compile(
            r"<h2\b[^>]*>\s*(?:<a[^>]*>)?\s*(?:\d+(?:\.\d+)*[.)]?\s*)?"
            + re.escape(heading)
            + r"\s*(?:</a>)?\s*</h2>.*?(?=<h2\b|$)",
            re.I | re.S,
        )
        body, count = pattern.subn("", body)
        if count:
            removed.extend([heading] * count)

    # Replace the full-page external PDF iframe with concise source citations.
    pdf_subsection = re.compile(
        r"<h3\b[^>]*>\s*(?:<a[^>]*>)?\s*(?:\d+(?:\.\d+)*[.)]?\s*)?"
        r"Авторский PDF: просмотр полных страниц публикации\s*(?:</a>)?\s*</h3>"
        r".*?(?=<h3\b|<h2\b|$)",
        re.I | re.S,
    )
    body, count = pdf_subsection.subn("", body)
    if count:
        removed.extend(["Авторский PDF: просмотр полных страниц публикации"] * count)
    body = re.sub(r"<p>\s*(?:(?:<br\s*/?>)\s*)*</p>", "", body, flags=re.I)
    return body, removed


def strip_technical_metadata(body: str) -> tuple[str, list[str]]:
    """Remove project-management metadata from public HTML, not from sources."""
    removed: list[str] = []

    def remove_field(match: re.Match[str]) -> str:
        removed.append(match.group("label"))
        return ""

    body = TECHNICAL_FIELD_RE.sub(remove_field, body)
    body = TECHNICAL_SECTION_RE.sub("", body)
    def keep_card_status(match: re.Match[str]) -> str:
        status = EDITORIAL_STATUS_PARAGRAPH_RE.search(match.group(0))
        return status.group(0) if status else ""

    body, kept_status_sections = EDITORIAL_STATUS_SECTION_RE.subn(keep_card_status, body)
    if kept_status_sections:
        removed.extend(["нерешённые вопросы / дальнейшие задачи"] * kept_status_sections)
    body, removed_sections = EDITORIAL_SECTION_RE.subn("", body)
    if removed_sections:
        removed.extend(["редакторский раздел"] * removed_sections)
    body, removed_subsections = EDITORIAL_SUBSECTION_RE.subn("", body)
    if removed_subsections:
        removed.extend(["редакторский подраздел"] * removed_subsections)
    body, removed_decisions = EDITORIAL_DECISION_PARAGRAPH_RE.subn("", body)
    if removed_decisions:
        removed.extend(["редакторское решение для атласа"] * removed_decisions)
    # Clean empty paragraphs and line breaks left where a metadata field lived.
    body = re.sub(r"<p>\s*(?:(?:<br\s*/?>)\s*)*</p>", "", body, flags=re.I)
    body = re.sub(r"(<p>)\s*(?:<br\s*/?>\s*)+", r"\1", body, flags=re.I)
    body = re.sub(r"(?:<br\s*/?>\s*)+</p>", "</p>", body, flags=re.I)
    return body, removed


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "projects/volyn-history/objects"
SITE = ROOT / "docs/atlas"
CARDS = SITE / "cards"
ASSETS_SOURCE = ROOT / "projects/volyn-history/assets"
ASSETS_DEST = SITE / "assets"

PAIR_RE = re.compile(
    r"(?<![\d.])(?P<lat>49\.\d{4,}|5[0-2]\.\d{4,})"
    r"\s*[,;]\s*(?P<lon>2[3-7]\.\d{4,})(?!\d|\.\d)"
)
LABEL_RE = re.compile(
    r"(?:координат|gps|wgs[\\s-]?84|широт|долгот|latitude|longitude|\\blat\\b|\\blon\\b|\\blng\\b|точк)",
    re.I,
)
APPROX_TERMS = (
    "ориентировочн",
    "приблизительн",
    "примерно",
    "только как ориентир",
    "координата населённого пункта",
    "координата населенного пункта",
    "координаты населённого пункта",
    "координаты населенного пункта",
    "точка села",
    "точная сверка паспорта и координат не проведена",
)

def is_approximate_context(text: str) -> bool:
    normalized = " ".join(text.casefold().split())
    return any(term in normalized for term in APPROX_TERMS)


APPROXIMATE_MAP_CARD = "dykiv-hlynyshche-settlement-1.md"


def coordinate_audit(source: str, allow_approximate_display: bool = False) -> list[dict[str, str | bool]]:
    # Keep every occurrence of a coordinate pair. The first occurrence may
    # use a word such as "point", while a later source citation explicitly
    # calls it a coordinate; both may support the same source marker.
    grouped: dict[tuple[str, str], list[re.Match[str]]] = {}
    for match in PAIR_RE.finditer(source):
        pair = (match.group("lat"), match.group("lon"))
        grouped.setdefault(pair, []).append(match)

    audit: list[dict[str, str | bool]] = []
    for (lat, lon), mentions in grouped.items():
        contexts: list[str] = []
        has_label = False
        for match in mentions:
            before = source[max(0, match.start() - 260):match.start()]
            after = source[match.end():match.end() + 700]
            contexts.append(before + " " + after)
            if LABEL_RE.search(before):
                has_label = True

        # A normal full stop after the longitude is sentence punctuation,
        # not evidence that the numeric pair continues.
        context = " ".join(contexts)
        if not has_label:
            reason = "no-coordinate-label"
        elif is_approximate_context(context) and not allow_approximate_display:
            reason = "explicitly-approximate-or-unresolved"
        elif is_approximate_context(context):
            reason = "accepted-approximate-display-only"
        elif not (49.0 <= float(lat) <= 52.5 and 23.0 <= float(lon) <= 27.5):
            reason = "outside-project-coordinate-range"
        else:
            reason = "accepted-source-point"

        audit.append({
            "lat": lat,
            "lon": lon,
            "accepted": reason in ("accepted-source-point", "accepted-approximate-display-only"),
            "reason": reason,
        })
    return audit


def coordinates(source: str, allow_approximate_display: bool = False) -> list[tuple[str, str]]:
    return [
        (str(item["lat"]), str(item["lon"]))
        for item in coordinate_audit(source, allow_approximate_display=allow_approximate_display)
        if item["accepted"]
    ]

def map_html(lat: str, lon: str, number: int, approximate: bool = False) -> str:
    q = quote(f"{lat},{lon}", safe=",")
    open_url = f"https://www.google.com/maps/search/?api=1&query={q}"
    map_id = f"atlas-map-{number}"
    suffix = f" · {number}" if number > 1 else ""
    return f"""
<section class="map-panel">
  <div class="section-label">КАРТА РАСПОЛОЖЕНИЯ</div>
  <h2>Местоположение{suffix}</h2>
  <p class="map-coords"><code>{html.escape(lat)}, {html.escape(lon)}</code><span>{("Ориентировочная точка по Атласу памяток Украины" if approximate else "Координатная точка по Атласу памяток Украины")}</span></p>
  <div class="map-frame" id="{map_id}" role="region" aria-label="Интерактивная спутниковая карта точки {html.escape(lat)}, {html.escape(lon)}">
    <div class="map-fallback" id="{map_id}-fallback">Спутниковую подложку загрузить не удалось. Координатная точка сохранена; откройте карту по внешней ссылке ниже.</div>
  </div>
  <p class="map-footnote">{("Внимание: точка ориентировочная. Точная полевая локализация поселения не установлена; маркер показывает только цифровую привязку из вторичного источника. Спутниковый снимок не подтверждает положение археологического объекта и не определяет его границы." if approximate else "Маркер передаёт точку из вторичного цифрового источника. Спутниковый снимок не уточняет координатную точность, границы или площадь памятника.")}</p>
  <p class="map-source">Подложка Esri World Imagery. Источники изображений: Esri, Vantor, Earthstar Geographics и GIS User Community. <a href="https://www.esri.com/en-us/legal/terms/web-site-service" target="_blank" rel="noopener">Условия использования</a>.</p>
  <a class="map-open" href="{open_url}" target="_blank" rel="noopener">Открыть координату в Google Maps ↗</a>
</section>"""


def map_script(source: str, allow_approximate_display: bool = False) -> str:
    points = [
        {"id": f"atlas-map-{i}", "lat": float(lat), "lon": float(lon)}
        for i, (lat, lon) in enumerate(coordinates(source, allow_approximate_display=allow_approximate_display), start=1)
    ]
    if not points:
        return ""

    payload = json.dumps(points, ensure_ascii=False)
    template = """<script>
(function () {
  "use strict";
  const points = __POINTS__;
  const imageryUrl = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
  const attribution = 'Imagery © <a href="https://www.esri.com/" target="_blank" rel="noopener">Esri</a> — Sources: Esri, Vantor, Earthstar Geographics, and the GIS User Community';

  function showFallback(id) {
    const container = document.getElementById(id);
    if (container) container.classList.add("unavailable");
    const node = document.getElementById(id + "-fallback");
    if (node) node.classList.add("visible");
  }

  function initMaps() {
    points.forEach(function (point) {
      const container = document.getElementById(point.id);
      if (!container) return;

      if (!window.L || !window.L.map || !window.L.tileLayer) {
        showFallback(point.id);
        return;
      }

      try {
        const map = L.map(container, {
          scrollWheelZoom: false,
          zoomControl: true,
          attributionControl: true
        }).setView([point.lat, point.lon], 15);

        const imagery = L.tileLayer(imageryUrl, {
          minZoom: 4,
          maxZoom: 20,
          maxNativeZoom: 19,
          attribution: attribution,
          crossOrigin: true
        }).addTo(map);

        let tileErrors = 0;
        imagery.on("tileerror", function () {
          tileErrors += 1;
          if (tileErrors >= 4) showFallback(point.id);
        });

        L.marker([point.lat, point.lon])
          .addTo(map)
          .bindPopup("Координатная точка по Атласу памяток Украины. Вторичный цифровой источник; не геодезическая привязка памятника.");

        window.setTimeout(function () { map.invalidateSize(); }, 150);
      } catch (error) {
        showFallback(point.id);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initMaps, { once: true });
  } else {
    initMaps();
  }
})();
</script>"""
    return template.replace("__POINTS__", payload)

def rewrite_local_markdown_links(body: str, source_path: Path) -> tuple[str, list[tuple[str, str]], list[str]]:
    """Rewrite source-relative Markdown links for the published HTML site.

    Links to another object card become sibling .html pages. Links to other
    Markdown files in the repository (notes, research notes, etc.) point to
    their GitHub source so the deployed site does not resolve them under
    /atlas/cards/ as nonexistent public pages.
    """
    href_re = re.compile(r"""(?P<prefix>\bhref=["'])(?P<url>[^"']+)(?P<suffix>["'])""")
    rewrites: list[tuple[str, str]] = []
    broken: list[str] = []

    def replace_href(match: re.Match[str]) -> str:
        original = html.unescape(match.group("url"))
        parts = urlsplit(original)
        if parts.scheme or parts.netloc or not parts.path.lower().endswith(".md"):
            return match.group(0)

        target = (source_path.parent / unquote(parts.path)).resolve()
        if not target.is_file() or target.suffix.lower() != ".md":
            broken.append(original)
            return match.group(0)

        try:
            object_relative = target.relative_to(SOURCE.resolve())
        except ValueError:
            object_relative = None

        if object_relative is not None and target.parent == SOURCE.resolve():
            published_path = target.stem + ".html"
        else:
            try:
                repo_relative = target.relative_to(ROOT.resolve()).as_posix()
            except ValueError:
                broken.append(original)
                return match.group(0)
            published_path = (
                "https://github.com/prikhoddmitry/volyn-history-atlas/blob/main/"
                + quote(repo_relative, safe="/")
            )

        rewritten = urlunsplit(("", "", published_path, parts.query, parts.fragment))
        rewrites.append((original, rewritten))
        safe_url = html.escape(rewritten, quote=True)
        return match.group("prefix") + safe_url + match.group("suffix")

    return href_re.sub(replace_href, body), rewrites, broken


def page(source_path: Path, source: str, body: str) -> str:
    match = re.search(r"(?m)^#\s+(.+?)\s*$", source)
    title = html.escape(match.group(1).strip() if match else source_path.stem.replace("-", " ").title())
    allow_approximate_display = source_path.name == APPROXIMATE_MAP_CARD
    coords = coordinates(source, allow_approximate_display=allow_approximate_display)
    maps = "".join(map_html(lat, lon, i + 1, approximate=allow_approximate_display) for i, (lat, lon) in enumerate(coords))
    leaflet_assets = (
        '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">'
        if coords else ""
    )
    script = map_script(source, allow_approximate_display=allow_approximate_display)
    # Place a location map after the card title, not before it. This gives
    # readers the object identity before showing its secondary-source point.
    title_match = re.search(r"<h1\b[^>]*>.*?</h1>", body, re.I | re.S)
    if maps and title_match:
        card_body = (
            f'<div class="card-content">{body[:title_match.end()]}</div>'
            f'{maps}'
            f'<div class="card-content">{body[title_match.end():]}</div>'
        )
    else:
        card_body = f'{maps}<div class="card-content">{body}</div>'
    return f"""<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="{title} — карточка Геоисторического атласа Волыни.">
<title>{title} · Волынский геоисторический атлас</title>
{leaflet_assets}
<style>
:root{{--ink:#20302e;--muted:#6d7974;--paper:#f2f0e8;--panel:#fffefa;--line:#dedbcf;--green:#244f49;--gold:#bd8050}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.68 system-ui,-apple-system,"Segoe UI",sans-serif}}
a{{color:#245b55;text-underline-offset:3px}}
.site-head{{background:#1d3938;color:#f6f3eb;padding:19px max(18px,calc((100vw - 1180px)/2));border-bottom:4px solid var(--gold)}}
.site-head a{{color:#e4eee7;text-decoration:none;font-size:13px}}.site-head a:hover{{text-decoration:underline}}
.site-name{{margin-top:7px;color:#b9cec4;font-size:10px;letter-spacing:.15em;text-transform:uppercase}}
.wrap{{max-width:1120px;margin:26px auto 60px;padding:0 18px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:clamp(20px,4vw,48px);box-shadow:0 10px 28px rgba(34,48,42,.055)}}
.card-content{{overflow-wrap:anywhere}}.card-content h1{{font:500 clamp(28px,4vw,42px)/1.16 Georgia,serif;letter-spacing:-.02em;margin:0 0 25px;color:#213b37}}
.card-content h2{{font:500 25px/1.2 Georgia,serif;color:#315b51;margin:36px 0 12px;padding-bottom:7px;border-bottom:1px solid #e8e5dc}}
.card-content h3{{font:600 19px/1.3 Georgia,serif;margin:27px 0 9px;color:#35534b}}.card-content h4{{font-size:16px;margin:22px 0 8px}}
.card-content p{{margin:10px 0}}.card-content ul,.card-content ol{{padding-left:25px}}.card-content li{{margin:4px 0}}
.card-content blockquote{{margin:18px 0;padding:10px 18px;border-left:3px solid var(--gold);background:#f8f2e9;color:#625744}}
.card-content table{{border-collapse:collapse;width:100%;display:block;overflow-x:auto;margin:18px 0;font-size:14px}}
.card-content th,.card-content td{{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}}.card-content th{{background:#edf1eb}}
.card-content img{{max-width:100%;height:auto;display:block;margin:16px auto;border:1px solid var(--line);border-radius:5px}}
.card-content figure{{margin:18px 0}}.card-content figcaption{{font-size:13px;color:var(--muted);text-align:center}}
.card-content .source-pdf-viewer{{margin:18px 0 10px;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:#fff}}
.card-content .source-pdf-viewer iframe{{display:block;width:100%;height:min(82vh,900px);min-height:540px;border:0;background:#fff}}
.card-content .source-pdf-nav{{display:flex;flex-wrap:wrap;gap:8px 18px;margin:10px 0 6px}}
.card-content .source-pdf-nav a{{font-size:13px}}
.card-content .source-pdf-note{{font-size:12px;color:var(--muted);margin:6px 0 18px}}
@media(max-width:650px){{.card-content .source-pdf-viewer iframe{{height:72vh;min-height:460px}}}}
.card-content code{{background:#f0f1ec;padding:2px 5px;border-radius:4px;font-size:.9em}}
.card-content pre{{overflow:auto;background:#202d2c;color:#f3f5ef;padding:14px;border-radius:8px}}.card-content hr{{border:0;border-top:1px solid var(--line);margin:28px 0}}
.map-panel{{margin:28px 0 34px;padding:18px;background:#f8faf6;border:1px solid #dfe7df;border-radius:11px}}
.section-label{{font-size:10px;letter-spacing:.14em;font-weight:800;color:#75877d}}
.map-panel h2{{font:500 22px Georgia,serif;margin:5px 0 4px;color:#315b51}}
.map-coords{{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:0 0 12px!important;font-size:12px;color:var(--muted)}}
.map-coords code{{background:#e8efea;padding:3px 7px;border-radius:4px}}
.map-frame{{position:relative;width:100%;height:430px;border-radius:8px;overflow:hidden;background:#e5e8e1}}
.map-frame.leaflet-container{{font:12px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}}
.map-frame.unavailable{{height:118px;background:#f1f3ed;border:1px dashed #cbd4cc}}
.map-fallback{{display:none;position:absolute;z-index:1000;inset:0;padding:14px;place-items:center;text-align:center;background:rgba(245,246,240,.96);color:#42534d;font-size:13px;line-height:1.45}}
.map-fallback.visible{{display:grid}}
.map-footnote,.map-open,.map-source{{font-size:12px}}.map-footnote{{color:var(--muted);margin:9px 0 5px!important}}.map-source{{color:var(--muted);margin:4px 0 8px!important}}.map-open{{font-weight:650}}
@media(max-width:650px){{.wrap{{margin:13px auto 35px;padding:0 9px}}.card{{padding:17px 15px}}.map-frame{{height:340px}}.card-content h1{{font-size:29px}}}}
@media print{{body{{background:white}}.site-head{{background:white;color:#111;padding:8px 0;border-bottom:1px solid #777}}.site-head a,.site-name{{color:#333}}.wrap{{margin:0 auto;padding:0}}.card{{border:0;box-shadow:none;padding:0}}.map-frame{{height:330px}}.map-panel{{break-inside:avoid}}}}
</style></head>
<body>
<header class="site-head"><a href="../index.html">← К каталогу атласа</a><div class="site-name">Волынский геоисторический атлас</div></header>
<main class="wrap"><article class="card">{card_body}</article></main>
{('<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>' + script) if coords else ''}
</body></html>"""

def restore_chunked_cartography() -> None:
    """Reassemble the original JPEG stored as ordered Base64 parts in the source assets."""
    chunks_dir = ASSETS_SOURCE / "cartography" / "chunks"
    if not chunks_dir.exists():
        return

    pattern = re.compile(r"^1627c4db4da0419c7830\.jpg\.part(?P<part>\d+)\.b64$")
    parts: dict[int, Path] = {}
    for path in chunks_dir.glob("1627c4db4da0419c7830.jpg.part*.b64"):
        match = pattern.match(path.name)
        if match:
            part_number = int(match.group("part"))
            if part_number in parts:
                raise SystemExit(f"Duplicate cartographic JPEG part: {part_number}")
            parts[part_number] = path

    expected = list(range(1, 14))
    if sorted(parts) != expected:
        raise SystemExit(
            "Incomplete chunked cartographic JPEG: expected parts 1–13, "
            f"found {sorted(parts)}."
        )

    encoded = "".join(
        "".join(parts[number].read_text(encoding="ascii").split())
        for number in expected
    )
    try:
        image_bytes = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise SystemExit(f"Could not decode chunked cartographic JPEG: {exc}") from exc

    if not image_bytes.startswith(b"\xff\xd8\xff"):
        raise SystemExit("Reassembled cartographic asset does not have a JPEG signature.")

    target = ASSETS_DEST / "cartography" / "volyn-map-sheet-xxviii-20-1915.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(image_bytes)
    print(
        "Restored chunked cartographic JPEG "
        f"from {len(expected)} Base64 parts ({len(image_bytes):,} bytes)."
    )


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"Markdown source directory not found: {SOURCE}")
    files = sorted(SOURCE.glob("*.md"))
    if not files:
        raise SystemExit("No Markdown object cards found.")
    if CARDS.exists():
        shutil.rmtree(CARDS)
    CARDS.mkdir(parents=True)
    if ASSETS_DEST.exists():
        shutil.rmtree(ASSETS_DEST)
    if ASSETS_SOURCE.exists():
        # Chunk archives are build inputs, not public assets. Reassemble the
        # original JPEG into the published asset directory after copying.
        shutil.copytree(ASSETS_SOURCE, ASSETS_DEST, ignore=shutil.ignore_patterns("chunks"))
        restore_chunked_cartography()
    renderer = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc", "attr_list"], output_format="html5")
    mapped_cards = []
    audit_cards = []
    rewritten_links = []
    broken_local_links = []
    removed_technical_fields = []
    for source_path in files:
        source = source_path.read_text(encoding="utf-8")
        renderer.reset()
        body = renderer.convert(source)

        def add_lazy_image_attributes(match: re.Match[str]) -> str:
            tag = match.group(0)
            additions = []
            if not re.search(r"\bloading\s*=", tag, re.I):
                additions.append('loading="lazy"')
            if not re.search(r"\bdecoding\s*=", tag, re.I):
                additions.append('decoding="async"')
            ending = "/>" if tag.rstrip().endswith("/>") else ">"
            base = tag[:-len(ending)].rstrip()
            if additions:
                base += " " + " ".join(additions)
            return base + ending

        body = re.sub(r"<img\b[^>]*>", add_lazy_image_attributes, body, flags=re.I)
        body, rewrites, broken = rewrite_local_markdown_links(body, source_path)
        body, removed = strip_technical_metadata(body)
        body, removed_question_sections = strip_public_question_sections(body)
        if removed_question_sections:
            removed.extend(["unresolved questions / limitations"] * removed_question_sections)
        body, hidden_reader_sections = strip_reader_redundancy(body, source_path.name)
        removed.extend(hidden_reader_sections)
        body, removed_unavailable_sources = strip_unavailable_source_hosts(body)
        if removed_unavailable_sources:
            removed.extend(["unavailable Chytvo/Shron PDF link or embed"] * removed_unavailable_sources)
        if UNAVAILABLE_SOURCE_HOST_RE.search(body) or UNAVAILABLE_SOURCE_BRAND_RE.search(body):
            raise SystemExit(f"Unavailable Chytvo/Shron reference remains in generated HTML: {source_path.name}")
        removed_technical_fields.extend((source_path.name, label) for label in removed)
        rewritten_links.extend((source_path.name, old, new) for old, new in rewrites)
        broken_local_links.extend((source_path.name, link) for link in broken)
        (CARDS / f"{source_path.stem}.html").write_text(page(source_path, source, body), encoding="utf-8")
        audit = coordinate_audit(source, allow_approximate_display=(source_path.name == APPROXIMATE_MAP_CARD))
        audit_cards.append((source_path.name, audit))
        coords = [(str(item["lat"]), str(item["lon"])) for item in audit if item["accepted"]]
        if coords:
            mapped_cards.append((source_path.name, coords))
    print(f"Built {len(files)} standalone HTML card pages; {len(mapped_cards)} card(s) have explicit decimal coordinates.")
    for filename, coords in mapped_cards:
        print(f"MAP: {filename}: " + "; ".join(f"{lat}, {lon}" for lat, lon in coords))
    print(f"Removed {len(removed_technical_fields)} project-management metadata field(s) and editorial task block(s) from public HTML cards.")
    for filename, label in removed_technical_fields:
        print(f"HTML_METADATA_REMOVED: {filename}: {label}")
    print(f"Rewrote {len(rewritten_links)} local Markdown link(s) for the published HTML site.")
    for filename, old, new in rewritten_links:
        print(f"LINK_REWRITE: {filename}: {old} -> {new}")
    for filename, link in broken_local_links:
        print(f"BROKEN_LOCAL_MD_LINK: {filename}: {link}")
    for filename, audit in audit_cards:
        for item in audit:
            status = "MAP" if item["accepted"] else "SKIP"
            print(f"COORD_AUDIT: {filename}: {item['lat']}, {item['lon']}: {status} ({item['reason']})")

if __name__ == "__main__":
    main()
