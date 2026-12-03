"""Validate measured electronic nose dimensions and export a matching OpenSCAD kit."""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile


SOURCE = Path(__file__).with_name("bench_prototype.scad")
PARTS = {"base": 1, "sample_carrier": 1, "controller_tray": 1, "position_pin": 2}
MEASUREMENTS = ("breadboard_x_mm", "breadboard_y_mm", "chip_x_mm", "chip_y_mm", "cup_diameter_mm")
PRESETS = {
    "small": (46, 35, 23, 17.5, 40),
    "half": (55, 83, 27.5, 20, 40),
    "full": (55, 165, 27.5, 20, 40),
}


def nonnegative_mm(value):
    length = float(value)
    if not math.isfinite(length) or length < 0:
        raise argparse.ArgumentTypeError("use a finite measurement in millimeters, 0 or greater")
    return length


def positive_mm(value):
    length = nonnegative_mm(value)
    if length == 0:
        raise argparse.ArgumentTypeError("use a measurement greater than 0 mm")
    return length


def configuration(args):
    model = dict(zip(MEASUREMENTS, PRESETS[args.preset])) if args.preset else {}
    model.update((field, getattr(args, field)) for field in MEASUREMENTS if getattr(args, field) is not None)
    missing = ["--" + field.replace("_", "-") for field in MEASUREMENTS if field not in model]
    if missing:
        raise ValueError("provide all five measured dimensions or select an example preset; missing " + ", ".join(missing))

    model.update(
        controller_tray_x_mm=args.tray_x_mm,
        controller_tray_y_mm=args.tray_y_mm,
        fit_clearance_mm=args.fit_clearance_mm,
        station_distances_mm=args.station_distances_mm,
    )
    if any(distance <= 0 for distance in args.station_distances_mm):
        raise ValueError("station distances must be positive")
    return model


def openscad_path(configured):
    if configured:
        executable = shutil.which(configured)
        if executable:
            return executable
        raise ValueError(f"OpenSCAD executable not found at {configured}")
    executable = shutil.which("openscad.com") or shutil.which("openscad")
    standard_locations = (
        Path("C:/Program Files/OpenSCAD/openscad.com"),
        Path("/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD"),
    )
    if not executable:
        executable = next(
            (str(location) for location in standard_locations if location.is_absolute() and location.is_file()), None
        )
    if not executable:
        raise ValueError("install OpenSCAD or pass --openscad with its executable path (openscad.com on Windows)")
    return executable


def render(executable, model, part, output_path):
    command = [executable, "--hardwarnings", "-o", str(output_path)]
    if output_path.suffix == ".stl":
        command += ["--export-format", "asciistl"]
    command += ["-D", f"part={json.dumps(part)}"]
    for name, value in model.items():
        command += ["-D", f"{name}={json.dumps(value)}"]
    command.append(str(SOURCE))
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", check=False)
    diagnostics = (result.stderr + "\n" + result.stdout).splitlines()
    if result.returncode or any(line.startswith("ERROR:") for line in diagnostics) or not output_path.is_file():
        error = next((line for line in diagnostics if line.startswith(("ERROR:", "WARNING:"))), None)
        if error and ' failed: "' in error:
            error = error.split(' failed: "', 1)[1].split('" in file ', 1)[0]
        raise ValueError(error or f"OpenSCAD did not create {part} (exit code {result.returncode})")
    prefix = 'ECHO: "KIT_BOUNDS_MM", '
    bounds_echo = next((line.removeprefix(prefix) for line in diagnostics if line.startswith(prefix)), None)
    if bounds_echo is None:
        raise ValueError("OpenSCAD did not report the kit dimensions")
    return dict(zip(PARTS, json.loads(f"[{bounds_echo}]"), strict=True))


def validate_controller(args, model):
    if args.controller_x_mm is None and args.controller_y_mm is None:
        return None
    if args.controller_x_mm is None or args.controller_y_mm is None:
        raise ValueError("provide both --controller-x-mm and --controller-y-mm")
    # Keep the PCB inside the two strap rows and leave 2 mm at each end of the deck.
    usable_x = model["controller_tray_x_mm"] - 4
    usable_y = model["controller_tray_y_mm"] - 13.8
    if args.controller_x_mm > usable_x or args.controller_y_mm > usable_y:
        raise ValueError(f"controller footprint exceeds {usable_x:g} x {usable_y:g} mm between the tray slots and ends")
    return [args.controller_x_mm, args.controller_y_mm]


def validate_printer(printer, parts):
    bed_x, bed_y, height = printer
    if (bed_x is None) != (bed_y is None):
        raise ValueError("provide both --printer-x-mm and --printer-y-mm")
    for name, (x, y, z) in parts.items():
        fits_xy = bed_x is None or (x <= bed_x and y <= bed_y) or (y <= bed_x and x <= bed_y)
        fits_z = height is None or z <= height
        if not (fits_xy and fits_z):
            raise ValueError(f"{name} needs {x:g} x {y:g} x {z:g} mm and exceeds the effective printer dimensions")


def validate_mesh(path, nominal_bounds):
    with path.open(encoding="ascii") as handle:
        points = [tuple(map(float, line.split()[1:])) for line in handle if line.lstrip().startswith("vertex ")]
    if not points or len(points) % 3:
        raise ValueError(f"{path.name} does not contain complete STL triangles")
    edges = Counter()
    signed_volume_times_six = 0.0
    for a, b, c in zip(points[::3], points[1::3], points[2::3], strict=True):
        edges.update(((a, b), (b, c), (c, a)))
        signed_volume_times_six += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            + a[1] * (b[2] * c[0] - b[0] * c[2])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        )
    if any(a == b or count != 1 or edges[b, a] != 1 for (a, b), count in edges.items()):
        raise ValueError(f"{path.name} has an open, degenerate or inconsistently oriented mesh")
    if not signed_volume_times_six > 0:
        raise ValueError(f"{path.name} does not enclose a positive volume")
    adjacency = defaultdict(set)
    for a, b in edges:
        adjacency[a].add(b)
    reached = {points[0]}
    pending = [points[0]]
    while pending:
        unseen = adjacency[pending.pop()] - reached
        reached.update(unseen)
        pending.extend(unseen)
    if len(reached) != len(adjacency):
        raise ValueError(f"{path.name} contains disconnected geometry")
    axes = list(zip(*points, strict=True))
    if not math.isclose(min(axes[2]), 0.0, abs_tol=0.001):
        raise ValueError(f"{path.name} does not rest on the print bed")
    bounds = [max(axis) - min(axis) for axis in axes]
    if any(
        not math.isclose(real, expected, abs_tol=0.01)
        for real, expected in zip(bounds, nominal_bounds, strict=True)
    ):
        raise ValueError(f"{path.name} dimensions disagree with the declared kit")
    return bounds


def run(args):
    model = configuration(args)
    controller = validate_controller(args, model)
    printer = [args.printer_x_mm, args.printer_y_mm, args.printer_z_mm]
    output = args.output_dir.resolve() if args.output_dir else None
    if output and output.exists():
        raise ValueError(f"output directory already exists: {output}")

    executable = openscad_path(args.openscad)
    with tempfile.TemporaryDirectory() as temp_dir:
        bounds = render(executable, model, "base", Path(temp_dir) / "fit_check.csg")
    validate_printer(printer, bounds)
    report = {
        "preset": args.preset,
        "configuration_mm": model,
        "controller_board_mm": controller,
        "effective_printer_mm": printer,
        "parts": {part: {"bounding_box_mm": size, "quantity": PARTS[part]} for part, size in bounds.items()},
    }
    if output is None:
        return report

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".enose-fit-", dir=output.parent) as temp_dir:
        kit = Path(temp_dir) / "kit"
        kit.mkdir()
        measured_bounds = {}
        for name, size in bounds.items():
            mesh = kit / f"{name}.stl"
            render(executable, model, name, mesh)
            measured_bounds[name] = validate_mesh(mesh, size)
        validate_printer(printer, measured_bounds)
        (kit / "measured_fit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if output.exists():
            raise ValueError(f"output directory already exists: {output}")
        kit.rename(output)
    return report


def parser_for_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preset", choices=PRESETS, help="illustrative dimensions that individual flags can override")
    parser.add_argument("--breadboard-x-mm", type=positive_mm, help="breadboard dimension in the cup direction")
    parser.add_argument("--breadboard-y-mm", type=positive_mm, help="breadboard dimension toward the back of the base")
    parser.add_argument("--chip-x-mm", type=nonnegative_mm, help="sensor aperture offset from the left side")
    parser.add_argument("--chip-y-mm", type=nonnegative_mm, help="sensor aperture offset from the front side")
    parser.add_argument("--cup-diameter-mm", type=positive_mm, help="cup outside diameter where it meets the ring")
    parser.add_argument("--tray-x-mm", type=positive_mm, default=76)
    parser.add_argument("--tray-y-mm", type=positive_mm, default=44)
    parser.add_argument("--controller-x-mm", type=positive_mm)
    parser.add_argument("--controller-y-mm", type=positive_mm)
    parser.add_argument("--fit-clearance-mm", type=nonnegative_mm, default=0.6)
    parser.add_argument("--station-distances-mm", nargs="+", type=int, default=[65, 80, 95, 110])
    parser.add_argument("--printer-x-mm", type=positive_mm, help="usable bed width after reserving any brim margin")
    parser.add_argument("--printer-y-mm", type=positive_mm, help="usable bed depth after reserving any brim margin")
    parser.add_argument("--printer-z-mm", type=positive_mm, help="usable print height")
    parser.add_argument("--openscad", metavar="EXECUTABLE")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check-only", action="store_true", help="report nominal fit without exporting meshes")
    action.add_argument("--output-dir", type=Path, help="publish checked meshes and fit record to a new directory")
    return parser


def main():
    parser = parser_for_cli()
    try:
        report = run(parser.parse_args())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
