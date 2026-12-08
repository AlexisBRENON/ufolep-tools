# /// script
# requires-python = ">=3.11"
# dependencies = ["pymupdf==2.2", "pikepdf==10.18.4", "pillow==13.0.0"]
# ///
"""Extract upright diagrams from the 2026 UFOLEP PDF, not from screenshots.

uv run tools/extract_elements.py "/path/to/Programme Technique UFOLEP.pdf"
Add --check to compare every output pixel. Add --review-dir /tmp/ufolep-review
to write contact sheets and a log of original artboard titles and geometry.
"""

import argparse
import json
import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import pikepdf
import pymupdf as pdf
from PIL import Image, ImageChops, ImageDraw, ImageOps


ASSETS = Path(__file__).resolve().parents[1] / "docs/assets/2026"
SCALE = 8  # Render source vectors at 576 dpi, then trim white margins.
NO_DRAWING = {
    (35, "Rondade arrivée debout sur tapis de 80cm"),
    (46, "LA avec 1 élément avec envol"),
    (46, "LA avec 2 éléments avec envol"),
    (46, "LA avec 3 éléments avec envol"),
}


@dataclass
class Figure:
    start: int
    end: int
    title: str


@dataclass
class Caption:
    direction: pdf.Point
    center: pdf.Point


@dataclass
class Artwork:
    title: str
    display: pdf.DisplayList
    box: pdf.Rect

    @property
    def center(self):
        return (self.box.tl + self.box.br) / 2


def artboard_title(properties):
    root = ET.fromstring(properties.Metadata.read_bytes())
    node = root.find(".//{*}title/{*}Alt/{*}li")
    return node.text if node is not None and node.text else ""


def figure_programs(source):
    """Split at semantic Figure boundaries with a real PDF operator parser."""
    instructions = pikepdf.parse_content_stream(source)
    segments, figures, marks = [], [], []
    start = end = 0
    title = ""
    for i, instruction in enumerate(instructions):
        op = str(instruction.operator)
        if op in {"BDC", "BMC"}:
            tag = str(instruction.operands[0])
            if tag == "/Figure":
                if marks:
                    raise ValueError("Nested Figure: this plate needs review")
                start = i
                title = ""
            elif tag == "/PlacedPDF" and "/Figure" in marks:
                title = artboard_title(source.Resources.Properties[instruction.operands[1]])
            marks.append(tag)
        elif op == "EMC" and marks.pop() == "/Figure":
            prefix = pikepdf.unparse_content_stream(instructions[end:start]) + b"\n"
            body = pikepdf.unparse_content_stream(instructions[start:i + 1]) + b"\n"
            segments.extend([prefix, body])
            left = figures[-1].end if figures else 0
            figures.append(Figure(left + len(prefix), left + len(prefix) + len(body), title))
            end = i + 1
    if marks:
        raise ValueError("Unclosed source marked content")
    # Some sheets tag the colored arch template itself as a Figure. Its
    # Illustrator XMP title identifies it; it does not belong to a gymnast.
    return b"".join(segments), [f for f in figures if not f.title.casefold().startswith("base arche")]


def find_captions(page, record):
    lines = [line for block in page.get_text("dict", flags=pdf.TEXTFLAGS_DICT &
             ~pdf.TEXT_PRESERVE_IMAGES)["blocks"] for line in block["lines"]]
    matches = []
    for entry in record["elements"]:
        if (record["page"], entry["name"]) in NO_DRAWING:
            if entry["number"]:
                raise ValueError("Unexpected numbered text-only caption")
            matches.append(None)
        else:
            rect = pdf.Rect([v * length for v, length in zip(
                entry["box"], [page.rect.width, page.rect.height] * 2)])
            rect += (-0.002, -0.002, 0.002, 0.002)
            candidates = []
            for line in lines:
                text = " ".join("".join(s["text"] for s in line["spans"]).split())
                reference, dash, _ = text.partition("-")
                if dash and reference.strip() == entry["number"] and rect.contains(
                    pdf.Point(line["spans"][0]["origin"])
                ):
                    box = pdf.Rect(line["bbox"])
                    candidates.append(Caption(pdf.Point(line["dir"]), (box.tl + box.br) / 2))
            if len(candidates) != 1:
                raise ValueError(f"Cannot locate reference {entry['number']} on p. {record['page']}")
            matches.extend(candidates)
    return matches


def bounds(image):
    box = ImageChops.invert(image).getbbox()
    if box is None:
        raise ValueError("Figure has no visible ink")
    return box


def isolate(drawing, stream_xref, program, figure, source_preview):
    # Replay the original graphics program up to the Figure. Wrapping the
    # prefix in an invisible optional-content group suppresses its ink but
    # preserves transformations, clipping and graphics state inherited here.
    # The visible component includes nested Forms, alternative sequences,
    # and marks such as angles. The separate PDF caption is not rendered.
    content = (b"/OC /SkipPrevious BDC\n" + program[:figure.start] + b"EMC\n"
               + program[figure.start:figure.end])
    drawing.parent.update_stream(stream_xref, content, compress=False)
    display = drawing.get_displaylist(annots=False)
    # Determine the extent from this figure alone, never from nearby labels.
    overview = display.get_pixmap(colorspace=pdf.csRGB, alpha=False).pil_image()
    box = pdf.Rect(bounds(overview))
    if source_preview is not None:
        # Check that the isolated linework is actually present at these same
        # coordinates on the original plate (including inherited transforms).
        pixels = tuple(map(int, box))
        ink = overview.crop(pixels).convert("L").point(lambda v: 255 if v < 90 else 0)
        original = source_preview.crop(pixels).point(lambda v: 255 if v < 160 else 0)
        total = ink.histogram()[255]
        overlap = ImageChops.multiply(ink, original).histogram()[255]
        if total == 0 or overlap < 0.97 * total:
            raise ValueError(f"Isolated ink does not match the plate: {figure.title}")
        if any(run["font"] in {"SyntaxLTStd-Roman", "HelveticaNeue"} and run["size"] >= 4.8
               for run in drawing.get_texttrace()):
            raise ValueError(f"Figure contains an element caption: {figure.title}")
    return Artwork(figure.title, display, box)


def match_artwork(captions, artwork, physical):
    """Assign the whole source Figure, then independently check the PDF order."""
    assigned = []
    for caption in captions:
        if caption is None:
            assigned.append(None)
        else:
            # The caption baseline is rotated with its own illustrated card.
            # Twenty points above it is the median ink center on these sheets.
            dx, dy = caption.direction
            point = caption.center + pdf.Point(dy, -dx) * 20
            distances = sorted((abs(point - art.center), j) for j, art in enumerate(artwork))
            if len(distances) > 1 and distances[1][0] - distances[0][0] < 6:
                raise ValueError(f"Ambiguous figure at {caption.center} on p. {physical}")
            assigned.append(distances[0][1])
    # All source figures must be used exactly once. The publisher's tagged
    # order agrees, even when the Illustrator filename uses an older number.
    if [j for j in assigned if j is not None] != list(range(len(artwork))):
        raise ValueError(f"Figure order and spatial associations disagree on p. {physical}")
    return assigned


def render(artwork, caption):
    dx, dy = caption.direction
    angle = math.degrees(math.atan2(dy, dx))
    # PDF display coordinates have y increasing downward; remove that angle
    # with a negative rotation before rasterization (not after).
    matrix = pdf.Matrix(SCALE, SCALE).prerotate(-angle)
    clip = artwork.box + (-3, -3, 3, 3)
    pix = artwork.display.get_pixmap(matrix=matrix, clip=clip, colorspace=pdf.csRGB, alpha=False)
    ink = pix.pil_image()
    image = ImageOps.expand(ink.crop(bounds(ink)), border=8, fill="white")
    ox, oy = caption.center - artwork.center
    return image, (round(ox * dx + oy * dy, 1), round(-ox * dy + oy * dx, 1), round(angle, 2))


def contact_sheet(directory, record, thumbnails):
    columns, width, height = 4, 225, 125
    sheet = Image.new("RGB", (columns * width, math.ceil(len(thumbnails) / columns) * height), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (image, name) in enumerate(thumbnails):
        x, y = i % columns * width, i // columns * height
        draw.rectangle((x, y, x + width - 1, y + height - 1), outline="#cccccc")
        draw.text((x + 4, y + 3), name, fill="black")
        if image is not None:
            sheet.paste(image, (x + (width - image.width) // 2, y + 20 + (100 - image.height) // 2))
    sheet.save(directory / f"{record['page']}.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--review-dir", type=Path)
    args = parser.parse_args()
    catalog = json.loads((ASSETS / "arches.json").read_text())
    manifest_path = ASSETS / "elements.json"
    manifest, audit = {}, []
    if args.review_dir:
        args.review_dir.mkdir(parents=True, exist_ok=True)
    if not args.check:
        (ASSETS / "elements").mkdir(parents=True, exist_ok=True)
    with pdf.open(args.pdf) as original, pikepdf.open(args.pdf) as parsed:
        for record in catalog:
            physical = record["page"]
            n = physical - 1
            captions = find_captions(original[n], record)
            program, figures = figure_programs(parsed.pages[n])
            if sum(c is not None for c in captions) != len(figures):
                raise ValueError(f"Figure/element count mismatch on p. {physical}")
            thumbnails = []
            # Use page-local copies of forms, fonts and other resources.
            with pdf.open() as isolated:
                isolated.insert_pdf(original, from_page=n, to_page=n, annots=False, links=False)
                page = isolated[0]
                ocg = isolated.add_ocg("Discard preceding paint", on=0)
                isolated.xref_set_key(page.xref, "Resources/Properties/SkipPrevious", f"{ocg} 0 R")
                stream = page.get_contents()[0]
                # The parsed program already contains *all* original streams.
                # Do not let an extra stream repaint the background or captions.
                page.set_contents(stream)
                source_view = original[n].get_pixmap(annots=False).pil_image().convert("L") if args.check else None
                artwork = [isolate(page, stream, program, figure, source_view) for figure in figures]
                assigned = match_artwork(captions, artwork, physical)
                for i, (entry, caption, index) in enumerate(zip(record["elements"], captions, assigned), 1):
                    key = f"el-{physical}-{i}"
                    if index is None:
                        manifest[key] = None
                        thumbnails.append((None, f"{key} (no drawing)"))
                    else:
                        figure = artwork[index]
                        image, geometry = render(figure, caption)
                        path = f"elements/{key}.webp"
                        manifest[key] = path
                        if args.check:
                            with Image.open(ASSETS / path) as saved:
                                if (saved.format != "WEBP" or saved.size != image.size or
                                        ImageChops.difference(image, saved.convert("RGB")).getbbox()):
                                    raise ValueError(f"Unexpected image: {path}")
                        else:
                            image.save(ASSETS / path, format="WEBP", lossless=True, method=3)
                        audit.append((key, entry["number"], figure.title, *geometry, *image.size))
                        if args.review_dir:
                            image.thumbnail((212, 100), Image.Resampling.LANCZOS)
                            thumbnails.append((image, f"{key}   #{entry['number']}"))
            if args.review_dir:
                contact_sheet(args.review_dir, record, thumbnails)
    if args.review_dir:
        (args.review_dir / "geometry.json").write_text(json.dumps(audit, ensure_ascii=False))
    if args.check:
        if json.loads(manifest_path.read_text()) != manifest:
            raise ValueError("Manifest does not match the catalog")
    else:
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(audit)} illustrated entries; {len(manifest) - len(audit)} without a drawing.")


if __name__ == "__main__":
    main()
