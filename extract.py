"""Extract only the columns underlying the comparisons reported in the paper."""
import csv
import sys
from pathlib import Path

import numpy as np

source = Path(sys.argv[1]) / "results"
out = Path(__file__).parent / "data"
out.mkdir(exist_ok=True)


def select(filename, paths, fields, methods=None):
    columns = fields.split()
    with (out / filename).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for path in paths:
            with (source / path).open(newline="", encoding="utf-8") as src:
                for row in csv.DictReader(src):
                    if methods is None or row["method"] in methods:
                        writer.writerow({k: row[k] for k in columns})


features = ("x_margin x_early x_slack x_taper x_depth x_span x_delay x_gap "
            "x_vy x_vr x_y x_yaw x_tilt x_amplitude x_tube x_sigma")
select("development.csv", ["stage6/development.csv"],
       "scenario_id suite start_t rail_hit " + features, {"Q"})
select("admission.csv", ["stage6/mujoco.csv"],
       "scenario_id suite block label start_t risk_B risk_U valid passed success "
       "rail_hit rail_t left_seat_t right_seat_t " + features, {"Q"})
select("screening.csv", ["stage6/mujoco.csv"], "scenario_id method start_t rail_hit", {"B", "U"})
select("settling.csv", ["stage6/settling.csv"],
       "label block deadline old_success late_success late_hit extended_finish_s")
select("descent.csv", [f"stage7/{name}.csv" for name in ("main1", "main2", "isaac", "fine", "soft", "hard")],
       "version label block geometry method prefix deadline_s start_t valid passed success clean "
       "rail_hit rail_t left_seat_t right_seat_t transfer_t approach brief long strict loose saturation_s "
       "entry tolerance_mm entry_ok left_entry_t right_entry_t entry_error_m "
       "left_peak_m right_peak_m peak_error_m max_over_m reach_t slow nominal_touch")
select("rocking.csv", ["stage7/rock_mujoco.csv", "stage7/rock_isaac.csv"],
       "engine geometry angle dt_ms cross_ms settled_s energy_fraction")

# Only the two passive traces shown in the paper, not the complete archive.
with (out / "roll.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["engine", "geometry", "time_ms", "angle_deg"])
    for engine in ("mujoco", "isaac"):
        with np.load(source / "stage7" / f"rock_{engine}.npz") as archive:
            for geometry, limit in (("G0", .1), ("G4", 1.)):
                for t, phi in archive[f"{geometry}_1.0_2.0"][:, :2]:
                    if t <= limit:
                        writer.writerow([engine, geometry, round(t*1000), float(np.rad2deg(phi))])
