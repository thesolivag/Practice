"""Compare a preselected liquidity exit with a fixed 3R fallback."""
import argparse
from collections import Counter
from pathlib import Path

from .kk_full_replay import dump, read


FIXED = "fixed_3r"
LOCAL = "local_liquidity"
RESOLVED = {"WIN", "LOSS"}


def choose_exit(row):
    """Choose from approval-time evidence only, before reading either result."""
    local = row["local_evidence"]
    if local["price"] is not None:
        return LOCAL, local["source"]
    return FIXED, "no qualifying local target at approval"


def compare(source, out):
    rows = read(source)
    fills = []
    for row in rows:
        if row["common_fill"]["status"] != "FILLED":
            continue
        arm, reason = choose_exit(row)
        fixed = row["exits"][FIXED]
        selected = row["exits"][arm]
        fills.append({"order": row["order"], "fill": row["common_fill"],
                      "selection": arm, "selection_reason": reason,
                      "liquidity_evidence": row["local_evidence"],
                      "fixed_3r": fixed, "selected_exit": selected})
    if not fills:
        raise ValueError("No common fills in expanded replay")
    paired = [row for row in fills if row["fixed_3r"]["status"] in RESOLVED
              and row["selected_exit"]["status"] in RESOLVED]
    changes = [row for row in fills if row["selected_exit"]["target"] != row["fixed_3r"]["target"]]
    summary = {
        "orders": len(rows), "common_fills": len(fills),
        "selected": dict(Counter(row["selection"] for row in fills)),
        "changed_targets": len(changes),
        "paired_resolved_changed_targets": sum(row in paired for row in changes),
        "selected_outcomes": dict(Counter(row["selected_exit"]["status"] for row in fills)),
        "fixed_outcomes": dict(Counter(row["fixed_3r"]["status"] for row in fills)),
        "paired_resolved": len(paired),
        "paired_fixed_gross_r": sum(row["fixed_3r"]["r"] for row in paired),
        "paired_selected_gross_r": sum(row["selected_exit"]["r"] for row in paired),
        "assumptions": (
            "Reuse the expanded replay's orders, fills and M1 evidence. Select an unswept H4/D swing "
            "meeting the frozen minimum R and inside the story boundary at approval, otherwise fixed "
            "3R. If an approved liquidity target is swept before fill, its result stays unavailable. "
            "No substitution after seeing the outcome. Gross R excludes costs."
        ),
    }
    dump(out / "summary.json", summary)
    dump(out / "selection-evidence.json", fills)
    print(summary, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("expanded/evidence.json"))
    parser.add_argument("--out", type=Path, default=Path("target-policy"))
    args = parser.parse_args()
    compare(args.source, args.out)
