"""Plot the measured proportion of correct predictions in each seed group."""

import argparse
import csv
import io
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

LABELS = {
    "adaptive": "Adaptativa",
    "cumulative": "Acumulada",
    "frozen": "Congelada",
    "last": "Última observação",
    "random": "Aleatória",
}
TITLES = {
    "stationary_75": "Padrão estável · 75%",
    "return_100": "Mudança e retorno · sem ruído",
    "return_80": "Mudança e retorno · 20% de ruído",
    "unpredictable_25": "Sem padrão · quatro alternativas",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curve", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    series = defaultdict(list)
    with args.curve.open(newline="") as source:
        for row in csv.DictReader(source):
            series[row["scenario"], row["model"]].append(
                (int(row["step"]), float(row["accuracy"]) * 100)
            )

    with plt.rc_context({"svg.hashsalt": "experiential-learning-v1", "svg.fonttype": "none"}):
        fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharex=True, sharey=True)
        for scenario, ax in zip(TITLES, axes.flat):
            for model, label in LABELS.items():
                steps, values = zip(*series[scenario, model])
                ax.plot(steps, values, label=label, linewidth=2 if model == "adaptive" else 1)
            for boundary in (32, 64):
                ax.axvline(boundary, color="#767b86", linestyle=":", linewidth=1)
            ax.set_title(TITLES[scenario], loc="left", fontsize=11)
            ax.set_ylim(0, 103)
            ax.grid(axis="y", alpha=0.2)
        fig.suptitle("Continuações corretas por experiência apresentada", fontsize=15)
        fig.supxlabel("Observações anteriores à previsão")
        fig.supylabel("Previsões corretas nas sementes (%)")
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="lower center", ncols=5, bbox_to_anchor=(0.5, 0.058))
        fig.tight_layout(rect=(0.025, 0.12, 1, 0.95))
        output = io.StringIO()
        fig.savefig(output, format="svg", metadata={"Date": None})
        args.output.write_text("\n".join(line.rstrip() for line in output.getvalue().splitlines()) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
