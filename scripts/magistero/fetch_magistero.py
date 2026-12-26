#!/usr/bin/env python3
"""Catalogo del magistero da vatican.va.

Prima del 1930-01-01: testo latino nel vault, pagina da leggere.
Dal 1930-01-01: la pagina pubblica ha solo il link alla scheda precisa.
Le parole stanno in Magistero/_search (vault privato, non una pagina).
I concetti stanno negli aggregatori del Knowledge Graph.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VAULT = ROOT.parent / "VaultTheology"
MAG = VAULT / "Magistero"
AUTHORS = VAULT / "Authors"
KG = VAULT / "Knowledge Graph" / "Concepts"
CATALOG = MAG / "catalog.json"

POPES = [
    ("leo-xiii", "Leone XIII", "1903-07-20"),
    ("pius-x", "Pio X", "1914-08-20"),
    ("benedict-xv", "Benedetto XV", "1922-01-22"),
    ("pius-xi", "Pio XI", "1939-02-10"),
    ("pius-xii", "Pio XII", "1958-10-09"),
    ("john-xxiii", "Giovanni XXIII", "1963-06-03"),
    ("paul-vi", "Paolo VI", "1978-08-06"),
    ("john-paul-i", "Giovanni Paolo I", "1978-09-28"),
    ("john-paul-ii", "Giovanni Paolo II", "2005-04-02"),
    ("benedict-xvi", "Benedetto XVI", "2013-02-28"),
    ("francesco", "Francesco", "2025-04-21"),
    ("leo-xiv", "Leone XIV", "2099-01-01"),
]
KINDS = ("encyclicals", "apost_constitutions", "motu_proprio", "bulls")
KIND_IT = {
    "encyclicals": "enciclica",
    "apost_constitutions": "costituzione apostolica",
    "motu_proprio": "motu proprio",
    "bulls": "bolla",
}
CUTOFF = "1930-01-01"
UA = {"User-Agent": "Mozilla/5.0 (theology-vault; +https://github.com/gborghi/raccolta-teologia)"}

CONCEPTS = [
    ("chiesa", "Chiesa", ("ecclesia", "chiesa", "church")),
    ("magistero", "Magistero", ("magisteri", "magistero")),
    ("scrittura", "Scrittura", ("scriptur", "biblia", "evangel", "vangelo")),
    ("grazia", "Grazia", ("gratia", "grazia")),
    ("sacramenti", "Sacramenti", ("sacrament",)),
    ("eucaristia", "Eucaristia", ("eucharist", "eucarist")),
    ("matrimonio", "Matrimonio", ("matrimon", "connubi", "coniug")),
    ("sacerdozio", "Sacerdozio", ("sacerdot", "presbyter")),
    ("modernismo", "Modernismo", ("modernism",)),
    ("stato", "Stato", ("civitat", "res publica", "reipublic")),
    ("lavoro", "Lavoro", ("operari", "operaio", "laborem")),
    ("famiglia", "Famiglia", ("familia", "famigli")),
    ("maria", "Maria", ("maria", "virgin")),
    ("cristo", "Cristo", ("christ", "cristo", "iesu", "jesu")),
    ("missioni", "Missioni", ("mission",)),
    ("liturgia", "Liturgia", ("liturg",)),
    ("fede", "Fede", ("fides", "fede")),
    ("morale", "Morale", ("moral",)),
    ("educazione", "Educazione", ("educat", "iuventut")),
    ("pace", "Pace", ("pace", "pacem", "pax ")),
]


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self._href = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href and "/documents/" in href:
                self._href = href
                self._text = []

    def handle_data(self, data):
        if self._href:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self._skip = 0
        self._rich = 0
        self._div_rich = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "footer"):
            self._skip += 1
            return
        if self._skip:
            return
        if tag == "div":
            cls = dict(attrs).get("class") or ""
            opened = "vaticanrichtext" in cls
            self._div_rich.append(opened)
            if opened:
                self._rich += 1
        if self._rich and tag in ("p", "h1", "h2", "h3", "br", "li"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "footer") and self._skip:
            self._skip -= 1
            return
        if tag == "div" and self._div_rich:
            if self._div_rich.pop() and self._rich:
                self._rich -= 1

    def handle_data(self, data):
        if self._skip or not self._rich:
            return
        text = data.strip()
        if text:
            self.parts.append(text + " ")


def get(url: str) -> str | None:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            raw = r.read()
            charset = "utf-8"
            ctype = r.headers.get("content-type", "")
            m = re.search(r"charset=([\w-]+)", ctype, re.I)
            if m:
                charset = m.group(1)
            return raw.decode(charset, "replace")
    except urllib.error.HTTPError:
        return None
    except Exception as e:
        print("  fetch fail", url, type(e).__name__)
        return None


def abs_url(href: str) -> str:
    if href.startswith("http"):
        return href.split("#")[0]
    return "https://www.vatican.va" + href.split("#")[0]


def parse_date(url: str, title: str) -> str | None:
    m = re.search(r"_(\d{8})_", url)
    if m:
        raw = m.group(1)
        year = int(raw[:4])
        if 1800 <= year <= 2100:
            return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
        # DDMMYYYY
        year = int(raw[4:])
        if 1800 <= year <= 2100:
            return f"{raw[4:]}-{raw[2:4]}-{raw[:2]}"
    months = {
        "ianuarii": 1, "gennaio": 1, "january": 1,
        "februarii": 2, "febbraio": 2, "february": 2,
        "martii": 3, "marzo": 3, "march": 3,
        "aprilis": 4, "aprile": 4, "april": 4,
        "maii": 5, "maggio": 5, "may": 5,
        "iunii": 6, "giugno": 6, "june": 6,
        "iulii": 7, "luglio": 7, "july": 7,
        "augusti": 8, "agosto": 8, "august": 8,
        "septembris": 9, "settembre": 9, "september": 9,
        "octobris": 10, "ottobre": 10, "october": 10,
        "novembris": 11, "novembre": 11, "november": 11,
        "decembris": 12, "dicembre": 12, "december": 12,
    }
    low = title.lower()
    for name, num in months.items():
        if name in low:
            dm = re.search(rf"(\d{{1,2}})\s+{name}[^\d]*(\d{{4}})", low)
            if not dm:
                dm = re.search(rf"{name}[^\d]*(\d{{1,2}})[^\d]*(\d{{4}})", low)
            if dm:
                day, year = int(dm.group(1)), int(dm.group(2))
                if day > 31:
                    day, year = int(dm.group(2)), day
                return f"{year:04d}-{num:02d}-{day:02d}"
    y = re.search(r"(18|19|20)\d{2}", title)
    return None if not y else f"{y.group(0)}-01-01"


def slug_of(url: str) -> str:
    name = url.rstrip("/").split("/")[-1]
    name = re.sub(r"\.html$", "", name)
    name = re.sub(r"^hf_[a-z0-9-]+_(enc|apc|motu|bull)_(\d{8})_", "", name)
    name = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    return name[:80] or "documento"


def extract_text(html: str) -> str:
    p = TextParser()
    p.feed(html)
    text = "".join(p.parts)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


def concepts_for(title: str, text: str) -> list[str]:
    blob = (title + "\n" + text).lower()
    found = []
    common = {"chiesa", "cristo", "scrittura", "fede", "grazia", "sacerdozio", "stato", "maria"}
    for cid, _label, stems in CONCEPTS:
        n = sum(blob.count(s) for s in stems)
        need = 6 if cid in common else 2
        if cid in title.lower() or n >= need:
            found.append(cid)
    return found[:8]


def write_atom(pope_folder: str, slug: str, title: str, body: str, meta: dict) -> None:
    folder = AUTHORS / pope_folder / "Atomized" / slug
    folder.mkdir(parents=True, exist_ok=True)
    fm = [
        "---",
        f'title: "{title.replace(chr(34), "")}"',
        f"pope: \"{meta['pope']}\"",
        f"kind: {meta['kind']}",
        f"date: {meta['date'] or ''}",
        f"lang: {meta['lang']}",
        f"mode: {meta['mode']}",
        f"source: {meta['url']}",
        "tags:",
    ]
    for c in meta["concepts"]:
        fm.append(f"  - {c}")
    fm.append("---")
    (folder / "001.md").write_text("\n".join(fm) + "\n\n" + body.strip() + "\n", encoding="utf-8")


def main() -> None:
    MAG.mkdir(parents=True, exist_ok=True)
    (MAG / "_search").mkdir(exist_ok=True)
    docs = []
    seen = set()
    for slug, pope, reign_end in POPES:
        for kind in KINDS:
            index_html = None
            index_url = None
            for lang in ("la", "it", "en"):
                url = f"https://www.vatican.va/content/{slug}/{lang}/{kind}.index.html"
                html = get(url)
                time.sleep(0.15)
                if html and "/documents/" in html:
                    index_html, index_url = html, url
                    break
            if not index_html:
                print("no index", slug, kind)
                continue
            parser = LinkParser()
            parser.feed(index_html)
            print(slug, kind, len(parser.links))
            for href, title in parser.links:
                url = abs_url(href)
                if url in seen or "/documents/" not in url:
                    continue
                if "/content/" not in url or f"/content/{slug}/" not in url:
                    continue
                seen.add(url)
                date = parse_date(url, title)
                pre = date < CUTOFF if date else reign_end < CUTOFF
                docs.append({
                    "pope_slug": slug,
                    "pope": pope,
                    "pope_folder": pope.replace(" ", "_"),
                    "kind": kind,
                    "kind_it": KIND_IT[kind],
                    "title": title or slug_of(url),
                    "url": url,
                    "date": date,
                    "pre1930": pre,
                    "index": index_url,
                    "slug": slug_of(url),
                })

    # Una scheda per documento. Si tiene il latino, se c'è.
    rank = {"la": 0, "it": 1, "en": 2}
    best = {}
    for d in docs:
        key = (d["pope_slug"], d["kind"], d["slug"])
        lang = "la" if "/la/" in d["url"] else (d["url"].split("/content/")[1].split("/")[1] if "/content/" in d["url"] else "zz")
        d["_langrank"] = rank.get(lang, 9)
        old = best.get(key)
        if old is None or d["_langrank"] < old["_langrank"]:
            best[key] = d
    docs = list(best.values())
    print("unique", len(docs), "pre", sum(1 for d in docs if d["pre1930"]))

    print("catalog", len(docs), "pre", sum(1 for d in docs if d["pre1930"]))

    def fetch_one(d: dict) -> dict:
        parts = d["url"].split("/content/")
        lang = "la" if "/la/" in d["url"] else (parts[1].split("/")[1] if len(parts) > 1 and "/" in parts[1] else "la")
        latin = re.sub(r"/content/([^/]+)/[a-z]{2}/", r"/content/\1/la/", d["url"])
        if d["pre1930"]:
            html = get(latin) or get(d["url"])
            used = latin if html else d["url"]
        else:
            html = get(d["url"]) or get(latin)
            used = d["url"]
        text = extract_text(html) if html else ""
        d["lang"] = "la" if "/la/" in used else lang
        if d["pre1930"] and html:
            d["url"] = used
        d["chars"] = len(text)
        d["slug"] = slug_of(d["url"])
        cons = concepts_for(d["title"], text)
        d["concepts"] = cons
        if d["pre1930"] and len(text) > 400:
            body = text
            d["mode"] = "testo"
        else:
            d["mode"] = "link"
            if d["pre1930"]:
                d["note"] = "testo non estratto"
            conc = ", ".join(f"[[{c}]]" for c in cons) or "nessun concetto ancora"
            when = d["date"] or "data non letta nell'url"
            body = (
                f"{d['pope']}, {d['kind_it']}, {when}.\n\n"
                f"Il testo si legge sulla scheda della Santa Sede: {d['url']}\n\n"
                f"Concetti: {conc}."
            )
            if text:
                search = MAG / "_search" / f"{d['pope_folder']}__{d['slug']}.txt"
                search.write_text(text, encoding="utf-8")
                d["search"] = str(search.relative_to(VAULT))
        write_atom(d["pope_folder"], d["slug"], d["title"], body, {
            "pope": d["pope"],
            "kind": d["kind"],
            "date": d["date"],
            "lang": d["lang"],
            "mode": d["mode"],
            "url": d["url"],
            "concepts": cons,
        })
        return d

    from concurrent.futures import ThreadPoolExecutor, as_completed
    done = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(fetch_one, d) for d in docs]
        for fut in as_completed(futs):
            fut.result()
            done += 1
            if done % 50 == 0:
                print("  written", done, "/", len(docs))
    print("  written", done, "/", len(docs))

    # aggregators
    by_c: dict[str, list[dict]] = {c[0]: [] for c in CONCEPTS}
    for d in docs:
        for c in d.get("concepts") or []:
            by_c.setdefault(c, []).append(d)
    KG.mkdir(parents=True, exist_ok=True)
    labels = {c[0]: c[1] for c in CONCEPTS}
    for cid, items in by_c.items():
        if not items:
            continue
        lines = [
            "---",
            f"title: {labels.get(cid, cid)}",
            "kind: aggregator",
            f"tags:\n  - {cid}",
            "---",
            "",
            f"# {labels.get(cid, cid)}",
            "",
            f"I documenti del magistero in cui compare questo concetto. Un documento datato dal 1930 ha il link alla scheda su vatican.va. Il testo intero sta solo se la data è anteriore al 1930.",
            "",
        ]
        for d in sorted(items, key=lambda x: x.get("date") or ""):
            lines.append(
                f"- [[{d['slug']}|{d['title']}]] ({d['pope']}, {d.get('date') or 's.d.'}). {d['url']}"
            )
        (KG / f"{cid}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    public = []
    for d in docs:
        public.append({k: v for k, v in d.items() if k not in ("search", "_langrank")})
    CATALOG.write_text(json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
    site_catalog = ROOT / "data" / "magistero_catalog.json"
    site_catalog.parent.mkdir(exist_ok=True)
    site_catalog.write_text(json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
    print("done", len(docs), "testo", sum(1 for d in docs if d.get("mode") == "testo"), "link", sum(1 for d in docs if d.get("mode") == "link"))


if __name__ == "__main__":
    main()
