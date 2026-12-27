"""Do not import the question sheet when it is already contained in the Loesung: pairing rule, containment-ratio threshold, no-op when pdftotext is missing."""
import unittest
from pathlib import Path
from unittest import mock

from isync import included
from isync.match import Item
from isync.plan import Entry
from tests.test_match_early import M


def E(name):
    return Entry(Item(M(f"Übung/{name}", name), "new"), "Uebung", f"Uebung/Original/{name}")


class Included(unittest.TestCase):
    def test_partner_rules(self):
        es = [E("blatt_01.pdf"), E("blatt_01_loesung.pdf"), E("blatt_02.pdf"), E("Blatt 03 Solution.pdf"), E("Blatt 03.pdf")]
        self.assertEqual(included.solution_partner(es[0], es).item.m.name, "blatt_01_loesung.pdf")
        self.assertIsNone(included.solution_partner(es[1], es))
        self.assertIsNone(included.solution_partner(es[2], es))
        self.assertEqual(included.solution_partner(es[4], es).item.m.name, "Blatt 03 Solution.pdf")

    def test_drop_when_contained(self):
        es = [E("blatt_01.pdf"), E("blatt_01_loesung.pdf"), E("blatt_02.pdf"), E("blatt_02_loesung.pdf")]
        texts = {"blatt_01.pdf": ["A1", "B", "C"], "blatt_01_loesung.pdf": ["A1", "B", "C", "Lösung"],
                 "blatt_02.pdf": ["X", "Y", "Z"], "blatt_02_loesung.pdf": ["X", "Q"]}
        with mock.patch.object(included, "_lines", side_effect=lambda p: texts[Path(p).name]):
            included.drop_contained_tasks(es, Path("/m"))
        self.assertEqual([e.status for e in es], ["ignored", "new", "new", "new"])
        self.assertIsNone(es[0].dest)
        self.assertIn("blatt_01_loesung.pdf", es[0].note)

    def test_no_pdftotext_keeps_everything(self):
        es = [E("blatt_01.pdf"), E("blatt_01_loesung.pdf")]
        with mock.patch.object(included.portable, "pdf_pages", return_value=None):
            included.drop_contained_tasks(es, Path("/m"))
        self.assertEqual(es[0].status, "new")


def V(name, status="new"):
    return Entry(Item(M(f"Vorlesungen/Folien mit Klicks/{name}", name), status), "Vorlesung", f"Vorlesung/{name}")


SLIDES = ["Endliche Automaten", "Definition", "Beispiel", "Satz", "Beweis"]
# One page per click: each slide repeated with one more line, as in "Folien mit Klicks".
BUILD = ["\n".join(SLIDES[:i]) for i in range(1, 6)] * 2
PLAIN = ["\n".join(SLIDES)] * 2


class ClickBuilds(unittest.TestCase):
    def run_drop(self, es, local, pages):
        with mock.patch.object(included, "_pages", side_effect=lambda p: pages[Path(p).name]):
            included.drop_click_builds(es, Path("/m"), [(n, Path("/v") / n) for n in local])

    def test_build_of_local_plain_is_ignored(self):
        es = [V("VL_02-Automaten_final.pdf")]
        self.run_drop(es, ["VL_02_Automaten.pdf"], {"VL_02-Automaten_final.pdf": BUILD, "VL_02_Automaten.pdf": PLAIN})
        self.assertEqual(es[0].status, "ignored")
        self.assertIsNone(es[0].dest)
        self.assertIn("VL_02_Automaten.pdf", es[0].note)

    def test_build_arriving_with_its_plain_keeps_the_plain(self):
        es = [V("VL_03.pdf"), V("VL_03_final.pdf")]
        self.run_drop(es, [], {"VL_03.pdf": PLAIN, "VL_03_final.pdf": BUILD})
        self.assertEqual([e.status for e in es], ["new", "ignored"])

    def test_update_that_is_a_build_keeps_the_local_file(self):
        es = [V("VL_05_final.pdf", "updated")]
        self.run_drop(es, ["VL_05.pdf"], {"VL_05_final.pdf": BUILD, "VL_05.pdf": PLAIN})
        self.assertEqual(es[0].status, "ignored")

    def test_real_updates_and_other_lectures_are_kept(self):
        es = [V("VL_06_final.pdf", "updated"), V("VL_07_final.pdf")]
        longer = PLAIN * 2 + ["\n".join(SLIDES)]  # 1.25x the pages: a revised lecture, not a click build
        pages = {"VL_06_final.pdf": longer, "VL_06.pdf": PLAIN * 2,
                 "VL_07_final.pdf": BUILD, "VL_08.pdf": PLAIN}
        self.run_drop(es, ["VL_06.pdf", "VL_08.pdf"], pages)
        self.assertEqual([e.status for e in es], ["updated", "new"])

    def test_build_with_new_content_is_kept(self):
        es = [V("VL_09_final.pdf")]
        build = BUILD + ["Neuer Abschnitt\nKellerautomat\nGrammatik\nAbleitung\nSprache"]
        self.run_drop(es, ["VL_09.pdf"], {"VL_09_final.pdf": build, "VL_09.pdf": PLAIN})
        self.assertEqual(es[0].status, "new")

    def test_no_pdftotext_keeps_everything(self):
        es = [V("VL_02_final.pdf")]
        with mock.patch.object(included.portable, "pdf_pages", return_value=None):
            included.drop_click_builds(es, Path("/m"), [("VL_02.pdf", Path("/v/VL_02.pdf"))])
        self.assertEqual(es[0].status, "new")


if __name__ == "__main__":
    unittest.main()
