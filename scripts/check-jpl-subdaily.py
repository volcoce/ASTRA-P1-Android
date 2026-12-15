"""Compare ASTRA model deltas with the original compiled IERS Fortran."""
import csv
import json
import math
from pathlib import Path
import sys

TOLERANCE = 1e-5
DAYS = (15020, 37076, 41684, 44239, 46246, 46247, 47100, 51544,
        54335, 55227, 57753, 57754, 61390, 61405, 69806, 88068)
OFFICIAL = {
    47100.0: ((0, -162.8386373279636530), (1, 117.7907525842668974),
              (2, -23.39092370609808214)),
    54335.0: ((3, 24.83144238273364834), (4, -14.09240692041837661)),
    44239.1: ((5, 2.441143834386761746), (6, -14.78971247349449492)),
    55227.4: ((5, -2.655705844335680244), (6, 27.39445826599846967)),
}
NAMES = ("ocean_x_uas", "ocean_y_uas", "ocean_ut1_us",
         "libration_x_uas", "libration_y_uas", "libration_ut1_us",
         "libration_lod_us_per_day")


def cases():
    return sorted({f"{day+hour/24:.9f}" for day in DAYS for hour in range(24)}
                  | {f"{mjd:.9f}" for mjd in OFFICIAL}
                  | {"88069.000000000"}, key=float)


def read(path):
    data = {}
    with Path(path).open(newline="") as file:
        for record in csv.reader(file):
            assert len(record) == 8, record
            key = f"{float(record[0]):.9f}"
            assert key not in data, key
            values = tuple(map(float, record[1:]))
            assert all(math.isfinite(value) for value in values), key
            data[key] = values
    return data


def compare(rust_path, reference_path, report_path):
    rust, reference = read(rust_path), read(reference_path)
    assert set(rust) == set(reference) == set(cases())
    maxima = [0.] * 7
    for key in cases():
        for i, (actual, expected) in enumerate(zip(rust[key], reference[key])):
            delta = abs(actual-expected)
            assert delta <= TOLERANCE, (key, NAMES[i], actual, expected, delta)
            maxima[i] = max(maxima[i], delta)
    for mjd, checks in OFFICIAL.items():
        key = f"{mjd:.9f}"
        for i, expected in checks:
            for table in (rust, reference):
                assert abs(table[key][i]-expected) <= TOLERANCE, (key, NAMES[i])
    report = {"model": "iers-tn36-subdaily-published-2011",
              "epochs": len(rust), "component_comparisons": 7*len(rust),
              "published_examples": len(OFFICIAL),
              "tolerance_in_native_micro_units": TOLERANCE,
              "max_differences": dict(zip(NAMES, maxima)),
              "physical_residual_uncertainty": None}
    Path(report_path).write_text(json.dumps(report, indent=2)+"\n")
    print(f"IERS subdaily: {len(rust)} epochs, {7*len(rust)} component comparisons, "
          f"{len(OFFICIAL)} published examples PASS; max delta {max(maxima):.12g} micro-units")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Scientific oracle assertions must be enabled")
    if len(sys.argv) == 2 and sys.argv[1] == "generate":
        print("\n".join(cases()))
    elif len(sys.argv) == 4:
        compare(*sys.argv[1:])
    else:
        raise SystemExit("generate | RUST_CSV FORTRAN_CSV REPORT_JSON")
