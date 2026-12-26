#!/usr/bin/env python3
"""Padri da Documenta Catholica Omnia.

L'elenco è il loro: apostolici, del deserto, greci, esicasti, latini.
Se c'è la lingua originale in un file leggibile, entra quella.
Se manca, entra la traduzione italiana, e se manca l'italiana entra l'inglese.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://www.documentacatholicaomnia.eu/"
ROOT = Path(__file__).resolve().parents[2]
VAULT = ROOT.parent / "VaultTheology"
AUTHORS = VAULT / "Authors"
CATALOG = VAULT / "Padri" / "catalog.json"
UA = {"User-Agent": "Mozilla/5.0 (theology-vault; educational)"}
INDEXES = [
    ("apostolici", "20_10_Patres_Apostolici.html"),
    ("deserto", "20_20_Desertorum_Patres.html"),
    ("greci", "20_30_Ecclesiae_Patres_Graeci.html"),
    ("esicasti", "20_35_Esicasti_Patres.html"),
    ("latini", "20_40_Ecclesiae_Patres_Latini.html"),
]
# Lingua originale se il file si legge. Altrimenti italiano, poi inglese.
ORIG = ("GM", "GR", "LT", "LA", "SY", "HE", "CP")
TRANS = ("IT", "EN")


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self._href = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            if href:
                self._href = href
                self._text = []

    def handle_data(self, data):
        if self._href:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def get(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except Exception as e:
        print("  fail", url[-80:], type(e).__name__)
        return None


def abs_url(href: str, page: str) -> str:
    return urllib.parse.urljoin(page, href)


def slug(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")[:80] or "opera"


def author_name(page: str) -> str:
    name = page.split("-_", 1)[-1]
    name = re.sub(r"\.html$", "", name)
    name = name.replace(",", "").replace(" ", "_")
    return name


def extract_doc(data: bytes, suffix: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"in{suffix}"
        src.write_bytes(data)
        out = Path(tmp) / "out.txt"
        if suffix == ".pdf":
            subprocess.run(["pdftotext", "-q", str(src), str(out)], check=False)
        else:
            subprocess.run(
                ["textutil", "-convert", "txt", "-output", str(out), str(src)],
                check=False,
            )
        if not out.exists():
            return ""
        return out.read_text(encoding="utf-8", errors="replace").strip()


def write_atom(folder: str, work: str, title: str, body: str, meta: dict) -> None:
    dest = AUTHORS / folder / "Atomized" / work
    dest.mkdir(parents=True, exist_ok=True)
    tags = "\n".join(f"  - {t}" for t in meta.get("tags") or ["padri"])
    fm = f"""---
title: "{title.replace('"', '')}"
author: "{meta['author']}"
shelf: {meta['shelf']}
lang: {meta['lang']}
mode: {meta['mode']}
source: {meta['page']}
tags:
{tags}
---

"""
    (dest / "001.md").write_text(fm + body.strip() + "\n", encoding="utf-8")


def main() -> None:
    authors = []
    for shelf, index in INDEXES:
        page = urllib.parse.urljoin(BASE, index)
        raw = get(page)
        if not raw:
            continue
        parser = LinkParser()
        parser.feed(raw.decode("latin-1", "replace"))
        for href, title in parser.links:
            if not href.startswith("20_"):
                continue
            authors.append({
                "shelf": shelf,
                "name": title,
                "folder": author_name(href),
                "page": abs_url(href, page),
            })
        print(shelf, sum(1 for a in authors if a["shelf"] == shelf))

    works = []
    for author in authors:
        raw = get(author["page"])
        if not raw:
            continue
        parser = LinkParser()
        parser.feed(raw.decode("latin-1", "replace"))
        by_work = defaultdict(list)
        for href, title in parser.links:
            if "04z/" not in href:
                continue
            m = re.search(r"__([A-Z]{2})\.(doc|docx|pdf)", href)
            if not m:
                continue
            lang, kind = m.group(1), m.group(2)
            work = slug(re.sub(r"\[[^\]]*\]", "", title) or href)
            by_work[work].append({
                "title": title or work,
                "lang": lang,
                "kind": kind,
                "page": abs_url(href, author["page"]),
            })
        for work, variants in by_work.items():
            orig = [v for v in variants if v["lang"] in ORIG]
            chosen = None
            for code in ORIG + TRANS:
                for kind in ("doc", "docx"):
                    pool = orig if code in ORIG else variants
                    hit = next((v for v in pool if v["lang"] == code and v["kind"] == kind), None)
                    if hit:
                        chosen = hit
                        break
                if chosen:
                    break
            scan = None
            if chosen is None or chosen["lang"] not in ORIG:
                scan = next((v for v in orig if v["kind"] == "pdf"), None)
            works.append({
                "author": author["name"],
                "folder": author["folder"],
                "shelf": author["shelf"],
                "work": work,
                "title": (chosen or variants[0])["title"],
                "chosen": chosen,
                "scan": scan,
                "langs": sorted({v["lang"] for v in variants}),
                "author_page": author["page"],
            })
        print(" ", author["folder"], len(by_work))

    print("works", len(works), "with original", sum(1 for w in works if w["chosen"]))
    done = 0
    for w in works:
        chosen = w["chosen"]
        existing = AUTHORS / w["folder"] / "Atomized" / w["work"] / "001.md"
        if existing.is_file() and chosen and chosen["lang"] in ORIG:
            old = existing.read_text(encoding="utf-8", errors="replace")
            if "mode: testo" in old and len(old) > 800:
                w["mode"] = "testo"
                w["lang"] = chosen["lang"]
                w["chars"] = len(old)
                w["page"] = chosen["page"]
                continue
        scan = w.get("scan")
        if not chosen and scan:
            w["mode"] = "scansione"
            w["chars"] = 0
            w["page"] = scan["page"]
            w["lang"] = scan["lang"]
            body = (
                f"{w['author']}, {w['title']}. Lingua sul sito: {scan['lang']}. "
                f"Il file è una scansione, senza strato di testo.\n\n"
                f"La scheda, da linkare, è questa: {scan['page']}"
            )
            write_atom(w["folder"], w["work"], w["title"], body, {
                "author": w["author"], "shelf": w["shelf"], "lang": scan["lang"].lower(),
                "mode": "scansione", "page": scan["page"], "tags": ["padri", w["shelf"]],
            })
            continue
        if not chosen:
            body = (
                f"{w['author']}. Su Documenta Catholica Omnia questa opera c'è in "
                f"{', '.join(w['langs']) or 'una lingua non segnata'}, non nella lingua originale.\n\n"
                f"Scheda: {w['author_page']}"
            )
            write_atom(w["folder"], w["work"], w["title"], body, {
                "author": w["author"], "shelf": w["shelf"], "lang": "nd",
                "mode": "manca-originale", "page": w["author_page"], "tags": ["padri", w["shelf"]],
            })
            w["mode"] = "manca-originale"
            w["chars"] = 0
            continue
        wrap = get(chosen["page"])
        if not wrap:
            w["mode"] = "errore"
            continue
        html = wrap.decode("latin-1", "replace")
        m = re.search(r'HREF="(\.\./[^"]+\.(?:doc|docx|pdf))"', html, re.I)
        if not m:
            w["mode"] = "senza-file"
            continue
        file_url = urllib.parse.urljoin(chosen["page"], m.group(1))
        data = get(file_url)
        if not data:
            w["mode"] = "errore"
            continue
        suffix = "." + chosen["kind"]
        text = extract_doc(data, suffix)
        w["chars"] = len(text)
        w["page"] = chosen["page"]
        w["lang"] = chosen["lang"]
        if len(text) > 400:
            w["mode"] = "testo"
            body = text
        else:
            w["mode"] = "scansione"
            body = (
                f"{w['author']}, {w['title']}. Lingua sul sito: {chosen['lang']}. "
                f"Il file è una scansione, senza strato di testo.\n\n"
                f"La scheda, da linkare, è questa: {chosen['page']}"
            )
        write_atom(w["folder"], w["work"], w["title"], body, {
            "author": w["author"], "shelf": w["shelf"], "lang": chosen["lang"].lower(),
            "mode": w["mode"], "page": chosen["page"], "tags": ["padri", w["shelf"]],
        })
        done += 1
        if done % 25 == 0:
            print("  written", done)

    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    public = []
    for w in works:
        public.append({k: v for k, v in w.items() if k not in ("chosen", "scan")})
    CATALOG.write_text(json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
    from collections import Counter
    print("done", Counter(w.get("mode") for w in works))


if __name__ == "__main__":
    main()
