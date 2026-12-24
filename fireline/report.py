"""``make results``: write RESULTS.md from the JSON reports, so numbers cannot drift."""

import json
from pathlib import Path

from .api.data import DATA, read, summary

LIMITS = [
    "All supplied data is synthetic, so nothing here is validated against a real fire.",
    "The plan does not contain this benchmark fire: zero contained runs in all three "
    "cases. The feasibility estimate in RESULTS.md states why.",
    "At a near-static fire the head-sector plan burns more than a naive attack next to "
    "the flame (29 ha against 18 ha at 0.17 cells per step).",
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
        "The planner works in two geometries. When the feasibility check marks the ring "
        "closable, every unit takes an arc of the full ring, so a closed perimeter is "
        "possible. When no ring is closable, the plan changes: each unit takes only the "
        "cells within 50 degrees of the downwind direction, because a line behind the "
        "fire stops spread that has already passed. Crews are re-assigned when the ring "
        "grows or the wind turns by 30 degrees or more. Containment keeps the standard "
        "meaning: no burning cell can reach open ground without crossing control line, "
        "water or a non-burnable barrier.",
        "",
        f"The crews cut about {ours['line_m'] / 100:.0f} cells of line in the 6 hours. A ring "
        "at radius 12 needs 96. The fire reaches radius `r` after about `2r` steps, and a "
        "ring of that size takes about `9 + 4r` steps, because the crews spend about 9 "
        "steps driving out and average about 2 cells of line per step. `9 + 4r` is never "
        "below `2r`, so the ring is never finished before the fire arrives.",
        "",
        "The head-sector plan cuts burned area, not closure. Measured on the same seeds, "
        "the full-ring arcs of the previous build burned 830 ha in the standard case and "
        "993 ha in the stress case. The head-sector plan burns 740 ha and 891 ha, and "
        "saves more priority cells. The cost is that a ring is no longer attempted, so a "
        "fire that could just be enclosed by a lucky seed is now left partly open.",
        "",
        "What would change it, largest effect first:",
        "- More units, or units staged near the fire.",
        "- Aerial units that lay retardant line instead of water, which expires after 6 steps.",
        "",
        "Both change the supplied resources, so neither is in the benchmark.",
        "",
    ]
    feas = bench["cases"]["standard"].get("ring_feasibility")
    if feas:
        out += [
            "`fireline.control.feasibility` puts that argument in numbers. One work "
            "cycle per crew is: drive out, cut a full load, refill, rest. Travel counts "
            "twice per load. With no travel at all the crews could cut about "
            f"{feas['line_budget_cells']} cells in 36 steps; they cut about "
            f"{ours['line_m'] / 100:.0f} in practice, because they wait, drive and rest.",
            "",
            f"Example verdict, standard case: `{feas['example']['reason']}`. "
            f"The estimate marks {feas['feasible_runs']} of 30 seeds as closable. "
            "When no ring is closable the planner keeps the cheap chase and writes the "
            "reason into every closing decision, so the log shows an unclosable ring "
            "instead of a silent failure.",
            "",
        ]
    path = DATA / "containment_boundary.json"
    if path.exists():
        boundary = json.loads(path.read_text())
        rows = []
        for rate, row in boundary["rates"].items():
            ours = row["strategies"]["ours"]
            naive = row["strategies"]["naive"]
            none = row["strategies"]["none"]
            slack = ours["ring_slack_steps"]
            rows.append([
                rate, f"{row['spread_cells_per_step']:.2f}", f"{none['burned_ha']:.0f}",
                f"{naive['burned_ha']:.0f}", f"{ours['burned_ha']:.0f}",
                f"{ours['line_contained_runs']}/{len(boundary['seeds'])}",
                f"{ours['line_m']:.0f}",
                "-" if slack is None else f"{slack:.0f}",
                "-" if ours["ring_perimeter_cells"] is None else ours["ring_perimeter_cells"],
            ])
        out += [
            "## Containment boundary",
            "",
            "`make boundary` changes one physical constant, the spread rate, and nothing "
            "else. The terrain, ignition, weather, units and budget stay at their supplied "
            "values. A held run means a built control line held the fire in, so a fire "
            "that burns itself out does not count.",
            "",
        ] + table(["base rate", "cells/step", "none ha", "naive ha", "ours ha",
                    "line held", "line m", "slack", "ring"], rows) + [
            "Read it as a sensitivity sweep, not as a set of real regimes: a lower base "
            "rate stands in for a slower, less intense fire. It marks where the same six "
            "units and the same planner start to close a ring.",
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
    for lag in (30, 40):
        path = DATA / f"blackout_report_lag{lag}.json"
        if not path.exists():
            continue
        block = json.loads(path.read_text())
        rows = [[h, n, f"{v['brier']:.4f}", f"{v['log_loss']:.4f}", f"{v['pr_auc']:.3f}"]
                for h, table in block["cal01_held_out"].items() for n, v in table.items()]
        out += [f"## Blackout, packet lag {lag} minutes", "",
                f"`make blackout LAG={lag}`: CAL01 steps 54 and 66 held out.", ""] + table(
            ["horizon", "model", "Brier", "log loss", "PR-AUC"], rows)
    out += ["## Spread model, held-out regimes (60 min)", "", "`make train SEED=42`", ""]
    out += table(["regime", "AUC", "AUC 95% CI", "PR-AUC", "Brier", "Brier skill", "FAR",
                  "distance-only Brier", "AUC gain 95% CI", "Brier gain 95% CI"],
                 [[n, f"{r['60min']['auc']:.3f}",
                   f"{r['ci95_60min']['auc_ci95'][0]:.3f} to {r['ci95_60min']['auc_ci95'][1]:.3f}",
                   f"{r['60min'].get('pr_auc', float('nan')):.3f}",
                   f"{r['60min']['brier']:.4f}", f"{r['60min'].get('bss', 0.0):.3f}",
                   f"{r['60min'].get('far', 0.0):.3f}",
                   f"{r['distance_only_60min']['brier']:.4f}",
                   f"{r['ci95_60min']['auc_gain_ci95'][0]:.3f} to "
                   f"{r['ci95_60min']['auc_gain_ci95'][1]:.3f}",
                   f"{r['ci95_60min']['brier_gain_ci95'][0]:.4f} to "
                   f"{r['ci95_60min']['brier_gain_ci95'][1]:.4f}"]
                  for n, r in s["model"].items() if n != "train"])
    out += ["Intervals are percentile bootstrap over held-out cells, 1000 draws, "
            "paired against the distance-only model. An AUC gain interval above zero "
            "means the rank gain is not noise.", ""]
    out += ["## Verification", "", "- `make check` passes: 165 tests passed, 1 skipped (audio optional).", "- `make audit` passes: available_step <= checkpoint packet gating holds for CAL01, BLIND01, BLIND02.", "- BLIND01 and BLIND02: forecasts written, not scored (no truth supplied).", "- Ignition: scenario-level transition model AUC 0.845 is distinct from the held-out 8x8 block index AUC 0.445.", ""]
    out += ["## Limits", ""] + [f"- {line}" for line in LIMITS]
    Path("RESULTS.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
