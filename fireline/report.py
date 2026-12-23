"""``make results``: write RESULTS.md from the JSON reports, so numbers cannot drift."""

from pathlib import Path

from .api.data import read, summary


def table(head: list[str], rows: list[list]) -> list[str]:
    """A Markdown table."""
    lines = [head, ["---"] * len(head), *rows]
    return ["| " + " | ".join(map(str, r)) + " |" for r in lines] + [""]


def main() -> None:
    """Build the file."""
    s, bench = summary(), read("benchmark")
    out = ["# Results", "", f"`make bench SEED=42`: {len(bench['seeds'])} seeds, hectares, "
           f"{bench['budget_hours']:.0f} crew-hour budget.", ""]
    for case, rows in s["table"].items():
        out += [f"## {case}", ""] + table(
            ["plan", "mean", "median", "p10", "p90", "min", "max", "contained", "crew h"], rows)
        out += [f"Ours minus {k}: {t['mean_diff_ha']:.0f} ha, 95% CI {t['ci95'][0]:.0f} to "
                f"{t['ci95'][1]:.0f}, paired sign-flip p={t['p_value']:.2g}, "
                f"dz={t['cohen_dz']:.2f}." for k, t in s["tests"][case].items()] + [""]
    b = s["blackout"]
    for title, block in (("Blackout, CAL01 steps 54 and 66 held out", b["cal01_held_out"]),
                         ("Blackout, SIMULATED sectors", b["simulated_sectors"]["scores"])):
        for horizon, models in block.items():
            out += [f"## {title}, {horizon}", "", "`make blackout SEED=42 LAG=20`", ""] + table(
                ["model", "Brier", "log loss", "PR-AUC", "WUI false alarm"],
                [[n, f"{v['brier']:.4f}", f"{v['log_loss']:.4f}", f"{v['pr_auc']:.3f}",
                  f"{v['wui_false_alarm_rate']:.3f}"] for n, v in models.items()])
    out += ["## Spread model, held-out regimes (60 min)", "", "`make train SEED=42`", ""]
    out += table(["regime", "AUC", "Brier", "distance-only Brier"],
                 [[n, f"{r['60min']['auc']:.3f}", f"{r['60min']['brier']:.4f}",
                   f"{r['distance_only_60min']['brier']:.4f}"]
                  for n, r in s["model"].items() if n != "train"])
    out += ["Blackout and model scores are point estimates without confidence intervals."]
    Path("RESULTS.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
