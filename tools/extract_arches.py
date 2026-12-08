# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf==2.2", "pillow==13.0.0"]
# ///
"""Extract the 2026 UFOLEP arche plates. Run with:

uv run tools/extract_arches.py "/path/to/Programme Technique UFOLEP.pdf"
uv run tools/extract_arches.py "/path/to/Programme Technique UFOLEP.pdf" --check

The page field is one-based PDF order, not the printed folio. The complete
reference before the dash is kept verbatim (including "new", "bis", "26" and
"+"). These references are not difficulty levels or globally unique IDs.
"""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf as pdf
from PIL import Image, ImageChops
from plate_tiers import PlateKey


PAGES = range(35, 76)
ASSETS = Path(__file__).resolve().parents[1] / "docs/assets/2026"
SCALE = 4  # 288 dpi. Normal 5 pt captions render at 20 pixels.
CAPTION_FONTS = {"SyntaxLTStd-Roman", "HelveticaNeue"}
APPARATUS = {
    "SAUTS": "saut",
    "BARRES ASYMÉTRIQUES": "asymetriques",
    "POUTRE": "poutre",
    "SOL": "sol",
    "ARÇONS": "arcons",
    "ANNEAUX": "anneaux",
    "BARRES PARALLÈLES": "paralleles",
    "BARRE FIXE": "fixe",
}
REFERENCE = re.compile(r"^(\d+(?:/\d+)?\+?(?:\s*(?:bis|new|26))*)\s*[-–]\s*(.+)$")
# All other text without a reference was inspected. The vault prerequisite
# and the three foam-beam connections each occupy a distinct labelled slot.
# PR4, printed below the vault caption, is a palier, not an element number.
UNNUMBERED = {
    (35, "Rondade arrivée debout sur tapis de 80cm"),
    (46, "LA avec 1 élément avec envol"),
    (46, "LA avec 2 éléments avec envol"),
    (46, "LA avec 3 éléments avec envol"),
}
# The following notes are beside/above, rather than directly below, their
# captions. The text is still extracted from the page; these are associations.
OFFSET_NOTES = {
    (35, "les 2 demi-tours doivent être dans le même sens"): {"37 26", "39 26"},
    (44, "à la station debout"): {"214 26", "214 bis 26"},
    (50, "(à l’avantage du gym, l’élément pourra être considéré "
         "comme un «avant» ou un «arrière»)"): {"70"},
}


def clean(text):
    return " ".join(text.split())


def text_of(line):
    pieces = []
    for span in line["spans"]:
        text = span["text"]
        pieces.append(text)
        # A superscript ending an ordinal sometimes touches the next word.
        if span["font"] in CAPTION_FONTS and span["size"] < 3 and text.strip() in {"e", "er"}:
            pieces.append(" ")
    return clean("".join(pieces))


@dataclass
class CaptionLine:
    text: str
    bounds: pdf.Rect
    origin: pdf.Point
    direction: pdf.Point
    width: float
    size: float

    @classmethod
    def from_pdf(cls, line):
        main = max(line["spans"], key=lambda s: s["size"])
        quad = pdf.recover_line_quad(line)
        return cls(text_of(line), pdf.Rect(line["bbox"]), pdf.Point(main["origin"]),
                   pdf.Point(line["dir"]), abs(quad.ur - quad.ul), main["size"])

    def follows(self, above):
        # Compare baseline spacing and horizontal overlap in the *rotated*
        # text frame. Nearby labels can share the same horizontal PDF block.
        dx, dy = above.direction
        ox, oy = self.origin - above.origin
        along = ox * dx + oy * dy
        down = -ox * dy + oy * dx
        overlap = min(above.width, along + self.width) - max(0, along)
        return (
            abs(self.direction - above.direction) < 0.008
            and abs(self.size - above.size) < 0.1
            and 0.7 * self.size < down < 1.65 * self.size
            and overlap > 0.3 * min(self.width, above.width)
        )


def read_lines(page):
    flags = pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES
    return [line for block in page.get_text("dict", flags=flags)["blocks"]
            for line in block["lines"]]


def header(lines):
    [folio] = [text_of(line) for line in lines if any(
        s["font"] == "Phenomena-Regular" for s in line["spans"])]
    [title] = [text_of(line) for line in lines if any(
        s["font"] == "Phenomena-ExtraBold" and abs(s["size"] - 30) < 0.1
        for s in line["spans"])]
    printed, apparatus = folio.split(" I ")
    main, separator, subtitle = title.partition(" I ")
    main = re.sub(r"\batr\b", "ATR", main.capitalize(), flags=re.IGNORECASE)
    return int(printed), APPARATUS[apparatus], main + (" — " + subtitle if separator else "")


def caption_lines(lines):
    # Exclude diagram counters, arrows, angles, date, title, and page key.
    # The first vault page also has one clearly worded FreeText caption.
    return [CaptionLine.from_pdf(line) for line in lines if (
        any(s["font"] in CAPTION_FONTS and s["size"] >= 3.1 for s in line["spans"])
        or any(s["font"] == "Arial" and abs(s["size"] - 10) < 0.1 for s in line["spans"])
    )]


def grouped(lines):
    # Follow the physical baseline even if a PDF block was split. A printed
    # reference always starts a new group. Never split on a digit alone.
    parents = {}
    for i, line in enumerate(lines):
        if not REFERENCE.match(line.text):
            candidates = [j for j, above in enumerate(lines) if line.follows(above)]
            if len(candidates) > 1:
                raise ValueError(f"Ambiguous caption: {line.text!r}")
            if candidates:
                parents[i] = candidates[0]
    children = {}
    for child, parent in parents.items():
        if parent in children:
            raise ValueError(f"Ambiguous continuation for {lines[parent].text!r}")
        children[parent] = child
    groups = []
    for i, line in enumerate(lines):
        if i not in parents:
            group = [line]
            while i in children:
                i = children[i]
                group.append(lines[i])
            groups.append(group)
    if sum(map(len, groups)) != len(lines):
        raise ValueError("Cycle in caption baselines")
    return groups


def bounds(group):
    rect = pdf.Rect(group[0].bounds)
    for line in group[1:]:
        rect |= line.bounds
    return rect


def caption_text(group):
    # Undo discretionary hyphenation at a line break, but not a spaced dash.
    words = "\n".join(line.text for line in group)
    return re.sub(r"(?<=[^\W\d_])-\n(?=[^\W\d_])", "", words).replace("\n", " ")


def reviewed_groups(groups, page):
    keep = []
    notes = []
    for group in groups:
        key = (page, caption_text(group))
        if REFERENCE.match(key[1]) or key in UNNUMBERED:
            keep.append(group)
        elif key in OFFSET_NOTES:
            notes.append((group, OFFSET_NOTES[key]))
        # General scoring notes and the glossary on pp. 61–62 are not entries.
    for note, references in notes:
        center = (bounds(note).tl + bounds(note).br) / 2
        distances = []
        for i, group in enumerate(keep):
            match = REFERENCE.match(group[0].text)
            if match and match[1] in references:
                box = bounds(group)
                distances.append((abs((box.tl + box.br) / 2 - center), i))
        distance, owner = min(distances)
        if distance > 55:
            raise ValueError(f"No adjacent caption for note on page {page}: {caption_text(note)}")
        keep[owner].extend(note)
    return keep


def element(group, page_rect, key):
    words = caption_text(group)
    match = REFERENCE.match(words)
    number, name = match.groups() if match else ("", words)
    rect = bounds(group)
    if rect.is_empty or not page_rect.contains(rect):
        raise ValueError(f"Caption outside the page: {name}")
    # Use the first caption line, not a trailing note that may be offset.
    center = (group[0].bounds.tl + group[0].bounds.br) / 2
    return {"name": name, "number": number, "palier": key.classify(center.x, center.y), "box": [
        round(v / scale, 6) for v, scale in zip(rect, [page_rect.width, page_rect.height] * 2)
    ]}


def extract(page):
    lines = read_lines(page)
    printed, apparatus, title = header(lines)
    groups = reviewed_groups(grouped(caption_lines(lines)), page.number + 1)
    key = PlateKey.read(page)
    return {"page": page.number + 1, "printed": printed, "apparatus": apparatus,
            "title": title, "elements": [element(g, page.rect, key) for g in groups]}


def plate_image(page):
    # Include the PDF's visible annotations (in particular the added vault
    # prerequisite), and keep the original page coordinate frame and margins.
    return page.get_pixmap(matrix=pdf.Matrix(SCALE, SCALE), colorspace=pdf.csRGB,
                           alpha=False, annots=True).pil_image()


def check_references(page, record):
    """Cross-check IDs and boxes against PDF paint commands, not extracted blocks."""
    entries = record["elements"]
    located = set()
    for run in page.get_texttrace():
        if run["font"] in CAPTION_FONTS:
            text = clean("".join(chr(c[0]) for c in run["chars"]))
            match = REFERENCE.match(text)
            # A separate drawing run on p. 60 reads "1-2, 2-4, 4-5". It is
            # part of a transport example, not the label of a new element.
            if match and not re.fullmatch(r"[\d, -]+", text):
                x, y = run["chars"][0][2]
                x, y = x / page.rect.width, y / page.rect.height
                hits = []
                for i, entry in enumerate(entries):
                    left, top, right, bottom = entry["box"]
                    if entry["number"] == match[1] and (
                        left - 0.000001 <= x <= right + 0.000001
                        and top - 0.000001 <= y <= bottom + 0.000001
                    ):
                        hits.append(i)
                if len(hits) != 1 or hits[0] in located:
                    raise ValueError(f"Unmatched or duplicate PDF label on p. {record['page']}: {text}")
                located.add(hits[0])
    if located != {i for i, entry in enumerate(entries) if entry["number"]}:
        raise ValueError(f"Indexed entry has no source label on p. {record['page']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--check", action="store_true", help="compare all captions and decoded pixels")
    args = parser.parse_args()
    plates = ASSETS / "planches"
    catalog = ASSETS / "arches.json"
    with pdf.open(args.pdf) as document:
        pages = [extract(document[i - 1]) for i in PAGES]
        content = json.dumps(pages, indent=2, ensure_ascii=False) + "\n"
        if args.check:
            if content != catalog.read_text(encoding="utf-8"):
                raise ValueError(f"{catalog} does not match the source PDF")
            if sorted(p["printed"] for p in pages) != list(range(50, 91)):
                raise ValueError("Expected printed folios 50–90, once each")
            unnumbered = [(p["page"], e["name"]) for p in pages
                          for e in p["elements"] if not e["number"]]
            if sorted(unnumbered) != sorted(UNNUMBERED):
                raise ValueError("Unexpected set of unnumbered captions")
            for record in pages:
                check_references(document[record["page"] - 1], record)
        else:
            plates.mkdir(parents=True, exist_ok=True)
        for i in PAGES:
            path = plates / f"{i}.webp"
            with plate_image(document[i - 1]) as image:
                if args.check:
                    with Image.open(path) as saved:
                        if (saved.format != "WEBP" or saved.size != image.size
                                or ImageChops.difference(image, saved.convert("RGB")).getbbox()):
                            raise ValueError(f"{path} does not match the rendered PDF")
                else:
                    image.save(path, format="WEBP", lossless=True, method=2)
        if not args.check:
            catalog.write_text(content, encoding="utf-8")
    print(f"{len(pages)} plates, {sum(len(p['elements']) for p in pages)} captions.")


if __name__ == "__main__":
    main()
