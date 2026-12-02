"""Confusion matrix files attached to a run (LAB-119). Matplotlib object API: no pyplot state, no display."""

import json
from collections.abc import Sequence
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure


def write_confusion_matrix(
    matrix: Sequence[Sequence[int]],
    labels: Sequence[str],
    out_dir: Path,
    split: str,
) -> list[Path]:
    """Write confusion_matrix_<split>.png and .json (rows = real label, columns = predicted)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"confusion_matrix_{split}.json"
    payload = {"labels": list(labels), "matrix": [list(row) for row in matrix]}
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    figure = Figure(figsize=(6, 5), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots()
    image = axes.imshow(payload["matrix"], cmap="Blues")
    figure.colorbar(image, ax=axes)
    axes.set_xticks(range(len(labels)), labels=list(labels), rotation=45, ha="right")
    axes.set_yticks(range(len(labels)), labels=list(labels))
    axes.set_xlabel("Predicha")
    axes.set_ylabel("Real")
    axes.set_title(f"Matriz de confusión ({split})")
    highest = max((max(row) for row in payload["matrix"]), default=0)
    for row_index, row in enumerate(payload["matrix"]):
        for column_index, value in enumerate(row):
            color = "white" if value > highest / 2 else "black"
            axes.text(column_index, row_index, str(value), ha="center", va="center", color=color)

    png_path = out_dir / f"confusion_matrix_{split}.png"
    # No "Software" metadata: the file depends only on the matrix.
    figure.savefig(png_path, dpi=120, metadata={"Software": None})
    return [png_path, json_path]
