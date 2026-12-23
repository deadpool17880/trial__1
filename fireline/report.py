"""``make results``: write RESULTS.md from the JSON reports, so numbers cannot drift."""

from pathlib import Path

from .api.data import read, summary

LIMITS = [
    "All supplied data is synthetic, so nothing here is validated against a real fire.",
    "The closing phase does not contain this fire: zero contained runs in both cases.",
    "In the stress case the margin over the naive plan is not significant: the 95% CI of the gap includes zero (see below).",
    "BLIND01 and BLIND02 have no truth, so they are predicted but not scored.",
    "Blackout intervals are bootstrap over held-out cells; the filter-seed spread is a range, not an interval.",
    "The dispatch probe spans a few seeds and two held-out CAL01 steps, not a full season.",
]


def table(head: list[str], rows: list[list]) -> list[str]:
    """A Markdown table."""
    lines = [head, ["---"] * len(head), *rows]
    return ["| " + " | ".join(map(str, r)) + " |" for r in lines] + [""]


def main() -> None:
    """Build the file."""
    s, bench = summary(), read("benchmark")
    out = ["# Results", "",
           f"`make bench SEED=42`: {len(bench['seeds'])} seeds, hectares, "
           f"{bench['budget_hours']:.0f} crew-hour budget. Every strategy sees the same "
           "seed, terrain, ignition and weather shift. `held` is the number of seeds where "
           "the fire was contained, `closed` the median containment time, `ring` the share "
           "of the containment ring that was lined at the end.", ""]
    for case, rows in s["table"].items():
        out += [f"## {case}", ""] + table(
            ["plan", "mean", "median", "p10", "p90", "held", "closed", "crew h",
             "travel km", "line m", "refills"], rows)
        out += [f"Ours minus {k}: {t['mean_diff_ha']:.0f} ha, 95% CI {t['ci95'][0]:.0f} to "
                f"{t['ci95'][1]:.0f}, paired sign-flip p={t['p_value']:.2g}, "
                f"dz={t['cohen_dz']:.2f}, {t['seeds_ours_better']}/{len(bench['seeds'])} "
                "seeds better." for k, t in s["tests"][case].items()]
        ci = {name: v["burned_ha_ci95"] for name, v in bench["cases"][case]["strategies"].items()}
        out += [f"Seed-level 95% CI of mean burned ha over {len(bench['seeds'])} seeds: "
                + ", ".join(f"{n} {lo:.0f} to {hi:.0f}" for n, (lo, hi) in ci.items()) + ".", ""]
    ours = bench["cases"]["standard"]["strategies"]["ours"]
    out += [
        "## Resources and travel",
        "",
        "`data/raw/core_reference/resources.csv` is the only source for crew type, base, "
        "hub, road and off-road speed, capacity, cooldown and refill time. "
        "`fireline.control.crews.validate_resources` rejects a bad sheet.",
        "",
        f"Standard case, ours: {ours['units_used']:.0f} of 6 units used, "
        f"{ours['travel_m'] / 1000:.1f} km driven, {ours['line_m']:.0f} m of line cut, "
        f"{ours['refills']:.1f} hub refills per run, "
        f"{ours['ha_saved_per_100m_firebreak']:.1f} ha saved per 100 m of firebreak, "
        f"{ours['priority_cells_saved']:.1f} priority cells saved against no action.",
        "",
        "A step costs road speed on a road cell and off-road speed elsewhere, times up to "
        "1.5 on a steep uphill ghat step. Every crew uses one unit of its load per cell "
        "of line, so no crew suppresses without limit. Aerial crews drive to their hub "
        "when empty and refill. Hand and dozer crews, whose sheet refill time is zero, "
        "refill on the line and then rest for their cooldown.",
        "",
        "## Closing phase: why the fire is still not contained",
        "",
        "The planner freezes a square ring two cells past the nearest crew's arrival, "
        "gives each unit a fixed arc of that ring, and prefers cells that join a barrier, "
        "a road or line already cut. Containment keeps the standard meaning: no burning "
        "cell can reach open ground without crossing control line, water or a non-burnable "
        "barrier.",
        "",
        f"The crews cut about {ours['line_m'] / 100:.0f} cells of line in the 6 hours. A ring "
        "at radius 12 needs 96. The fire reaches radius `r` after about `2r` steps, and a "
        "ring of that size takes about `9 + 4r` steps, because the crews spend about 9 "
        "steps driving out and average about 2 cells of line per step. `9 + 4r` is never "
        "below `2r`, so the ring is never finished before the fire arrives.",
        "",
        "What would change it, largest effect first:",
        "- More units, or units staged near the fire.",
        "- Aerial units that lay retardant line instead of water, which expires after 6 steps.",
        "",
        "Both change the supplied resources, so neither is in the benchmark.",
        "",
    ]
    b = s["blackout"]
    for title, block in (("Blackout, CAL01 steps 54 and 66 held out", b["cal01_held_out"]),
                         ("Blackout, SIMULATED sectors", b["simulated_sectors"]["scores"])):
        for horizon, models in block.items():
            out += [f"## {title}, {horizon}", "", "`make blackout SEED=42 LAG=20`", ""] + table(
                ["model", "Brier", "Brier 95% CI", "log loss", "PR-AUC", "WUI false alarm"],
                [[n, f"{v['brier']:.4f}",
                  f"{v['brier_ci95'][0]:.4f} to {v['brier_ci95'][1]:.4f}",
                  f"{v['log_loss']:.4f}", f"{v['pr_auc']:.3f}",
                  f"{v['wui_false_alarm_rate']:.3f}"] for n, v in models.items()])
    out += ["## Spread model, held-out regimes (60 min)", "", "`make train SEED=42`", ""]
    out += table(["regime", "AUC", "AUC 95% CI", "Brier", "distance-only Brier",
                  "AUC gain 95% CI", "Brier gain 95% CI"],
                 [[n, f"{r['60min']['auc']:.3f}",
                   f"{r['ci95_60min']['auc_ci95'][0]:.3f} to {r['ci95_60min']['auc_ci95'][1]:.3f}",
                   f"{r['60min']['brier']:.4f}", f"{r['distance_only_60min']['brier']:.4f}",
                   f"{r['ci95_60min']['auc_gain_ci95'][0]:.3f} to "
                   f"{r['ci95_60min']['auc_gain_ci95'][1]:.3f}",
                   f"{r['ci95_60min']['brier_gain_ci95'][0]:.4f} to "
                   f"{r['ci95_60min']['brier_gain_ci95'][1]:.4f}"]
                  for n, r in s["model"].items() if n != "train"])
    out += ["Intervals are percentile bootstrap over held-out cells, 1000 draws, "
            "paired against the distance-only model. An AUC gain interval above zero "
            "means the rank gain is not noise.", ""]
    out += ["## Limits", ""] + [f"- {line}" for line in LIMITS]
    Path("RESULTS.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
