"""Do not import a PDF whose text is already in another PDF, decided by the share of pdftotext lines that match:
an exercise sheet contained in its Lösung, and a click-by-click slide build of a lecture that is already there.
"""
from pathlib import Path

from .i18n import L
from . import portable
from .names import name_key
from .plan import Entry

SOLUTION_WORDS = ("loesung", "losung", "solution", "solutions", "lsg", "musterloesung")
THRESHOLD = 0.85
# A click build ("Folien mit Klicks") repeats each slide once per animation step: same lines, 2.5-6x the pages.
# Real updates of the same lecture stay far below this (observed up to 1.2x).
BUILD_PAGE_RATIO = 1.5


def _pages(path: Path) -> list[str] | None:
    return portable.pdf_pages(path, timeout=60)


def _lines(path: Path) -> list[str] | None:
    pages = _pages(path)
    if pages is None:
        return None
    lines = [" ".join(x.split()) for x in "\n".join(pages).splitlines()]
    return [x for x in lines if x]


def _share(part: set[str], whole: set[str]) -> float:
    return len(part & whole) / len(part) if part else 0.0


def solution_partner(e: Entry, entries: list[Entry]) -> Entry | None:
    k = name_key(e.item.m.name).split()
    if not k or set(k) & set(SOLUTION_WORDS):
        return None
    for o in entries:
        ok = name_key(o.item.m.name).split()
        if o is not e and len(ok) == len(k) + 1 and set(ok) - set(k) <= set(SOLUTION_WORDS) and ok[:len(k)] == k:
            return o
    return None


def drop_contained_tasks(entries: list[Entry], pferd_dir: Path) -> None:
    """Turn a newly added exercise PDF into ignored (status = ignored) when its Lösung already contains the exercise text."""
    for e in entries:
        if e.item.status != "new" or e.item.m.ext != ".pdf":
            continue
        partner = solution_partner(e, entries)
        if partner is None:
            continue
        task, sol = _lines(pferd_dir / e.item.m.mirror_path), _lines(pferd_dir / partner.item.m.mirror_path)
        if not task or sol is None:
            continue
        have = set(sol)
        ratio = sum(x in have for x in task) / len(task)
        if ratio >= THRESHOLD:
            e.status, e.dest = "ignored", None
            e.note = L(f"题目已包含在 {partner.item.m.name} 里（{ratio:.0%} 的行相同），不单独存", f"Exercise is already contained in {partner.item.m.name} ({ratio:.0%} of lines match), not stored separately")


def is_click_build(new: Path, other: Path) -> bool:
    """True if `new` has at least BUILD_PAGE_RATIO times the pages of `other` and both share THRESHOLD of their lines."""
    a, b = _pages(new), _pages(other)
    if not a or not b or len(a) < BUILD_PAGE_RATIO * len(b):
        return False
    la = {" ".join(x.split()) for x in "\n".join(a).splitlines()} - {""}
    lb = {" ".join(x.split()) for x in "\n".join(b).splitlines()} - {""}
    return _share(la, lb) >= THRESHOLD and _share(lb, la) >= THRESHOLD


def drop_click_builds(entries: list[Entry], pferd_dir: Path, local: list[tuple[str, Path]]) -> None:
    """Turn a new or updated PDF into ignored when it is a click build of a PDF with the same name key
    (`_final`, `v2` etc. are ignored by the key), either already local (any folder) or arriving in this run.
    local: (file name, path) of the course's local PDFs. An ignored update keeps the local file as it is."""
    remote = [(o.item.m.name, pferd_dir / o.item.m.mirror_path, o) for o in entries
              if o.item.m.ext == ".pdf" and o.status not in ("ignored", "identical", "duplicate")]
    for e in entries:
        if e.status not in ("new", "updated") or e.item.m.ext != ".pdf":
            continue
        k, src = name_key(e.item.m.name), pferd_dir / e.item.m.mirror_path
        cands = [(n, p) for n, p in local] + [(n, p) for n, p, o in remote if o is not e]
        hit = next((n for n, p in cands if p != src and name_key(n) == k and is_click_build(src, p)), None)
        if hit is not None:
            e.status, e.dest = "ignored", None
            e.note = L(f"是 {hit} 的逐步点击版（同样内容、页数多几倍），不单独存",
                       f"Click-by-click build of {hit} (same content, several times the pages), not stored separately")
