"""Score the direct product search for every question of the measurement set (no filters, top 4 like the chat).

Writes search-scores.json next to the questions; the threshold table is computed by threshold_table.py.
"""
import json
import pathlib
import sys
import urllib.parse
import urllib.request

base = sys.argv[1] if len(sys.argv) > 1 else "http://shoplab.localtest.me:8080"
folder = pathlib.Path(sys.argv[2])
rows = [json.loads(line) for line in (folder / "product-questions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
out = {}
for row in rows:
    url = f"{base}/api/knowledge/products/search?query={urllib.parse.quote(row['question'])}&limit=4"
    with urllib.request.urlopen(url, timeout=120) as response:
        results = json.load(response)["results"]
    out[row["id"]] = [{"score": r["score"], "category": r["categoryEn"], "stock": r["stock"]} for r in results]
(folder / "search-scores.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
print(len(out), "preguntas puntuadas")
