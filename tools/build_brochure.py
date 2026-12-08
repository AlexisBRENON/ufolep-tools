"""Build the 2026 HTML pages from the two extracted catalogues (standard library)."""
import json
from collections import defaultdict
from html import escape
from pathlib import Path


DOCS = Path(__file__).resolve().parents[1] / "docs"
ASSETS = DOCS / "assets" / "2026"
# Full brochure published by UFOLEP. It is not copied into this repository.
PDF = "https://ufolep-my.sharepoint.com/:b:/g/personal/sdesmots_ufolep_org/IQCJt9fNubIQTpoIMNuzoiEZASDlKdJS0Y5hR3i1GEiSrpM?e=Hu3lDu"
# Each icon depicts the apparatus, not an element or a scoring symbol.
APPARATUS = {
    "sol": ("Sol", "Mixte", "M3 22 17 10l20 7-14 12z M8 21l10-8 14 5-10 8z"),
    "saut": ("Saut", "Mixte", "M6 17c0-7 13-9 24-7l4 4c-9 0-19 1-28 3z M19 16l-3 10m8-11-3 11m-9 1h14"),
    "asymetriques": ("Barres asymétriques", "GAF", "M4 13h16M18 6h17M7 13v13m10-13v13m4-20v17M32 6v17M3 27h18m5-3h10"),
    "poutre": ("Poutre", "GAF", "M3 13l31-5 3 3-32 6z M10 17l-3 9m5-10 3 9m14-12-2 9m4-10 3 9"),
    "arcons": ("Cheval d’arçons", "GAM", "M4 15q0-3 4-3h24q4 0 4 3v3H4z M12 12V8h4v4m7 0V8h4v4M10 19l-3 8m21-8 3 8"),
    "anneaux": ("Anneaux", "GAM", "M12 3v12m16-12v12 M12 15a5 6 0 1 1-.1 0m16 0a5 6 0 1 1-.1 0"),
    "paralleles": ("Barres parallèles", "GAM", "M3 13l23-7m-13 13 23-7M7 12v13m15-18v13m-5-2v11m15-16v11"),
    "fixe": ("Barre fixe", "GAM", "M5 8h29M8 8v17m23-17v17M4 26h8m15 0h8M8 11l-5 14m28-14 5 14"),
}
DISCIPLINES = {"GAF": ("GAF",), "GAM": ("GAM",), "Mixte": ("GAF", "GAM")}
REFERENCES = [
    (4, "Règlements et compétition", "Qualifications, équipes, jury et droits des gymnastes."),
    (7, "Catégories d’âge", "Filières et niveaux de jugement."),
    (8, "Normes des agrès", "Matériel, hauteurs et règles de présence."),
    (12, "Jugement et lexique", "Tronc commun, arches, paliers et valorisations."),
    (14, "Tableaux des fautes", "Pénalités générales et fautes propres aux agrès."),
    (19, "Technique et angles", "Positions, écarts, amplitudes et réceptions."),
    (25, "Décomposition de la note", "Points du tronc commun et des valorisations par évolution."),
]


def h(value):
    return escape(str(value), quote=True)


def icon(slug):
    return (f'<svg class="apparatus-icon" aria-hidden="true" viewBox="0 0 40 32" '
            f'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
            f'stroke-linejoin="round"><path d="{APPARATUS[slug][2]}"/></svg>')


def discipline_badges(discipline):
    badges = " ".join(f'<span data-discipline="{name}">{name}</span>' for name in DISCIPLINES[discipline])
    return f'<span class="discipline-badges">{badges}</span>'


def discipline_switcher(label):
    return f'''<div class="switcher" data-js hidden role="group" aria-label="{label}">
<button type="button" aria-pressed="true" data-filter="Tous">Tous</button>
<button type="button" aria-pressed="false" data-filter="GAF" data-discipline="GAF">GAF</button>
<button type="button" aria-pressed="false" data-filter="GAM" data-discipline="GAM">GAM</button></div>'''


def layout(title, main, prefix="", apparatus=None):
    home = prefix + "index.html"
    assets = prefix + "assets/2026/"
    theme = f' data-apparatus="{h(apparatus)}"' if apparatus is not None else ""
    return f'''<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Programme technique UFOLEP 2026 de gymnastique artistique. Consultez les exigences par niveau et les arches illustrées par agrès.">
<meta name="theme-color" content="#17253c"><title>{h(title)} | Répertoire gym UFOLEP</title>
<link rel="stylesheet" href="{assets}bootstrap.min.css"><link rel="stylesheet" href="{assets}brochure.css">
<script defer src="{assets}brochure.js"></script></head><body{theme}>
<a class="visually-hidden-focusable skip" href="#contenu">Aller au contenu</a>
<header class="mast"><div class="container d-flex align-items-center justify-content-between gap-3">
<a class="brand" href="{home}"><span class="brand-mark" aria-hidden="true">///</span> Répertoire gym</a>
<nav aria-label="Navigation principale"><a href="{home}#agres">Agrès</a><a href="{home}#reperes">Repères</a>
<a class="pdf-nav" href="{PDF}">Brochure PDF <span aria-hidden="true">↗</span></a></nav></div></header>
<main id="contenu">{main}</main>
<footer><div class="container d-flex flex-wrap justify-content-between gap-2"><span>Gymnastique artistique · UFOLEP</span>
<a href="{PDF}">Source : Programme technique 2026 (PDF)</a></div></footer>
<dialog id="viewer" aria-labelledby="viewer-title"><div class="viewer-head"><div><p class="eyebrow">Extrait de la brochure
<span id="viewer-tier" class="element-tier" hidden></span></p>
<h2 id="viewer-title"></h2></div><button type="button" class="btn btn-outline-dark" id="close-viewer">Fermer</button></div>
<div class="viewer-scroll" tabindex="0" aria-label="Illustration agrandie, défilement possible"><div class="viewer-canvas">
<img alt=""></div></div><div class="viewer-foot">
<button id="zoom" type="button" class="btn btn-sm btn-dark">Agrandir</button>
<a id="viewer-source">Ouvrir la page du PDF ↗</a></div></dialog>
</body></html>
'''


def element_id(board, i):
    return f'el-{board["page"]}-{i + 1}'


def tier_description(tier):
    if tier == "Nomade":
        description = "Nomade"
    elif tier.startswith("PR"):
        description = f"Pré-requis · {tier}"
    else:
        description = f"Palier {tier}"
    return description


def search_panel(boards, local=False):
    entries = []
    for board in boards:
        slug = board["apparatus"]
        path = "" if local else f"agres/{slug}.html"
        for i, element in enumerate(board["elements"]):
            context = f'{APPARATUS[slug][0]} · {board["title"]}'
            number = f' · n° {element["number"]}' if element["number"] else ""
            tier = element["palier"]
            entries.append(f'<a href="{path}#{element_id(board, i)}" data-apparatus="{slug}" data-tier="{h(tier)}"><strong>{h(element["name"])}</strong>'
                           f'<small>{h(context + number)} · {h(tier_description(tier))}</small></a>')
    return f'''<section class="search-panel" data-js hidden aria-label="Recherche dans le répertoire">
<label for="search">Rechercher un élément{' de cet agrès' if local else ' dans tous les agrès'}</label>
<div class="search-field"><span aria-hidden="true">⌕</span>
<input id="search" class="form-control" type="search" placeholder="Nom, numéro, arche, palier…" autocomplete="off"></div>
<p id="search-status" class="small" role="status"></p><ul id="search-results" class="list-unstyled"></ul>
<template id="search-index">{"".join(entries)}</template></section>'''


def home(boards):
    cards = []
    for slug, (name, discipline, _) in APPARATUS.items():
        count = sum(x["apparatus"] == slug for x in boards)
        cards.append(f'''<div class="col" data-disc="{" ".join(DISCIPLINES[discipline])}">
<a class="apparatus-link" data-apparatus="{slug}" href="agres/{slug}.html">
<span class="card-top">{icon(slug)}{discipline_badges(discipline)}</span><strong>{name}</strong>
<span class="card-bottom"><span>{count} arches</span><span aria-hidden="true">↗</span></span></a></div>''')
    refs = "".join(f'<a class="reference" href="{PDF}#page={page}"><span class="ref-page">PDF · {page:02}</span>'
                   f'<span><strong>{title}</strong><small>{blurb}</small></span><b aria-hidden="true">↗</b></a>'
                   for page, title, blurb in REFERENCES)
    return layout("Programme technique 2026", f'''
<div class="container pt-3"><section class="hero">
<div class="hero-copy"><p class="eyebrow"><span class="edition-dot"></span> Gymnastique artistique · Édition 2026</p>
<h1>Programme <em>technique</em></h1><p class="lead">Les exigences par niveau et les arches illustrées de la brochure UFOLEP, agrès par agrès.</p>
<a class="btn btn-light" href="#agres">Choisir un agrès <span aria-hidden="true">↓</span></a></div>
<div class="hero-art"><a href="{PDF}" aria-label="Ouvrir la brochure originale au format PDF">
<img src="assets/2026/couverture.jpg" width="481" height="680" alt="Couverture du programme technique UFOLEP 2026"></a></div>
</section>{search_panel(boards)}
<section id="agres" class="major-section"><p class="eyebrow">01 / Répertoire</p>
<div class="section-top"><div><h2>Choisir un agrès</h2><p>Accéder aux niveaux, aux éléments et aux illustrations.</p></div>
{discipline_switcher("Filtrer les agrès par discipline")}</div>
<div class="row row-cols-1 row-cols-sm-2 row-cols-lg-4 g-3">{"".join(cards)}</div>
<p class="key mt-3">GAF : gymnastique artistique féminine. GAM : gymnastique artistique masculine. Le liseré de chaque agrès reprend la couleur de ses arches.</p></section>
<section id="reperes" class="major-section"><p class="eyebrow">02 / Brochure source</p><h2>Repères de jugement</h2>
<p>Chaque lien ouvre la brochure complète en ligne. Le numéro indique la page du PDF.</p><div class="reference-list">{refs}</div>
</section></div>''')


def level_card(sheet):
    title = f'{sheet["discipline"]} · Évolution {sheet["level"]}'
    badges = discipline_badges(sheet["discipline"])
    path = "../assets/2026/" + h(sheet["image"])
    pdf = f'{PDF}#page={sheet["page"]}'
    groups = []
    for key, heading in (("common", "Tronc commun"), ("bonuses", "Valorisations")):
        if sheet[key]:
            items = "".join(f'<li>{h(line)}</li>' for line in sheet[key])
            groups.append(f'<h4>{heading}</h4><ul>{items}</ul>')
    note = f'<p class="level-note">{h(sheet["note"])}</p>' if sheet["note"] else ""
    if sheet["apparatus"] == "saut":
        score = f'<p class="score"><strong>Barème du saut</strong> · <a href="{pdf}">Valeurs et règles de calcul ↗</a></p>'
    else:
        family = sheet["level"][0]
        common, bonus = {"A": (4, 9), "B": (5, 10), "C": (5, 10)}[family]
        if sheet["level"] == "B1":
            common = 4
        score = (f'<p class="score"><strong>{common + bonus} points</strong> · Tronc commun : {common} · '
                 f'Valorisations : {bonus} · <a href="{PDF}#page=25">Barème ↗</a></p>')
    return f'''<details class="level-card" data-disc="{" ".join(DISCIPLINES[sheet["discipline"]])}"><summary>Évolution {h(sheet["level"])} {badges}</summary><div class="level-body">
<div>{score}{"".join(groups)}{note}<p class="key">Voir les paliers et leurs couleurs sur la fiche originale.</p>
<a href="{pdf}">Tableau complet (PDF, p. {sheet["page"]}) ↗</a></div>
<a class="sheet-preview" href="{path}" data-view data-title="{h(title)}" data-source="{pdf}">
<img loading="lazy" src="{path}" alt="Fiche originale : {h(title)}"><span>Agrandir la fiche ↗</span></a>
</div></details>'''


def element_row(board, i, element, drawings):
    anchor = element_id(board, i)
    name, number = h(element["name"]), h(element["number"])
    tier = element["palier"]
    reference = f'<span class="element-number">n° {number}</span>' if number else ""
    badge = f'<span class="element-tier" data-tier="{h(tier)}" title="{h(tier_description(tier))}">{h(tier)}</span>'
    caption = (f'<span class="element-copy"><span class="element-tags">{badge}{reference}</span>'
               f'<span class="element-name">{name}</span></span>')
    path = drawings[anchor]
    if path is None:
        content = (f'<div id="{anchor}" class="element-link text-entry" tabindex="-1" data-title="{name}">'
                   f'<span class="no-drawing">Sans dessin</span>{caption}</div>')
    else:
        src = "../assets/2026/" + h(path)
        pdf = f'{PDF}#page={board["page"]}'
        content = (f'<a id="{anchor}" class="element-link" href="{src}" data-view data-drawing '
                   f'data-source="{pdf}" data-title="{name}"><span class="element-thumb">'
                   f'<img src="{src}" alt="" loading="lazy" decoding="async"></span>{caption}'
                   '<span class="visually-hidden"> — Agrandir le dessin</span></a>')
    return f'<li>{content}</li>'


def board_panel(board, drawings, opened):
    page, printed, title = board["page"], board["printed"], h(board["title"])
    image = f'../assets/2026/planches/{page}.webp'
    pdf = f'{PDF}#page={page}'
    actions = f'data-view data-source="{pdf}" href="{image}"'
    rows = [element_row(board, i, element, drawings) for i, element in enumerate(board["elements"])]
    index = (f'<details class="element-list"{" open" if opened else ""}><summary>Éléments de l’arche ({len(rows)})</summary>'
             f'<div class="element-browser"><ul class="list-unstyled mb-0">{"".join(rows)}</ul>'
             '<figure class="element-inspector" hidden aria-hidden="true"><p class="eyebrow">Aperçu du mouvement</p>'
             '<div class="inspector-art"></div><figcaption></figcaption></figure></div></details>') if rows else ""
    return f'''<article class="board" id="arche-{page}"><div class="board-intro">
<a {actions} data-title="{title}" class="board-preview"><img src="{image}" loading="lazy"
alt="Agrandir la planche : {title}"></a><div><p class="eyebrow">Planche imprimée {printed}</p>
<h3>{title}</h3><a {actions} data-title="{title}">Voir l’arche illustrée ↗</a>
<a class="source" href="{pdf}">PDF, p. {page}</a></div></div>{index}</article>'''


def apparatus_page(slug, boards, levels, drawings):
    name, discipline, _ = APPARATUS[slug]
    cards = "".join(level_card(sheet) for sheet in levels)
    # A choice between GAF and GAM only makes sense where both exist.
    switcher = discipline_switcher("Filtrer les exigences par discipline") if discipline == "Mixte" else ""
    panels = "".join(board_panel(b, drawings, opened=i == 0) for i, b in enumerate(boards))
    shortcuts = "".join(f'<a href="#arche-{b["page"]}">{h(b["title"])}</a>' for b in boards)
    return layout(name, f'''<div class="container detail">
<p class="trail"><a href="../index.html#agres">← Tous les agrès</a> <span>/ {name}</span></p>
<header class="detail-title">{icon(slug)}<div><p class="eyebrow">{discipline_badges(discipline)} · Programme 2026</p><h1>{name}</h1></div></header>
<nav class="section-nav" aria-label="Rubriques de l’agrès"><a href="#niveaux">Exigences par niveau ↓</a>
<a href="#arches">Arches illustrées ↓</a></nav>{search_panel(boards, local=True)}
<section class="major-section" id="niveaux"><p class="eyebrow">01 / Programme</p>
<div class="section-top"><div><h2>Exigences par niveau</h2><p>Choisissez une évolution pour lire sa fiche de jugement.</p></div>{switcher}</div>
<div class="levels">{cards}</div></section>
<section class="major-section" id="arches"><p class="eyebrow">02 / Répertoire</p><h2>Arches illustrées</h2>
<p>Ouvrez une arche pour voir les dessins. Survolez un élément pour le consulter ou sélectionnez-le pour l’agrandir.</p>
<details class="reading-key"><summary>Comment lire une arche ?</summary><dl>
<dt>Arche et palier</dt><dd>L’arche regroupe les éléments par famille technique. Le palier indique leur niveau dans cette arche.</dd>
<dt>Paliers autorisés et valorisables</dt><dd>Les premiers comptent pour le tronc commun ; les seconds peuvent valider une valorisation.</dd>
<dt>Pré-requis et nomades</dt><dd>Le pré-requis est la base de l’arche. Un nomade est un élément isolé : il peut compter dans le tronc commun, mais pas dans une valorisation.</dd>
</dl><a href="{PDF}#page=13">Lire le lexique (PDF, p. 13) ↗</a></details>
<nav class="arche-nav" aria-label="Aller à une arche">{shortcuts}</nav>{panels}</section>
<p class="back"><a href="../index.html#agres">← Choisir un autre agrès</a></p></div>''', "../", slug)


def build():
    boards = json.loads((ASSETS / "arches.json").read_text())
    levels = json.loads((ASSETS / "programme.json").read_text())
    drawings = json.loads((ASSETS / "elements.json").read_text())
    anchors = {element_id(board, i) for board in boards for i in range(len(board["elements"]))}
    if anchors != set(drawings):
        raise ValueError("Le catalogue des dessins ne correspond pas aux éléments des arches.")
    by_board, by_level = defaultdict(list), defaultdict(list)
    for board in boards:
        by_board[board["apparatus"]].append(board)
    for sheet in levels:
        by_level[sheet["apparatus"]].append(sheet)
    if set(by_board) != set(APPARATUS) or set(by_level) != set(APPARATUS):
        raise ValueError("Le catalogue ne couvre pas les huit agrès.")
    if sorted(x["page"] for x in boards) != list(range(35, 76)):
        raise ValueError("Une planche est absente ou en double.")
    pages = {f'agres/{slug}.html': apparatus_page(slug, by_board[slug], by_level[slug], drawings) for slug in APPARATUS}
    pages["index.html"] = home(boards)
    (DOCS / "agres").mkdir(exist_ok=True)
    for path, html in pages.items():
        (DOCS / path).write_text(html, encoding="utf-8")
    print(f"{len(pages)} pages HTML · {len(boards)} arches · {len(levels)} fiches de niveau")


if __name__ == "__main__":
    build()
