"""Reproduce the article's contact counts from the accompanying event tables."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent
GROUPS = ("future", "short", "level", "plus", "minus", "phase")


def read(name):
    with (ROOT / "data" / (name + ".csv")).open(encoding="utf-8", newline="") as src:
        return [{k: (v == "True" if v in ("True", "False") else v) for k, v in row.items()}
                for row in csv.DictReader(src)]


def second(row):
    return max(float(row[side + "_seat_t"] or "inf") for side in ("left", "right"))


def phases(rows):
    hits = [r for r in rows if r["rail_hit"]]
    late = sum(float(r["rail_t"]) > second(r) for r in hits)
    return len(hits) - late, late


def admission(rows):
    assert len({r["scenario_id"] for r in rows}) == 1024
    groups = {g: [r for r in rows if r["suite"] == g] for g in GROUPS}
    starts = [r for r in rows if r["start_t"]]
    assert len(starts) == 759
    chosen = {}
    for method in ("B", "U"):
        def rank(part):
            return sorted((r for r in part if r["start_t"]),
                          key=lambda r: (float(r["risk_" + method]), r["scenario_id"]))
        keep = []
        for part in groups.values():
            order = rank(part)
            keep.extend(order[:len(order) * 80 // 100])
        assert len(keep) == 604
        chosen[method] = {r["scenario_id"] for r in keep}
        pooled = rank(starts)[:len(keep)]
        print(method, "matched (early, late):", phases(keep), "pooled:", phases(pooled))
    assert len(chosen["B"] & chosen["U"]) == 530
    return groups


def pairs(rows, suite):
    table = defaultdict(dict)
    for row in rows:
        key = row["version"].split("-")[-1]
        if key in ("main1", "main2"):
            key = "main"
        if key == suite:
            sub = table[row["label"]]
            assert row["method"] not in sub
            sub[row["method"]] = row
    for sub in table.values():
        assert {"Q", "T"} <= sub.keys()
        assert len({(r["start_t"], r["prefix"]) for r in sub.values()}) == 1
        for r in sub.values():
            assert r["clean"] == (r["valid"] and r["passed"] and r["success"] and not r["rail_hit"])
    return list(table.values())


def totals(rows):
    return (len(rows), phases(rows), sum(r["success"] for r in rows),
            sum(r["clean"] for r in rows))


def descent(data):
    for suite in ("main", "isaac", "fine", "soft", "hard"):
        groups = pairs(data, suite)
        if suite == "main":
            assert len(groups) == 256
        for geo in ("G4", "G0"):
            sample = [g for g in groups if g["Q"]["geometry"] == geo and g["Q"]["start_t"]]
            if sample:
                print(suite, geo, {m: totals([g[m] for g in sample]) for m in "QT"})
    high = [g for g in pairs(data, "main") if g["Q"]["geometry"] == "G4"]
    started = [g for g in high if g["Q"]["start_t"]]
    assert len(started) == 138
    for m, target in (("Q", (138, (77, 1), 39, 21)), ("T", (138, (77, 10), 56, 24))):
        assert totals([g[m] for g in started]) == target
        assert all(float(g[m]["saturation_s"]) == 0. for g in started)
    print("first 8 blocks:", {m: totals([g[m] for g in started if int(g[m]["block"]) < 8])
                               for m in "QT"})
    print("first 16 blocks:", {m: totals([g[m] for g in started if "D" in g]) for m in "QTD"})
    for key in ("clean", "rail_hit", "success", "passed"):
        delta = [int(g["T"][key]) - int(g["Q"][key]) for g in started]
        print(key, "T only / Q only:", delta.count(1), delta.count(-1))
    v = [1000 * (float(g["T"]["approach"]) - float(g["Q"]["approach"])) for g in started]
    print("slower:", sum(x < 0 for x in v), "median paired difference (mm/s):", round(median(v), 2))
    for m in "QT":
        rows = [g[m] for g in started]
        margin = [float(r["deadline_s"]) - float(r["transfer_t"]) - 1 for r in rows]
        print(m, "remaining (ms):", round(1000 * median(margin)), "under 200 ms:", sum(x < .2 - 1e-9 for x in margin))
        print(m, "clean by 0.8 / 1.0 / 1.2 s hold:",
              [sum(r["valid"] and r["passed"] and not r["rail_hit"] and r[k] for r in rows)
               for k in ("brief", "success", "long")])
    extra = [g["T"] for g in started if g["T"]["rail_hit"] and not g["Q"]["rail_hit"]]
    assert len(extra) == 9
    for r in extra:
        print(r["label"], "rail / loading relative to second reaction (ms):",
              [round(1000 * (float(r[k]) - second(r))) for k in ("rail_t", "transfer_t")])
    return high, extra


def intervals(groups, high):
    import numpy as np
    # Resample states before eligibility filtering. Keep the four paired variants together.
    rng = np.random.default_rng(82711)
    diff = np.zeros(5000)
    total = np.zeros(5000)
    for strata in (("future",), GROUPS[1:5], ("phase",)):
        n = len(groups[strata[0]])
        counts = rng.multinomial(n, np.full(n, 1/n), size=5000)
        for group in strata:
            rows = groups[group]
            if len(strata) == 4:
                assert [int(r["block"]) for r in rows] == list(range(n))
            for method in ("U", "B"):
                order = sorted((i for i, r in enumerate(rows) if r["start_t"]),
                               key=lambda i: (float(rows[i]["risk_" + method]), rows[i]["scenario_id"]))
                weights = counts[:, order]
                quota = weights.sum(axis=1) * 80 // 100
                before = np.cumsum(weights, axis=1) - weights
                kept = np.minimum(weights, np.maximum(quota[:, None] - before, 0))
                hits = kept @ np.array([rows[i]["rail_hit"] for i in order], int)
                diff += hits if method == "U" else -hits
                if method == "U":
                    total += quota
    print("U-B (pp):", np.percentile(100 * diff/total, [2.5, 97.5]))
    indices = np.random.default_rng(96111).integers(64, size=(10000, 64))
    for key in ("clean", "rail_hit", "success"):
        blocks = np.zeros((64, 2))
        for g in high:
            if g["Q"]["start_t"]:
                blocks[int(g["Q"]["block"])] += [1, int(g["T"][key]) - int(g["Q"][key])]
        samples = blocks[indices].sum(axis=1)
        samples = samples[samples[:, 0] > 0]
        print("T-Q", key, "(pp):", np.percentile(100 * samples[:, 1]/samples[:, 0], [2.5, 97.5]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intervals", action="store_true", help="also reproduce the bootstrap with NumPy")
    args = parser.parse_args()
    groups = admission(read("admission"))
    print("N, (early, late), stable, clean")
    high, _ = descent(read("descent"))
    if args.intervals:
        intervals(groups, high)
    for r in read("rocking"):
        if r["dt_ms"] == "2.0" and r["angle"] == "1.0":
            print(r["engine"], r["geometry"], "settled (ms):", round(float(r["settled_s"]) * 1000))
