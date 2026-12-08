"""Verify local links, deep links, page references and extracts with no web server."""
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


DOCS = Path(__file__).resolve().parents[1] / "docs"
ASSETS = DOCS / "assets" / "2026"
# The only external address allowed: the full brochure, published by UFOLEP.
ONLINE_PDF = "https://ufolep-my.sharepoint.com/:b:/g/personal/sdesmots_ufolep_org/IQCJt9fNubIQTpoIMNuzoiEZASDlKdJS0Y5hR3i1GEiSrpM?e=Hu3lDu"


class Document(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.ids = set()
        self.urls = []
        self.drawings = {}
        self.current_drawing = None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "element-link" in attributes.get("class", "").split():
            anchor = attributes["id"]
            if tag == "a":
                self.current_drawing = anchor
                self.drawings[anchor] = [attributes["href"]]
            else:
                self.drawings[anchor] = []
        if tag == "img" and self.current_drawing is not None:
            self.drawings[self.current_drawing].append(attributes["src"])
        if "id" in attributes:
            anchor = attributes["id"]
            if anchor in self.ids:
                raise ValueError(f"{self.path.name}: duplicate id {anchor}")
            self.ids.add(anchor)
        for key in ["href", "src", "data-source"]:
            if key in attributes:
                self.urls.append(attributes[key])

    def handle_endtag(self, tag):
        if tag == "a":
            self.current_drawing = None


def check():
    pages = [DOCS / "index.html", *sorted((DOCS / "agres").glob("*.html"))]
    if len(pages) != 9:
        raise ValueError("Expected the home page and eight apparatus pages")
    documents = {p: Document(p) for p in pages}
    for path, doc in documents.items():
        for url in doc.urls:
            base, _, fragment = url.partition("#")
            if base == ONLINE_PDF:
                if fragment:
                    key, page = fragment.split("=")
                    if key != "page" or not 1 <= int(page) <= 75:
                        raise ValueError(f"{path.name}: bad source page: {url}")
            else:
                link = urlsplit(url)
                if link.netloc or link.scheme or link.path.startswith("/"):
                    raise ValueError(f"{path.name}: not portable: {url}")
                if link.path.endswith(".pdf"):
                    raise ValueError(f"{path.name}: local PDF link, use the online brochure: {url}")
                target = (path.parent / unquote(link.path)).resolve() if link.path else path
                if not target.is_file() or not target.is_relative_to(DOCS):
                    raise ValueError(f"{path.name}: broken link: {url}")
                if link.fragment and link.fragment not in documents[target].ids:
                    raise ValueError(f"{path.name}: missing anchor: {url}")

    boards = json.loads((ASSETS / "arches.json").read_text())
    levels = json.loads((ASSETS / "programme.json").read_text())
    drawings = json.loads((ASSETS / "elements.json").read_text())
    for board in boards:
        document = documents[DOCS / "agres" / f'{board["apparatus"]}.html']
        for i, el in enumerate(board["elements"], 1):
            anchor = f'el-{board["page"]}-{i}'
            image = drawings[anchor]
            if image is not None and not (image.startswith("elements/") and image.endswith(".webp")):
                raise ValueError(f"{anchor}: not an individual illustration: {image}")
            expected_urls = [] if image is None else ["../assets/2026/" + image] * 2
            if document.drawings[anchor] != expected_urls:
                raise ValueError(f"{anchor}: thumbnail or drawing link does not match the catalogue")
            left, top, right, bottom = el["box"]
            if not el["name"].strip() or not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
                raise ValueError(f"Bad element on page {board['page']}: {el}")
    expected = {(26, "asymetriques"), (27, "poutre"), (28, "sol"), (29, "saut"), (30, "sol"),
                (31, "arcons"), (32, "anneaux"), (33, "paralleles"), (34, "fixe")}
    if {(sheet["page"], sheet["apparatus"]) for sheet in levels} != expected:
        raise ValueError("The nine apparatus tables do not match the source")
    print(f"{len(documents)} HTML pages, {sum(len(d.urls) for d in documents.values())} local links, "
          f"{len(boards)} boards, {sum(len(b['elements']) for b in boards)} indexed entries, "
          f"{len(levels)} level sheets checked.")


if __name__ == "__main__":
    check()
