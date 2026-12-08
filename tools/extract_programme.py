# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf>=1.26,<3", "pillow>=11,<14"]
# ///
"""Extract the October 2026 UFOLEP programme: uv run tools/extract_programme.py PDF.

Page means physical PDF page (1-based), not the folio printed on the spread.
The level order and vault disciplines below were read from the *rendered*
headers: several headers are outlines and have no corresponding PDF text.
The crossed-out and coloured palier cells cannot be read from text alone.
Keep them as printed in the lossless crop; don't list every label as allowed.
"""

import argparse
import json
from itertools import groupby, pairwise
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from PIL import Image


DESTINATION = Path(__file__).resolve().parents[1] / "docs/assets/2026"
GAF = ("A1", "A2", "B1", "B2", "B3", "C1", "C2", "C3")
GAM = ("A1", "B1", "B2", "B3", "C2", "C3")
SPREADS = {
    26: ("asymetriques", "BARRES ASYMÉTRIQUES", "GAF"),
    27: ("poutre", "POUTRE", "GAF"),
    28: ("sol", "SOL", "GAF"),
    29: ("saut", "SAUT", "Mixte"),
    30: ("sol", "SOL", "GAM"),
    31: ("arcons", "ARÇONS", "GAM"),
    32: ("anneaux", "ANNEAUX", "GAM"),
    33: ("paralleles", "BARRES PARALLÈLES", "GAM"),
    34: ("fixe", "BARRE FIXE", "GAM"),
}


def text_spans(page):
    """Keep reading baselines and the exact positions of font/style changes."""
    spans = []
    for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
        for line in block["lines"]:
            # A superscript (e.g. 1er) belongs to its line, not the one above.
            y = round(max(s["origin"][1] for s in line["spans"]), 1)
            for s in line["spans"]:
                x0, _, x1, _ = s["bbox"]
                text = "•" if s["font"] == "Wingdings-Regular" else s["text"]
                spans.append((y, x0, x1, text))
    return sorted(spans)


def cell(spans, left, top, right, bottom):
    """Read one ruled cell, ignoring typographic line wraps."""
    inside = (s for s in spans if top < s[0] < bottom and left < (s[1] + s[2]) / 2 < right)
    lines = []
    for _, row in groupby(inside, key=lambda s: s[0]):
        pieces = []
        end = left
        for _, x0, x1, text in row:
            if x0 - end > 1:
                pieces.append(" ")
            pieces.append(text)
            end = x1
        lines.append("".join(pieces))
    return " ".join(" ".join(lines).split())


def section(spans, column, rules, low, high, heading, count):
    borders = sorted(r.y0 for r in rules if low < r.y0 < high and abs(r.x0 - column.x0) < 2)
    rows = [cell(spans, column.x0 - 1, top, column.x1 + 1, bottom) for top, bottom in pairwise(borders)]
    if len(rows) != count or rows[0] != heading:
        raise ValueError(f"Unexpected {heading} grid at {column}: {rows!r}")
    return [text for text in rows[1:] if text], borders[-1]


def vault_note(spans, strokes):
    """Both shared text columns, then the score table with its merged cells."""
    notes = []
    for bounds in [(20, 510, 610, 700), (20, 700, 610, 735), (620, 510, 1180, 660),
                   (620, 660, 1180, 680), (620, 680, 1180, 730)]:
        notes.append(cell(spans, *bounds).replace(" •", "\n•"))
    edges = sorted(r.x0 for r in strokes if r.width < 0.1 and 783 < r.y0 < 785 and r.y1 > 805)
    if len(edges) != 10:
        raise ValueError("Unexpected merged cells in Valeur des sauts")
    values = []
    for left, right in pairwise(edges[1:]):  # the first cell just says « Valeurs »
        labels = cell(spans, left, 765, right, 780)
        value = cell(spans, left, 785, right, 805)
        if not labels or not value.isdigit():
            raise ValueError(f"Missing vault score: {labels!r}, {value!r}")
        values.append(f"{labels.replace(' ', '/')} : {value}")
    notes.append(cell(spans, 620, 740, 1180, 760) + " — " + " ; ".join(values))
    return "\n".join(notes)


def extract_spread(page, number, staging):
    apparatus, title, group = SPREADS[number]
    vault = apparatus == "saut"
    levels = GAM if group == "GAM" else GAF
    spans = text_spans(page)
    if title not in cell(spans, 0, 0, 620, 60) or cell(spans, 1100, 0, 1190, 60) != "OCT 26":
        raise ValueError(f"Expected {title}, OCT 26 on physical page {number}")
    strokes = [d["rect"] for d in page.get_drawings() if d["type"] == "s"]
    rules = [r for r in strokes if r.height < 0.1 and 115 < r.width < 125]
    low, high = (319, 321) if vault else (190, 194)
    columns = sorted((r for r in rules if low < r.y0 < high), key=lambda r: r.x0)
    if len(columns) != len(levels):
        raise ValueError(f"Expected {len(levels)} level columns on physical page {number}")
    shared = vault_note(spans, strokes) if vault else ""
    records = []
    for level, col in zip(levels, columns, strict=True):
        discipline = "GAF" if vault and level in ("A2", "C1") else group
        header = cell(spans, col.x0 - 2, 70, col.x1 + 2, 175)
        printed_group = "GAF/GAM" if discipline == "Mixte" else discipline
        # Empty is expected only when the header is vector outlines.
        if header and header != f"Évolution {level}" + (f" {printed_group}" if vault else ""):
            raise ValueError(f"Unexpected header on {number}: {level} vs {header!r}")
        notes = []
        if vault:
            common = []
            bonuses, bottom = section(spans, col, rules, 319, 495, "Valorisations", 4)
            notes.append(shared)
            expected_bonuses = 2 if level in ("A1", "A2", "B1", "B2") else 3
        else:
            common, _ = section(spans, col, rules, 190, 354, "Tronc Commun", 6)
            expected_common = 4 if level in ("A1", "A2", "B1") else 5
            if len(common) != expected_common:
                raise ValueError(f"Unexpected tronc commun on {number}/{level}: {common!r}")
            beam = apparatus == "poutre"
            bonuses, bottom = section(spans, col, rules, 480, 800, "Valorisations", 8 if beam else 7)
            if beam:
                if bonuses[-2] != "POUTRE MOUSSE":
                    raise ValueError(f"Missing POUTRE MOUSSE on {number}/{level}")
                bonuses[-2:] = [f"{bonuses[-2]} : {bonuses[-1]}"]
            if apparatus == "fixe" and level == "A1":
                if bonuses[-1] != "Sangles obligatoires":
                    raise ValueError("Expected red strap instruction for barre fixe A1")
                notes.append(bonuses.pop())  # instruction, not a fifth bonus
            expected_bonuses = {"A": 4, "B": 5, "C": 6}[level[0]]
            if level[0] in ("B", "C"):
                left, right = (300, 740) if level.startswith("B") else (750, 1180)
                choose = cell(spans, left, 800, right, 817)
                if choose != f"CHOISIR 4 VALORISATIONS PARMI LES {expected_bonuses}":
                    raise ValueError(f"Unexpected shared note on {number}/{level}: {choose!r}")
                notes.append(choose)
            first_three = level in ("A1", "B1", "B2")
            if apparatus == "anneaux" and first_three:
                notes.append(cell(spans, 20, 800, 230, 825))
            if apparatus == "fixe":
                # The left-hand note is under A1–B2, the strap note under B3–C3.
                left, right = (20, 620) if first_three else (630, 1128)
                notes.append(cell(spans, left, 819, right, 831))
        if len(bonuses) != expected_bonuses or any(not note for note in notes):
            raise ValueError(f"Unexpected bonuses/notes on {number}/{level}: {bonuses!r}, {notes!r}")
        path = f"niveaux/{apparatus}-{discipline.lower()}-{level.lower()}.webp"
        # Stop at the bottom rule. Shared text below it runs across multiple
        # columns and belongs in note, not in truncated fragments in the crop.
        clip = pymupdf.Rect(col.x0 - 4, 66, col.x1 + 4, bottom + 0.4)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(4, 4), clip=clip, alpha=False)
        with Image.frombytes("RGB", (pix.width, pix.height), pix.samples) as sheet:
            sheet.save(staging / path, lossless=True, method=4)
        records.append(dict(apparatus=apparatus, discipline=discipline, page=number, level=level,
                            image=path, common=common, bonuses=bonuses, note="\n".join(notes)))
    return records


def extract(pdf, destination):
    destination.mkdir(parents=True, exist_ok=True)
    # Don't publish half a programme if the PDF does not match this edition.
    with TemporaryDirectory(dir=destination) as tmp, pymupdf.open(pdf) as document:
        staging = Path(tmp)
        (staging / "niveaux").mkdir()
        records = [r for n in SPREADS for r in extract_spread(document[n - 1], n, staging)]
        index = staging / "programme.json"
        index.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (destination / "niveaux").mkdir(exist_ok=True)
        for row in records:
            (staging / row["image"]).replace(destination / row["image"])
        index.replace(destination / index.name)
    return len(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, default=DESTINATION)
    args = parser.parse_args()
    print(f"{extract(args.pdf, args.output)} sheets in {args.output}")
