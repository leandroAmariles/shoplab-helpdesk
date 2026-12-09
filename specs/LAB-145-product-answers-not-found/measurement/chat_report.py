"""Summarize a chat_sources.py output against the measurement set (LAB-145).

Run: python chat_report.py <chat-sources.json> [<chat-sources-before.json>]
Prints how many product questions got products of the expected category, the routing rate (of the questions whose
direct search scores at least the product threshold, how many received products, see search-scores.json), the origin of the
questions about things the shop does not sell and of the golden policy questions, and, given a baseline, the golden
questions whose origin changed.
"""
import collections
import json
import pathlib
import sys

folder = pathlib.Path(__file__).parent
rows = [json.loads(line) for line in (folder / "product-questions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
scores = json.loads((folder / "search-scores.json").read_text(encoding="utf-8"))
result = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
title = lambda category: category.replace("_", " ").capitalize()
product = [r for r in rows if r["kind"] == "product"]
PRODUCT_THRESHOLD = 0.45
searchable = [r for r in product if max(x["score"] for x in scores[r["id"]]) >= PRODUCT_THRESHOLD]
expected = [r for r in product if result[r["id"]]["origin"] == "product"
            and any(t in {title(c) for c in r["expected_categories"]} for t in result[r["id"]]["titles"])]
routed = [r for r in searchable if result[r["id"]]["origin"] in ("product", "mixed")]
print(f"productos: con la categoría esperada {len(expected)}/{len(product)}; "
      f"enrutadas a producto {len(routed)}/{len(searchable)} ({100 * len(routed) / len(searchable):.0f} %) "
      f"de las que superan el umbral {PRODUCT_THRESHOLD}")
print("  origen de las preguntas de producto:", dict(collections.Counter(result[r["id"]]["origin"] for r in product)))
print("  lo que no se vende:", dict(collections.Counter(result[r["id"]]["origin"] for r in rows if r["kind"] == "not_catalog")))
golden = [k for k in result if k.startswith("G")]
print("  golden de políticas:", dict(collections.Counter(result[k]["origin"] for k in golden)))
if len(sys.argv) > 2:
    before = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
    changed = [k for k in golden if before[k]["origin"] != result[k]["origin"]]
    to_product = [k for k in changed if result[k]["origin"] in ("product", "mixed") and before[k]["origin"] not in ("product", "mixed")]
    print(f"  golden que cambian de origen: {len(changed)} {changed}; de documentos a producto: {len(to_product)} {to_product}")
