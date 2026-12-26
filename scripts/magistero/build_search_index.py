#!/usr/bin/env python3
"""Parole dei documenti dal 1930 -> data/magistero_search.json.gz.

Il file è gitignored. Lo legge inject-atom-search al build.
Il testo continuo non entra nella pagina: sta solo in questo indice.
"""

import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VAULT = ROOT.parent / "VaultTheology"
CATALOG = VAULT / "Magistero" / "catalog.json"
OUT = ROOT / "data" / "magistero_search.json.gz"


def main() -> None:
    docs = json.loads(CATALOG.read_text(encoding="utf-8"))
    atoms = {}
    for d in docs:
        if d.get("mode") != "link":
            continue
        path = VAULT / "Magistero" / "_search" / f"{d['pope_folder']}__{d['slug']}.txt"
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        frag = f"testi/{d['pope_folder'].lower()}/atomized/{d['slug']}#001"
        atoms[frag] = {
            "title": d["title"],
            "work": d["pope"],
            "text": text,
            "tags": d.get("concepts") or [],
        }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes(gzip.compress(json.dumps(atoms, ensure_ascii=False).encode("utf-8")))
    print(f"magistero search entries {len(atoms)} -> {OUT}")


if __name__ == "__main__":
    main()
