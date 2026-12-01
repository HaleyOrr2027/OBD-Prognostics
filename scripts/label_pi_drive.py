"""Label a Raspberry Pi recording with the kind of driving at each moment.

Usage:
    python scripts/label_pi_drive.py data/raw/pi/pi_test1.csv
    python scripts/label_pi_drive.py data/raw/pi/*.csv

For each file:
    data/labeled/<name>.csv            one row per Pi reading, with MOTION_STATE
    outputs/plots/<name>_modes.png     detected modes over speed, RPM, coolant, MAP
and a printed check of the log (clock, gaps, empty or unreadable readings,
trouble codes) plus seconds spent in each kind of driving.

The file can be anywhere; it does not need to be under data/raw.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402,F401
from obd_anomaly.adapters.pi_log import check_pi_log, read_pi_csv  # noqa: E402
from obd_anomaly.config import load_config  # noqa: E402
from obd_anomaly.pipeline import label_session  # noqa: E402
from plot_mode_review import MODE_COLORS, runs, strip, trace  # noqa: E402

OUTPUT_COLUMNS = ["SESSION_ID", "TIMESTAMP_UTC", "ELAPSED_SEC", "VEHICLE_SPEED", "SPEED_SMOOTH_KMH",
                  "ACCELERATION_MPS2", "ENGINE_RPM", "COOLANT_TEMPERATURE", "INTAKE_PRESSURE",
                  "MOTION_STATE", "MODE_CONFIDENCE", "MODE_REASON", "MODE_SEGMENT_ID",
                  "DATA_QUALITY_OK", "QUALITY_FLAGS"]
PANELS = [("VEHICLE_SPEED", "speed\nkm/h"), ("ENGINE_RPM", "RPM"),
          ("INTAKE_PRESSURE", "manifold\npressure kPa"), ("COOLANT_TEMPERATURE", "coolant\n°C")]


def plot(df: pd.DataFrame, title: str, out: Path) -> None:
    panels = [(c, label) for c, label in PANELS if c in df and df[c].notna().any()]
    fig, axes = plt.subplots(len(panels) + 1, 1, figsize=(13, 1.9 * len(panels) + 1.6), sharex=True,
                             gridspec_kw={"height_ratios": [0.4] + [1] * len(panels), "hspace": 0.15})
    fig.patch.set_facecolor("#fcfcfb")
    t = df["ELAPSED_SEC"]
    strip(axes[0], *runs(t, df["MOTION_STATE"]), MODE_COLORS, "detected", t.max() / 25)
    for ax, (column, label) in zip(axes[1:], panels):
        ax.set_facecolor("#fcfcfb")
        trace(ax, t, df[column], label)
    axes[-1].set_xlabel("seconds since logging started", fontsize=8, color="#52514e")
    present = [m for m in MODE_COLORS if m in set(df["MOTION_STATE"])]
    fig.legend(handles=[Patch(facecolor=MODE_COLORS[m], label=m) for m in present], loc="lower center",
               ncol=min(len(present), 4), frameon=False, fontsize=8, labelcolor="#52514e")
    fig.suptitle(title, fontsize=12, color="#0b0b0b", weight="bold", x=0.09, ha="left", y=0.995)
    fig.subplots_adjust(top=0.93, bottom=0.1, left=0.09, right=0.98)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=140, facecolor="#fcfcfb")
    plt.close(fig)


def report(path: Path, config) -> pd.DataFrame:
    check = check_pi_log(read_pi_csv(path))
    df = label_session(path, config, vehicle_id="pi")

    print(f"=== {path.name}: {check['rows']} readings over {check['duration_sec']:.0f} s, "
          f"one every {check['median_interval_sec']:.2f} s (longest gap {check['max_interval_sec']:.2f} s)")
    if check["wall_clock_jump_rows"]:
        print(f"  Pi clock jumped at row(s) {check['wall_clock_jump_rows']}; timing uses MONOTONIC_SEC instead. "
              f"Real start: {check['true_start_utc']}")
    for signal, r in check["readings"].items():
        if r == "not logged":
            print(f"  {signal}: not logged")
        elif r["empty"] or r["unreadable"]:
            print(f"  {signal}: {r['empty']} empty, {r['unreadable']} unreadable (left blank, not filled in)")
    print(f"  Trouble codes: {', '.join(check['trouble_codes']) or 'none'}")

    dt = df["ELAPSED_SEC"].diff().shift(-1).fillna(0)
    seconds = dt.groupby(df["MOTION_STATE"]).sum().sort_values(ascending=False)
    print("  Seconds per kind of driving: " + ", ".join(f"{m} {s:.0f}" for m, s in seconds.items()))

    stem = path.stem
    out_csv = config.path("data", "labeled", f"{stem}.csv")
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df[[c for c in OUTPUT_COLUMNS if c in df]].to_csv(out_csv, index=False)
    out_png = config.path("outputs", "plots", f"{stem}_modes.png")
    plot(df, f"{stem} — detected driving modes", out_png)
    print(f"  Saved {out_csv.relative_to(config.root)} and {out_png.relative_to(config.root)}")
    return df


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    config = load_config()
    for name in argv:
        report(Path(name).resolve(), config)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
