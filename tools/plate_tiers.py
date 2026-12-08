"""Read element tiers from the geometry and printed keys of the 2026 plates."""
import math
import re
from bisect import bisect_left
from dataclasses import dataclass


@dataclass(frozen=True)
class PlateKey:
    center_x: float
    baseline: float
    y_scale: float
    radii: tuple
    footer_y: float
    divider_x: float
    prerequisites: tuple

    @classmethod
    def read(cls, page):
        paths = page.get_drawings()
        # The six coloured semi-ellipses share a baseline immediately above
        # the P2…P7 keys. Their uncoloured central opening is P1.
        words = page.get_text("words")
        labels = [w for w in words if re.fullmatch(r"P[2-7]", w[4])]
        if len(labels) != 12:
            raise ValueError(f"Expected two printed keys for each band on PDF p. {page.number + 1}")
        label_top = min(w[1] for w in labels)
        rings = sorted((p for p in paths if p["type"] == "fs" and len(p["items"]) == 10
                        and abs(p["rect"].y1 - label_top) < 3 and p["rect"].width > page.rect.width / 3),
                       key=lambda p: p["rect"].width)
        if len(rings) != 6:
            raise ValueError(f"Expected six coloured rings on PDF p. {page.number + 1}")
        first = rings[0]["rect"]
        cx, baseline = (first.x0 + first.x1) / 2, first.y1
        ends = [pt.x for item in rings[0]["items"] if item[0] == "l"
                for pt in item[1:] if abs(pt.y - baseline) < 0.1]
        radii = (min(abs(x - cx) for x in ends), *(p["rect"].width / 2 for p in rings))
        # The white rule divides PR from Nomade. Its position changes with
        # the page. A few plates overprint an earlier version of the footer.
        dividers = [p["rect"] for p in paths if p["type"] == "s" and p["width"] == 17
                    and p["rect"].width < 0.1 and p["rect"].height > 145 and p["rect"].y0 > baseline]
        if not dividers:
            raise ValueError(f"Missing footer divider on PDF p. {page.number + 1}")
        divider = dividers[-1]
        prerequisites = tuple(((w[0] + w[2]) / 2, w[4]) for w in words
                              if re.fullmatch(r"PR[1-4]", w[4]) and w[1] > divider.y0)
        key = cls(cx, baseline, first.width / (2 * first.height), radii,
                  divider.y0, divider.x0, prerequisites)
        for w in labels:
            if key.classify((w[0] + w[2]) / 2, baseline) != w[4]:
                raise ValueError(f"Band does not match printed {w[4]} on PDF p. {page.number + 1}")
        return key

    def classify(self, x, y):
        if y >= self.footer_y:
            if x > self.divider_x:
                tier = "Nomade"
            elif self.prerequisites:
                slot_x, tier = min(self.prerequisites, key=lambda pair: abs(x - pair[0]))
                if abs(x - slot_x) > 40:
                    raise ValueError(f"Vault prerequisite does not align with its printed key: {(x, y)}")
            else:
                tier = "PR"
        else:
            radius = math.hypot(x - self.center_x, (y - self.baseline) * self.y_scale)
            index = bisect_left(self.radii, radius)
            if index == len(self.radii):
                raise ValueError(f"Element outside all seven tiers: {(x, y)}")
            tier = f"P{index + 1}"
        return tier
