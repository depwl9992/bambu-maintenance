# bambu-maintenance
Coded/Vibecoded maintenance scripts for BambuLab printers

Anyone who's ever had to play Twister just to grease the screws on a Bambu printer will know, reaching up to tap the Up/Down arrow while also keeping tension on a paper towel wrapped around a z-screw is a PITA.

So I had Claude.AI vibecode a maintenance script for cleaning and greasing z-screws and oiling rails on our H2D.

## What it does

`bed_cycle.py` generates a `.gcode` and a ready-to-print `.gcode.3mf` for any current Bambu printer. The job:

1. Turns the heaters and part fan off.
2. Homes all axes (`G28`) so Z is known.
3. Runs Z from top to bottom and back, pausing at each end, 200 times by default (roughly 6–8 hours at 5 mm/s).

Bambu firmware has no loop command, so the cycles are written out in full. **To exit, just stop the job on the printer.**

## Just want the files?

Download the `.gcode.3mf` for your printer from the [ZIP file](bed_cycle_all_printers.zip) (Z range = printer max minus 5 mm, 5 mm/s, 10 s pauses). Then either:

- copy it to a USB drive / SD card and start it from the printer's screen, or
- open it in Bambu Studio and click **Print plate**. If asked to map filament, pick any slot; nothing is extruded. Turn off bed leveling, flow calibration and timelapse.

## Before you start

- Wipe any blob off the nozzle. Homing touches the nozzle to the bed.
- Keep hands and tools out of the bed's path while it's moving.
- Tested on the H2D. Other models are built from Bambu Studio's official printer profiles but haven't all been run on real hardware. The X2D (mixed direct-drive/Bowden) is the least certain.

## Making your own

Requires Python 3 and no extra packages.

```
python bed_cycle.py --list
python bed_cycle.py --printer x1c --speed 5
```

| Option | Default | Meaning |
|---|---|---|
| `--printer <model>` | `h2d` | `a1`, `a1mini`, `a2l`, `h2c`, `h2d`, `h2dpro`, `h2s`, `h3c`, `p1p`, `p1s`, `p2s`, `p3c`, `x1`, `x1c`, `x1e`, `x2d`, or `all` (one file pair per model) |
| `--list` | | List supported printers and their Z limits |
| `--top <mm>` | `10` | Top of travel: the bed's closest point to the nozzle. Minimum 5 |
| `--bottom <mm>` | printer max − 5 | Bottom of travel. Can't exceed the printer's max Z |
| `--speed <mm/s>` | `10` | Z speed. All models allow at least 20 |
| `--dwell <s>` | `10` | Pause at the top and at the bottom |
| `--cycles <n>` | `200` | Number of full down-and-up cycles |
| `--out <name>` | `bed_cycle_<printer>` | Base name for the output files |

Examples:

- `--printer h2d --speed 5`: H2D file, Z 10 → 315 mm at 5 mm/s.
- `--printer a1mini`: on the A1 and A1 mini the gantry moves instead of the bed, but the z-screws still get the full run for cleaning and greasing.

## Why not MakerWorld?

MakerWorld only accepts project files with a model in them and re-slices everything in the cloud, so a G-code-only maintenance job can't be uploaded there.

## License

Public domain ([Unlicense](LICENSE)).
