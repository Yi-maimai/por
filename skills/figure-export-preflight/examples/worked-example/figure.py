"""Minimal case figure: a bar chart with a title and two series."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def make_figure():
    fig, ax = plt.subplots(figsize=(85 / 25.4, 60 / 25.4))
    labels = ["control", "treated"]
    values = [10.2, 12.4]
    ax.bar(labels, values, color=["#0072B2", "#E69F00"], edgecolor="#222222", linewidth=0.8)
    ax.set_ylabel("Response (mg/L)", fontsize=8)
    ax.set_title("Treatment effect", fontsize=9)
    ax.tick_params(labelsize=7)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    fig.tight_layout()
    return fig
