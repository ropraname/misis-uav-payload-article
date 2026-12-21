"""Reproduce positioning errors, contact counts and outcomes from event tables."""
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


def pass_ok(row):
    return row["valid"] and row["passed"]


def early_accept(row):
    # Only the side-contact history is cut short, not the final hold.
    return (pass_ok(row) and row["success"]
            and (not row["rail_hit"] or float(row["rail_t"]) > second(row)))


def admission(rows):
    assert len({r["scenario_id"] for r in rows}) == 1024
    groups = {g: [r for r in rows if r["suite"] == g] for g in GROUPS}
    starts = [r for r in rows if r["start_t"]]
    assert len(starts) == 759
    delayed = {r["label"] for r in groups["level"] if r["valid"] and r["passed"]
               and not r["success"] and not r["rail_hit"]}
    extended = read("settling")
    assert len(extended) == len(delayed) == 49
    assert delayed == {r["label"] for r in extended}
    assert not any(r["old_success"] or r["late_hit"] for r in extended)
    delays = [float(r["extended_finish_s"]) - float(r["deadline"])
              for r in extended if r["late_success"]]
    assert len(delays) == 47 and min(delays) > 0 and max(delays) <= 1.5 + 1e-9
    print("Selected failures resolving with 1.5 s extra:", len(delays), "/", len(delayed))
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
        first_group = sum(r["suite"] == GROUPS[0] for r in pooled)
        assert first_group == {"B": 151, "U": 190}[method]
        print(method, "first group among pooled starts:", first_group)
        print(method, "matched (early, late):", phases(keep), "pooled:", phases(pooled))
        retained = [r for r in keep if r["suite"] == "level"]
        retained_failures = sum(r["label"] in delayed for r in retained)
        assert len(retained) == 93 and retained_failures == {"B": 47, "U": 44}[method]
        print(method, "selected failures in level:", retained_failures, "/", len(retained))
    assert len(chosen["B"] & chosen["U"]) == 530
    return groups


def screening(rows):
    baseline = {r["scenario_id"]: r for r in rows}
    variants = read("screening")
    for method, expected in (("B", (621, 169)), ("U", (609, 155))):
        # B was replayed only for vetoes. Otherwise it executes the baseline unchanged.
        replay = {r["scenario_id"]: r for r in variants if r["method"] == method}
        assert replay.keys() <= baseline.keys()
        if method == "U":
            assert replay.keys() == baseline.keys()
        else:
            assert all(not r["start_t"] and baseline[i]["start_t"] for i, r in replay.items())
        records = (baseline | replay).values()
        counts = sum(bool(r["start_t"]) for r in records), sum(r["rail_hit"] for r in records)
        assert counts == expected
        print(method, "fixed threshold (starts, contacts over all assignments):", counts)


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


def windows(started):
    """Keep admission, passage and final hold fixed; change only contact monitoring."""
    assert len({g["Q"]["block"] for g in started}) == 46
    assert all(pass_ok(g["Q"]) == pass_ok(g["T"]) for g in started)
    changed = [g for g in started if g["Q"]["clean"] != g["T"]["clean"]]
    assert (len(changed), len({g["Q"]["block"] for g in changed})) == (13, 11)
    for m in "QT":
        rows = [g[m] for g in started]
        assert all(r["left_seat_t"] and r["right_seat_t"] and r["transfer_t"] for r in rows)
        assert all(r["rail_hit"] == bool(r["rail_t"]) for r in rows)
        passed = [r for r in rows if pass_ok(r)]
        assert len(passed) == 60 and len({r["block"] for r in passed}) == 29
        assert all(not r["rail_hit"] or float(r["rail_t"]) > second(r) for r in passed)
        short = [r for r in rows if early_accept(r)]
        missed = [r for r in short if r["rail_hit"]]
        assert len(short) - len(missed) == sum(r["clean"] for r in rows)
        assert all(second(r) < float(r["rail_t"]) < float(r["deadline_s"]) - 1
                   for r in missed)
        # Confirmation comes 100 ms after the start of sustained load transfer.
        unobserved = [r for r in rows if r["rail_hit"]
                      and float(r["rail_t"]) > float(r["transfer_t"]) + .100 + 1e-9]
        assert [r["label"] for r in unobserved] == (["minus-047"] if m == "T" else [])
        assert all((pass_ok(r) and r["success"] and (not r["rail_hit"] or r in unobserved))
                   == r["clean"] for r in rows)
        if unobserved:
            hit = unobserved[0]
            assert not hit["success"]
            assert round(1000 * (float(hit["rail_t"]) - float(hit["transfer_t"]))) == 180
        print(m, "first contacts missed at transfer confirmation:", len(unobserved))
        counts = (sum(r["success"] for r in rows), len(short), len(short) - len(missed))
        assert counts == {"Q": (39, 21, 21), "T": (56, 27, 24)}[m]
        print(m, "stable / plus valid passage and early monitoring / full:", counts)
        print(m, "late hits after valid passage:", phases(passed)[1], "/", len(passed),
              "false acceptances:", [r["label"] for r in missed])
        print(m, "time left at start (s):",
              sorted({round(float(r["deadline_s"]) - float(r["start_t"]), 3) for r in rows}))
        assert all(r["rail_t"] == "" or float(r["rail_t"]) <= float(r["deadline_s"]) for r in rows)
    for label, test, expected in (
        ("A(tf)", lambda r: r["clean"], (21, 24, 5, 8)),
        ("contact", lambda r: r["rail_hit"], (78, 87, 0, 9)),
        ("S", lambda r: r["success"], (39, 56, 8, 25)),
        ("P", pass_ok, (60, 60, 0, 0)),
        ("A(t2)", early_accept, (21, 27, 4, 10)),
    ):
        outcomes = [(test(g["Q"]), test(g["T"])) for g in started]
        cells = (sum(q for q, t in outcomes), sum(t for q, t in outcomes),
                 outcomes.count((True, False)), outcomes.count((False, True)))
        assert cells == expected
        print(label, "Q / T / Q only / T only:", cells)


def positioning(started):
    """Audit the additional passage analysis on the same starts as the primary endpoint."""
    for pair in started:
        q, t = pair["Q"], pair["T"]
        for field in ("entry", "tolerance_mm", "entry_ok", "entry_error_m",
                      "left_entry_t", "right_entry_t", "passed"):
            assert q[field] == t[field]
        for r in (q, t):
            peak = max(float(r[side + "_peak_m"]) for side in ("left", "right"))
            assert 0 <= float(r["entry_error_m"]) <= peak == float(r["peak_error_m"])
            assert r["passed"] == (float(r["max_over_m"]) <= 1e-10
                                   and (not r["rail_hit"] or float(r["rail_t"]) > float(r["reach_t"])))
            assert not r["passed"] or r["entry_ok"]

    # Equal pass/fail outcomes do not imply equal unrounded peak errors.
    different = sum(float(g["Q"]["peak_error_m"]) != float(g["T"]["peak_error_m"])
                    for g in started)
    assert different == 32
    print("Pairs with different unrounded peak errors:", different, "/", len(started))

    for entry, expected in (("straight", (66, 55, 15, 11.3, 21.0)),
                            ("chamfer", (72, 72, 45, 10.7, 19.3)),
                            ("all", (138, 127, 60, 11.0, 19.7))):
        for method in "QT":
            rows = [g[method] for g in started if entry == "all" or g[method]["entry"] == entry]
            errors = [round(1000 * median(float(r[k]) for r in rows), 1)
                      for k in ("entry_error_m", "peak_error_m")]
            result = len(rows), sum(r["entry_ok"] for r in rows), sum(map(pass_ok, rows)), *errors
            assert result == expected
            print(entry, method, "starts / fit at entry / passage / median entry and peak (mm):", result)

    lost = [g for g in started if g["T"]["entry_ok"] and not pass_ok(g["T"])]
    before_brake = 0
    for g in lost:
        for r in (g["Q"], g["T"]):
            both_entered = max(float(r[k + "_entry_t"]) for k in ("left", "right"))
            assert r["valid"] and both_entered < float(r["rail_t"]) <= float(r["reach_t"])
        t = g["T"]
        # Nominal touch follows the 160 ms ramp and 3 mm at terminal speed.
        u = float(t["slow"])
        assert .035 <= u < .10
        brake = float(t["nominal_touch"]) - .16 - .003 / u
        assert abs(brake - (.8 - (.16 * (.10 + u) / 2 + .003) / .10)) < 1e-9
        if float(t["rail_t"]) - float(t["start_t"]) < brake:
            assert t["rail_t"] == g["Q"]["rail_t"]
            before_brake += 1
    assert (len(lost), before_brake) == (67, 57)
    print("First contact before scheduled braking, among failed passages after entry:",
          before_brake, "/", len(lost))


def timing(started):
    """Keep trials paired: a difference of medians is not a median difference."""
    def durations(r):
        begin, end = float(r["start_t"]), float(r["deadline_s"])
        transfer = float(r["transfer_t"])
        seconds = (second(r) - begin, transfer - second(r), end - transfer - 1)
        return tuple(round(1000 * x) for x in seconds)

    q, t = ([durations(g[m]) for g in started] for m in "QT")
    differences = [tuple(y - x for x, y in zip(a, b)) for a, b in zip(q, t)]
    medians = [tuple(map(median, zip(*rows))) for rows in (q, t, differences)]
    assert medians == [(767, 38, 276), (786, 232, 50), (20, 193, -212)]
    longer = sum(loading > approach for approach, loading, _ in differences)
    assert longer == 120
    print("Approach, loading, margin (ms); Q, T, paired changes:", medians)
    print("Loading time increased more than approach time:", longer, "/", len(started))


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
    positioning(started)
    windows(started)
    timing(started)
    for m, target in (("Q", (138, (77, 1), 39, 21)), ("T", (138, (77, 10), 56, 24))):
        assert totals([g[m] for g in started]) == target
        assert all(float(g[m]["saturation_s"]) == 0. for g in started)
    common = {g["Q"]["label"] for g in started if int(g["Q"]["block"]) < 8}
    assert len(common) == 18
    for suite, expected in (("main", ((6, 6), (5, 4))), ("isaac", ((11, 11), (9, 9))),
                            ("fine", ((2, 2), (3, 3)))):
        sample = [g for g in pairs(data, suite) if int(g["Q"]["block"]) < 8
                  and g["Q"]["geometry"] == "G4" and g["Q"]["start_t"]]
        labels = {g["Q"]["label"] for g in sample}
        assert labels == (common if suite != "fine" else {x for x in common if x.startswith("level-")})
        for m, target in zip("QT", expected):
            rates = sum(early_accept(g[m]) for g in sample), sum(g[m]["clean"] for g in sample)
            assert rates == target
            print(suite, len(sample), m, "A(t2) / A(tf):", rates)
    print("first 8 blocks:", {m: totals([g[m] for g in started if int(g[m]["block"]) < 8])
                               for m in "QT"})
    unloading = [g for g in started if "D" in g]
    assert len(unloading) == 42 and all(int(g["Q"]["block"]) < 16 for g in unloading)
    for g in unloading:
        for field in ("slow", "nominal_touch", "rail_hit", "rail_t"):
            assert g["T"][field] == g["D"][field], (g["T"]["label"], field)
    counts = {m: totals([g[m] for g in unloading]) for m in "QTD"}
    assert counts["T"][2] == 14 and counts["D"][2] == 5
    print("first 16 blocks:", counts)
    v = [1000 * (float(g["T"]["approach"]) - float(g["Q"]["approach"])) for g in started]
    print("slower:", sum(x < 0 for x in v), "median paired difference (mm/s):", round(median(v), 2))
    for m, expected in (("Q", (0, [26, 21, 16])), ("T", (125, [30, 24, 0]))):
        rows = [g[m] for g in started]
        margin = [float(r["deadline_s"]) - float(r["transfer_t"]) - 1 for r in rows]
        short = sum(x < .2 - 1e-9 for x in margin)
        held = [sum(pass_ok(r) and not r["rail_hit"] and r[k] for r in rows)
                for k in ("brief", "success", "long")]
        assert (short, held) == expected
        print(m, "under 200 ms:", short)
        print(m, "clean by 0.8 / 1.0 / 1.2 s hold:", held)
    extra = [g["T"] for g in started if g["T"]["rail_hit"] and not g["Q"]["rail_hit"]]
    assert len(extra) == 9
    before_transfer = sum(second(r) < float(r["rail_t"]) < float(r["transfer_t"])
                          for r in extra)
    assert before_transfer == 8
    print("T-only first contacts between second reaction and transfer:", before_transfer, "/", len(extra))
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
    rows = read("admission")
    groups = admission(rows)
    screening(rows)
    print("N, (early, late), stable, clean")
    high, _ = descent(read("descent"))
    if args.intervals:
        intervals(groups, high)
    rocking = {}
    crossing = {}
    for r in read("rocking"):
        if r["geometry"] == "G4" and r["angle"] == "1.0":
            crossing[r["engine"], float(r["dt_ms"])] = float(r["cross_ms"])
        if r["dt_ms"] == "2.0" and r["angle"] == "1.0":
            key = r["engine"], r["geometry"]
            rocking[key] = round(float(r["cross_ms"]), 1), round(float(r["settled_s"]) * 1000)
            print(*key, "first crossing / settled (ms):", rocking[key])
    assert len(rocking) == 4
    assert rocking["mujoco", "G4"] == (54.4, 938) and rocking["isaac", "G4"] == (53.5, 330)
    assert rocking["mujoco", "G0"][1] == 70 and rocking["isaac", "G0"][1] == 38
    for step, expected in ((2, 1.76), (1, 3.52), (0.5, 7.45)):
        earlier = 100 * (1 - crossing["isaac", step] / crossing["mujoco", step])
        assert round(earlier, 2) == expected
        print(f"G4, 1 degree, step {step} ms: Isaac Sim first crossing {earlier:.2f}% earlier than MuJoCo")
