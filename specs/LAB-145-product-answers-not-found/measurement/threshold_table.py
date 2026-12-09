"""Threshold table of LAB-145: for each similarity threshold, how many product questions get a product of the expected
category and how many questions about things the shop does not sell get any product.

Run: python threshold_table.py   (reads product-questions.jsonl and search-scores.json from this folder)
"""
import json
import pathlib

folder = pathlib.Path(__file__).parent
rows = [json.loads(line) for line in (folder / "product-questions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
scores = json.loads((folder / "search-scores.json").read_text(encoding="utf-8"))
products = [r for r in rows if r["kind"] == "product"]
others = [r for r in rows if r["kind"] == "not_catalog"]

print(f"{'umbral':>6} {'con producto':>13} {'categoria esperada':>19} {'falsos positivos (no se vende)':>31}")
for threshold in (0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65):
    kept = {r["id"]: [x for x in scores[r["id"]] if x["score"] >= threshold] for r in rows}
    with_product = sum(bool(kept[r["id"]]) for r in products)
    expected = sum(any(x["category"] in r["expected_categories"] for x in kept[r["id"]]) for r in products)
    false_positive = sum(bool(kept[r["id"]]) for r in others)
    print(f"{threshold:6.2f} {with_product:>7}/{len(products)} {expected:>13}/{len(products)} {false_positive:>25}/{len(others)}")

print("\nMejor puntuación de las preguntas de producto (orden ascendente):")
best = sorted((max((x["score"] for x in scores[r["id"]]), default=0.0), r["id"], r["question"]) for r in products)
for score, qid, question in best[:12]:
    print(f"  {score:.3f} {qid} {question}")
print("\nMejor puntuación de las que la tienda no vende:")
for r in sorted(others, key=lambda r: -max(x["score"] for x in scores[r["id"]])):
    top = max(scores[r["id"]], key=lambda x: x["score"])
    print(f"  {top['score']:.3f} {r['question']} -> {top['category']}")
