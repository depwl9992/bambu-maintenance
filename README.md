# bambu-maintenance
Coded/Vibecoded maintenance scripts for BambuLab printers

Anyone who's ever had to play Twister just to grease the screws on a Bambu printer will know, reaching up to tap the Up/Down arrow while also keeping tension on a paper towel wrapped around a z-screw is a PITA.

So I had Claude.AI vibecode a maintenance script for cleaning and greasing z-screws and oiling rails on our H2D.

`bed_cycle.py` will generate the .gcode and .gcode.3mf files needed to run on any Bambu printer. This will simply home the print head and run the z-axis from top to bottom and back up 200x times.

Command line args:
- `--printer <model>` - h2d, h2dpro, h3c, p1p, x1c, a1, a1mini, etc.
- `--list` - List all printer models supported.
- `--printer all` is allowed and will generate one file per model.
- `--top <##>` - In mm. The highest the print bed will travel. Limited by printer model's zmax.
- `--bottom <##>` - In mm. The lowest the print bed will travel. Limited by (--top - 5).
- `--speed <##>` - In mm/sec. Default is 10.0. All models support >= 20 mm/sec.
- `--dwell <##>` - In seconds. The amount of time the print bed will pause either at the top or the bottom before reversing direction.
- `--cycles <##>` - In counts. The number of full up/down cycles.
- `--out <string>` - The base output name. Default is bed_cycle_&lt;printer&gt;.

Examples:
- `--printer h2d --speed 5` - Ensures output 3mf file will run on an H2D and limits the top setting to 320 and sets the bed speed to 5mm/sec.
- `--printer a1mini` - For this model, the hot-end rather than the print bed will move. However the purpose is to spin the z-screws for cleaning and greasing.
