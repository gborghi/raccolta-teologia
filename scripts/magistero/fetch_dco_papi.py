#!/usr/bin/env python3
"""Papi e concili da Documenta Catholica Omnia.

Tutti i papi il cui regno comincia prima di Leone XIII, i concili ecumenici
e i sinodi regionali. Se il file in lingua originale si legge, entra quello.
Se manca, entra la traduzione italiana, e se manca l'italiana entra l'inglese.
La scansione senza testo resta il link alla scheda.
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
CATALOG = VAULT / "Papi" / "catalog.json"
SITEMAP = "a_1003_Bibliothecae_Partes_seu_'Site_Map'.html"
UA = {"User-Agent": "Mozilla/5.0 (theology-vault; educational)"}
ORIG = ("GM", "GR", "LT", "LA", "SY", "HE", "CP")
TRANS = ("IT", "EN")
# Leone XIII e i successori sono già nel vault, dal catalogo di vatican.va.
SKIP_START = 1878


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
        print("  fail", url[-90:], type(e).__name__)
        return None


def slug(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")[:80] or "opera"


def folder_name(href: str) -> str:
    name = href.split("-_", 1)[-1]
    name = re.sub(r"\.html$", "", name)
    name = name.replace(",", "").replace(" ", "_").replace("(", "").replace(")", "")
    return name[:80]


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
    tags = "\n".join(f"  - {t}" for t in meta.get("tags") or ["papi"])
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


def authors_from_sitemap() -> list[dict]:
    raw = get(urllib.parse.urljoin(BASE, SITEMAP))
    if not raw:
        return []
    text = raw.decode("latin-1", "replace")
    found = []
    seen = set()
    for m in re.finditer(r'href="(01_01_(\d{4})-(\d{4})-_([^"]+)\.html)"', text):
        href, start, end, _name = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
        if href in seen or start >= SKIP_START or start > 1900:
            continue
        seen.add(href)
        found.append({
            "shelf": "papi",
            "kind": "papi",
            "name": href.split("-_", 1)[-1].replace(".html", "").replace("_", " ").replace(",", ""),
            "folder": folder_name(href),
            "page": urllib.parse.urljoin(BASE, href),
            "year": start,
        })
    for m in re.finditer(r'href="(01_10_\d{4}[^"]+\.html)"', text):
        href = m.group(1)
        if href in seen or "9999" in href:
            continue
        seen.add(href)
        year_m = re.search(r"01_10_(\d{4})", href)
        if not year_m:
            continue
        found.append({
            "shelf": "concili",
            "kind": "concili",
            "name": href.split("-_", 1)[-1].replace(".html", "").replace("_", " "),
            "folder": folder_name(href),
            "page": urllib.parse.urljoin(BASE, href),
            "year": int(year_m.group(1)),
        })
    for m in re.finditer(r'href="(01_20_\d{4}[^"]+\.html)"', text):
        href = m.group(1)
        if href in seen:
            continue
        seen.add(href)
        year_m = re.search(r"01_20_(\d{4})", href)
        if not year_m:
            continue
        found.append({
            "shelf": "sinodi",
            "kind": "concili",
            "name": href.split("-_", 1)[-1].replace(".html", "").replace("_", " "),
            "folder": folder_name(href),
            "page": urllib.parse.urljoin(BASE, href),
            "year": int(year_m.group(1)),
        })
    found.sort(key=lambda a: (a["shelf"], a["year"], a["name"]))
    return found


def main() -> None:
    authors = authors_from_sitemap()
    print("authors", len(authors), "papi", sum(1 for a in authors if a["shelf"] == "papi"),
          "concili", sum(1 for a in authors if a["shelf"] == "concili"),
          "sinodi", sum(1 for a in authors if a["shelf"] == "sinodi"))
    works = []
    for i, author in enumerate(authors, 1):
        raw = get(author["page"])
        if not raw:
            continue
        parser = LinkParser()
        parser.feed(raw.decode("latin-1", "replace"))
        by_work = defaultdict(list)
        for href, title in parser.links:
            if "04z/" not in href:
                continue
            m = re.search(r"__([A-Z]{2})(?:_[A-Z]{2})?\.(doc|docx|pdf)", href)
            if not m:
                continue
            lang, kind = m.group(1), m.group(2)
            work = slug(re.sub(r"\[[^\]]*\]", "", title) or href)
            by_work[work].append({
                "title": title or work,
                "lang": lang,
                "kind": kind,
                "page": urllib.parse.urljoin(author["page"], href),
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
        if i % 20 == 0:
            print("  indexed", i, "works", len(works))

    print("works", len(works), "readable-candidate", sum(1 for w in works if w["chosen"]))
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    CATALOG.write_text(
        json.dumps([{k: v for k, v in w.items() if k not in ("chosen", "scan")} for w in works], ensure_ascii=False),
        encoding="utf-8",
    )
    print("catalog salvato", CATALOG)
    tag = {"papi": "papi", "concili": "concili", "sinodi": "concili"}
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
        labels = [tag[w["shelf"]], w["shelf"]]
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
                "mode": "scansione", "page": scan["page"], "tags": labels,
            })
            continue
        if not chosen:
            w["mode"] = "manca-originale"
            w["chars"] = 0
            w["page"] = w["author_page"]
            body = (
                f"{w['author']}, {w['title']}. "
                f"Sul sito questa opera è segnata in {', '.join(w['langs']) or 'una lingua non segnata'}.\n\n"
                f"Scheda: {w['author_page']}"
            )
            write_atom(w["folder"], w["work"], w["title"], body, {
                "author": w["author"], "shelf": w["shelf"], "lang": "nd",
                "mode": "manca-originale", "page": w["author_page"], "tags": labels,
            })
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
        text = extract_doc(data, "." + chosen["kind"])
        w["chars"] = len(text)
        w["page"] = chosen["page"]
        w["lang"] = chosen["lang"]
        if len(text) > 400 and "\x00" not in text[:200]:
            w["mode"] = "testo"
            body = text
        else:
            w["mode"] = "scansione"
            body = (
                f"{w['author']}, {w['title']}. Lingua sul sito: {chosen['lang']}. "
                f"Il file non ha dato un testo leggibile.\n\n"
                f"La scheda, da linkare, è questa: {chosen['page']}"
            )
        write_atom(w["folder"], w["work"], w["title"], body, {
            "author": w["author"], "shelf": w["shelf"], "lang": chosen["lang"].lower(),
            "mode": w["mode"], "page": chosen["page"], "tags": labels,
        })
        done += 1
        if done % 20 == 0:
            print("  written", done)

    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    public = [{k: v for k, v in w.items() if k not in ("chosen", "scan")} for w in works]
    CATALOG.write_text(json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
    print("catalog", len(public), "downloaded", done)


if __name__ == "__main__":
    main()
