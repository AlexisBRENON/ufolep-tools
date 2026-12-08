"""Functional tests for the generated site. Run with uv and Chromium (see README)."""
import json
import re
import shutil
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


DOCS = Path(__file__).resolve().parents[1] / "docs"
ASSETS = DOCS / "assets" / "2026"


class BrochureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = sync_playwright().start()
        cls.browser = cls.runner.chromium.launch(executable_path=shutil.which("chromium"))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.runner.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        self.addCleanup(self.page.close)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto((DOCS / "index.html").as_uri())

    def test_mobile_navigation_and_level(self):
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("Programme technique")
        cards = self.page.locator("#agres .apparatus-link")
        expect(cards).to_have_count(8)
        self.page.get_by_role("button", name="GAF", exact=True).click()
        expect(cards.filter(visible=True)).to_have_count(4)
        self.page.get_by_role("button", name="GAM", exact=True).click()
        expect(cards.filter(visible=True)).to_have_count(6)
        self.page.locator('a.apparatus-link[href="agres/anneaux.html"]').click()
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Anneaux")
        self.page.locator("#niveaux summary").first.click()
        expect(self.page.locator("#niveaux details[open]")).to_contain_text("A1")
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 390)
        self.assertEqual(self.errors, [])

    def test_cards_and_arches_use_the_colour_of_the_printed_plate(self):
        palette = {
            "sol": (251, 186, 50), "saut": (251, 186, 50), "asymetriques": (0, 129, 201),
            "poutre": (203, 4, 109), "anneaux": (203, 4, 109), "arcons": (255, 221, 0),
            "paralleles": (100, 189, 163), "fixe": (0, 155, 200),
        }
        for slug, rgb in palette.items():
            with self.subTest(apparatus=slug):
                self.page.goto((DOCS / "index.html").as_uri())
                card = self.page.locator(f'a.apparatus-link[href="agres/{slug}.html"]')
                self.assertEqual(card.evaluate("e => getComputedStyle(e).borderTopColor"), f"rgb{rgb}")
                card.click()
                expect(self.page.locator(".board").first).to_have_css("border-top-color", f"rgb{rgb}")

    def test_discipline_colours_follow_the_sheet_not_the_apparatus(self):
        def verify_badges(container, names):
            badges = container.locator("[data-discipline]")
            self.assertEqual(badges.all_text_contents(), names)
            for badge, name in zip(badges.all(), names):
                self.assertEqual(swatch(badge), gradients[name])

        def swatch(locator):
            return locator.evaluate("e => getComputedStyle(e, '::before').backgroundImage")

        gradients = {
            "GAF": "linear-gradient(90deg, rgb(219, 109, 144), rgb(177, 83, 145), rgb(143, 67, 116))",
            "GAM": "linear-gradient(90deg, rgb(85, 144, 156), rgb(111, 186, 200))",
        }
        for name in gradients:
            button = self.page.get_by_role("button", name=name, exact=True)
            self.assertEqual(swatch(button), gradients[name])
            button.click()
            expect(button).to_have_attribute("aria-pressed", "true")
        for slug, names in [("saut", ["GAF", "GAM"]), ("asymetriques", ["GAF"]), ("anneaux", ["GAM"])]:
            card = self.page.locator(f'a.apparatus-link[href="agres/{slug}.html"]')
            verify_badges(card, names)
        self.page.goto((DOCS / "agres" / "saut.html").as_uri())
        verify_badges(self.page.locator(".detail-title"), ["GAF", "GAM"])
        summaries = self.page.locator("#niveaux summary")
        verify_badges(summaries.filter(has_text="A1"), ["GAF", "GAM"])
        verify_badges(summaries.filter(has_text="A2"), ["GAF"])
        self.page.goto((DOCS / "agres" / "sol.html").as_uri())
        floor = self.page.locator("#niveaux summary").filter(has_text="A1")
        verify_badges(floor.nth(0), ["GAF"])
        verify_badges(floor.nth(1), ["GAM"])

    def test_discipline_choice_is_shared_between_home_and_level_requirements(self):
        def pressed(name):
            return self.page.get_by_role("button", name=name, exact=True)

        def visible_levels():
            return self.page.locator("#niveaux .level-card").filter(visible=True)

        pressed("GAF").click()
        self.page.locator('a.apparatus-link[href="agres/sol.html"]').click()
        expect(pressed("GAF")).to_have_attribute("aria-pressed", "true")
        expect(visible_levels()).to_have_count(8)
        expect(visible_levels().locator("[data-discipline=GAM]")).to_have_count(0)
        pressed("GAM").click()
        expect(visible_levels()).to_have_count(6)
        expect(visible_levels().locator("[data-discipline=GAF]")).to_have_count(0)
        pressed("Tous").click()
        expect(visible_levels()).to_have_count(14)
        pressed("GAM").click()
        self.page.locator("header.mast .brand").click()
        expect(pressed("GAM")).to_have_attribute("aria-pressed", "true")
        expect(self.page.locator("#agres .apparatus-link").filter(visible=True)).to_have_count(6)
        # Vault sheets marked "Mixte" belong to both disciplines.
        self.page.locator('a.apparatus-link[href="agres/saut.html"]').click()
        expect(visible_levels()).to_have_count(6)
        pressed("GAF").click()
        expect(visible_levels()).to_have_count(8)

    def test_level_selector_only_appears_where_both_disciplines_exist(self):
        self.page.get_by_role("button", name="GAF", exact=True).click()
        self.page.goto((DOCS / "agres" / "anneaux.html").as_uri())
        expect(self.page.get_by_role("button", name="GAF", exact=True)).to_have_count(0)
        expect(self.page.locator("#niveaux .level-card").filter(visible=True)).to_have_count(6)
        self.page.goto((DOCS / "agres" / "poutre.html").as_uri())
        expect(self.page.get_by_role("button", name="GAM", exact=True)).to_have_count(0)
        expect(self.page.locator("#niveaux .level-card").filter(visible=True)).to_have_count(8)

    def test_search_opens_correct_illustration(self):
        search = self.page.get_by_role("searchbox")
        search.fill("zzzzimpossible")
        expect(self.page.locator("#search-status")).to_contain_text("Aucun")
        search.fill("jonasson P7")
        result = self.page.locator("#search-results a").first
        expect(result).to_contain_text(re.compile("Jonasson", re.I))
        result.click()
        target = self.page.locator(":target")
        expect(target).to_contain_text(re.compile("Jonasson", re.I))
        expect(target.locator(".element-tier")).to_have_text("P7")
        thumb = target.locator("img")
        expect(thumb).to_be_visible()
        expect(thumb).to_have_attribute("src", re.compile(r"/elements/.+\.webp$"))
        target.click()
        dialog = self.page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        expect(dialog.locator("#viewer-tier")).to_have_text("P7")
        self.assertEqual(dialog.locator("img").evaluate("img => img.src"), thumb.evaluate("img => img.src"))
        self.assertGreater(dialog.locator("img").evaluate("async img => { await img.decode(); return img.naturalWidth; }"), 0)
        expect(dialog.locator(".marker")).to_have_count(0)
        self.page.keyboard.press("Escape")
        expect(dialog).not_to_be_visible()
        self.assertEqual(self.errors, [])

    def test_hover_and_keyboard_change_the_arch_preview(self):
        self.page.set_viewport_size({"width": 1200, "height": 850})
        self.page.goto((DOCS / "agres" / "anneaux.html").as_uri())
        board = self.page.locator("#arche-66")
        board.locator(".element-list summary").click()
        preview = board.locator(".element-inspector")
        links = board.locator("a.element-link")
        for action, i in [("hover", 2), ("focus", 5)]:
            link = links.nth(i)
            getattr(link, action)()
            expect(preview.locator("img")).to_be_visible()
            self.assertEqual(preview.locator("img").evaluate("img => img.src"), link.evaluate("a => a.href"))
            expect(preview.locator("figcaption")).to_contain_text(link.get_attribute("data-title"))
            expect(preview.locator(".element-tier")).to_have_text(link.locator(".element-tier").inner_text())
            expect(self.page.get_by_role("dialog")).to_have_count(0)
        self.page.keyboard.press("Enter")
        expect(self.page.get_by_role("dialog")).to_be_visible()
        self.page.keyboard.press("Escape")
        expect(links.nth(5)).to_be_focused()
        self.assertEqual(self.errors, [])

    def test_text_only_prerequisite_has_no_unrelated_picture(self):
        self.page.get_by_role("searchbox").fill("rondade arrivée debout sur tapis de 80cm")
        self.page.locator("#search-results a").first.click()
        entry = self.page.locator(":target")
        expect(entry).to_contain_text("Sans dessin")
        expect(entry.locator(".element-tier")).to_have_text("PR4")
        expect(entry.locator("img")).to_have_count(0)
        self.assertIsNone(entry.get_attribute("href"))

    def test_tier_search_keeps_nomades_and_prerequisites_distinct(self):
        search = self.page.get_by_role("searchbox")
        for term, pattern in [("PR", r"^PR[1-4]?$"), ("Nomade", r"^Nomade$"), ("P1", r"^P1$")]:
            search.fill(term)
            results = self.page.locator("#search-results a")
            expect(results.first).to_have_attribute("data-tier", re.compile(pattern))
            self.assertTrue(all(re.fullmatch(pattern, item) for item in
                                results.evaluate_all("links => links.map(a => a.dataset.tier)")))

    def test_touch_does_not_require_hover(self):
        phone = self.browser.new_page(is_mobile=True, has_touch=True, viewport={"width": 360, "height": 780})
        self.addCleanup(phone.close)
        phone.goto((DOCS / "agres" / "anneaux.html").as_uri() + "#el-66-4")
        entry = phone.locator(":target")
        expect(entry.locator("img")).to_be_visible()
        expect(phone.locator("#arche-66 .element-inspector")).not_to_be_visible()
        entry.tap()
        dialog = phone.get_by_role("dialog")
        expect(dialog).to_be_visible()
        self.assertEqual(dialog.locator("img").evaluate("img => img.src"), entry.evaluate("a => a.href"))
        phone.get_by_role("button", name="Fermer").tap()
        expect(dialog).not_to_be_visible()
        self.assertLessEqual(phone.evaluate("document.documentElement.scrollWidth"), 360)

    def test_subpath_with_javascript_disabled(self):
        # GitHub Pages serves this project under /ufolep-tools/, not the domain root.
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "ufolep-tools").symlink_to(DOCS, target_is_directory=True)
            handler = partial(SimpleHTTPRequestHandler, directory=directory)
            with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    base = f"http://127.0.0.1:{server.server_port}/ufolep-tools/"
                    page = self.browser.new_page(java_script_enabled=False)
                    self.addCleanup(page.close)
                    page.goto(base)
                    expect(page.get_by_role("searchbox")).to_have_count(0)
                    page.locator('a.apparatus-link[href="agres/saut.html"]').click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Saut")
                    page.locator("#niveaux summary").first.click()
                    sheet = page.locator("#niveaux details[open] .sheet-preview")
                    expect(sheet).to_be_visible()
                    self.assertTrue(page.request.get(sheet.evaluate("a => a.href")).ok)
                    drawing = page.locator("#arches .element-list a.element-link").first
                    expect(drawing.locator("img")).to_be_visible()
                    expect(drawing).to_have_attribute("href", re.compile(r"/elements/.+\.webp$"))
                    link = page.locator("#arches .board-preview").first
                    link.click()
                    self.assertEqual(page.url, base + "assets/2026/planches/35.webp")
                finally:
                    server.shutdown()

    def test_sources_and_apparatus_coverage(self):
        arches = json.loads((ASSETS / "arches.json").read_text())
        programme = json.loads((ASSETS / "programme.json").read_text())
        self.assertEqual(sorted(board["page"] for board in arches), list(range(35, 76)))
        tiers = {(b["page"], i): e["palier"] for b in arches for i, e in enumerate(b["elements"], 1)}
        # Source plates: the vault has PR1–4, three unillustrated beam
        # connections occupy P5–7, and the footer on p. 44 is off-centre.
        for page, pairs in {
            35: {18: "PR1", 12: "PR2", 13: "PR3", 19: "PR4", 17: "P1", 14: "Nomade"},
            36: {15: "PR4"}, 44: {21: "Nomade"}, 46: {1: "PR", 16: "P7", 17: "P6", 18: "P5"},
            66: {13: "P1", 10: "P2", 1: "P3", 5: "P4", 2: "P5", 6: "P6", 4: "P7"},
        }.items():
            for i, expected in pairs.items():
                self.assertEqual(tiers[page, i], expected)
        self.assertEqual({x["page"] for x in programme}, set(range(26, 35)))
        for board in arches:
            self.assertTrue((ASSETS / "planches" / f'{board["page"]}.webp').is_file())
            for element in board["elements"]:
                left, top, right, bottom = element["box"]
                self.assertTrue(0 <= left < right <= 1 and 0 <= top < bottom <= 1)
        for sheet in programme:
            self.assertTrue((ASSETS / sheet["image"]).is_file())
        self.assertTrue((ASSETS / "programme-technique.pdf").is_file())


if __name__ == "__main__":
    unittest.main()
