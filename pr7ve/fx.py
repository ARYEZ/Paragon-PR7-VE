"""Video effects (Resolve's ResolveFX on the EDIT page), each one an FFmpeg filter run by MLT's avfilter module: no
picture code of our own. A clip's effects are `props["fx"]` = [{"kind": ..., "on": True, <param>: value, ...}, ...],
applied in that order to the clip's own picture, before its transform (so a blur or a mosaic moves with it).

`EFFECTS` names each kind's parameters as (label, low, high, default, step); sizes in pixels are given at the
project's size and `filters` scales them to the engine's, so a render at another size looks the same.
No Qt, no MLT here: `filters` returns (service, {property: value}) pairs that build.py makes into MLT filters."""
from __future__ import annotations

import hashlib
import math
import random
import re

from . import grade
from .project import EditError

# kind: (name, {param: (label, low, high, default, step)}, the Effects library's hint)
EFFECTS: dict[str, tuple[str, dict, str]] = {
    "blur": ("Gaussian Blur", {"strength": ("Strength", 0.0, 100.0, 10.0, 1.0)}, "Softens the picture"),
    "sharpen": ("Sharpen", {"amount": ("Amount", 0.0, 3.0, 1.0, 0.1), "radius": ("Radius", 1.0, 11.0, 5.0, 2.0)},
                "Crisper edges"),
    "sharpen_edges": ("Sharpen Edges", {"amount": ("Amount", 0.0, 3.0, 1.0, 0.1),
                                        "radius": ("Radius", 1.0, 11.0, 5.0, 2.0),
                                        "threshold": ("Threshold", 0.0, 100.0, 30.0, 1.0)},
                      "Sharpens only the edges: flat areas, skin and noise stay as they were"),
    "abstraction": ("Abstraction", {"smooth": ("Smoothing", 0.0, 20.0, 4.0, 1.0),
                                    "colors": ("Colours", 2.0, 32.0, 8.0, 1.0)},
                    "Detail smoothed away and the colours reduced: a painted, poster look"),
    "pencil": ("Pencil Sketch", {"lines": ("Line strength", 0.0, 100.0, 40.0, 1.0),
                                 "smooth": ("Ignore texture", 0.0, 100.0, 20.0, 1.0)},
               "The shot's edges drawn in pencil on white paper"),
    "chromatic": ("Chromatic Adaptation", {"source": ("Source K", 2000.0, 12000.0, 3200.0, 50.0),
                                           "target": ("Target K", 2000.0, 12000.0, 6500.0, 50.0),
                                           "strength": ("Strength %", 0.0, 100.0, 100.0, 1.0)},
                  "White balance the way the eye adapts: light shot at the Source temperature shown as if at the Target"),
    "color_compressor": ("Color Compressor", {"hue": ("Hue", 0.0, 360.0, 25.0, 1.0),
                                              "range": ("Range", 5.0, 90.0, 30.0, 1.0),
                                              "strength": ("Compress", 0.0, 100.0, 50.0, 1.0)},
                         "Hues near one hue pulled towards it: even skin tones, one sky colour"),
    "gamut_map": ("Gamut Mapping", {"limit": ("Saturation limit", 30.0, 100.0, 85.0, 1.0),
                                    "knee": ("Knee", 0.0, 100.0, 80.0, 1.0)},
                  "Colours past the limit pulled back inside it, softly from the knee: hue and light kept"),
    "beauty": ("Beauty", {"amount": ("Amount", 0.0, 100.0, 60.0, 1.0),
                          "smoothing": ("Smoothing", 1.0, 20.0, 8.0, 0.5),
                          "threshold": ("Edge Threshold", 1.0, 50.0, 12.0, 0.5)},
               "Evens out skin and fine texture while clear edges (eyes, lips, outlines) stay sharp"),
    "soften_sharpen": ("Soften & Sharpen", {"small": ("Small Texture", -100.0, 100.0, 0.0, 1.0),
                                            "medium": ("Medium Texture", -100.0, 100.0, 0.0, 1.0),
                                            "large": ("Large Texture", -100.0, 100.0, 0.0, 1.0)},
                       "Fine, middle and coarse detail sharpened (above 0) or softened (below 0) each on its own"),
    "contrast_pop": ("Contrast Pop", {"amount": ("Amount", 0.0, 100.0, 50.0, 1.0),
                                      "size": ("Size", 0.0, 100.0, 50.0, 1.0)},
                     "More local contrast and texture, flat areas kept"),
    "texture_pop": ("Texture Pop", {"amount": ("Amount", 0.0, 100.0, 50.0, 1.0),
                                    "size": ("Detail size", 0.0, 100.0, 30.0, 1.0)},
                    "Fine texture (weave, skin, leaves) stands out, flat areas kept"),
    "grid": ("Grid", {"cells": ("Cells across", 2.0, 40.0, 8.0, 1.0),
                      "width": ("Line width", 1.0, 20.0, 2.0, 0.5),
                      "opacity": ("Opacity", 0.0, 100.0, 60.0, 1.0),
                      "offset_x": ("Offset X", -50.0, 50.0, 0.0, 1.0),
                      "offset_y": ("Offset Y", -50.0, 50.0, 0.0, 1.0),
                      "color": ("Line colour", 0, 0, "#F6EEEA", 0)},
             "Lines over the picture in square cells: for framing and layout"),
    "mosaic": ("Mosaic", {"size": ("Block size", 2.0, 200.0, 24.0, 1.0)}, "Square blocks, e.g. to hide a face"),
    "vignette": ("Vignette", {"amount": ("Amount", 0.0, 100.0, 50.0, 1.0)}, "Darker corners"),
    "grain": ("Film Grain", {"amount": ("Amount", 0.0, 100.0, 20.0, 1.0)}, "Moving grain"),
    "film_damage": ("Film Damage", {"scratches": ("Scratches", 0.0, 100.0, 40.0, 1.0),
                                    "dust": ("Dust", 0.0, 100.0, 30.0, 1.0),
                                    "age": ("Age", 0.0, 100.0, 50.0, 1.0),
                                    "softness": ("Softness", 0.0, 100.0, 20.0, 1.0)},
                    "Old film: scratches that jump about, dust, a faded warm print and a softer picture"),
    "denoise": ("Noise Reduction", {"spatial": ("Spatial", 0.0, 20.0, 4.0, 0.5),
                                    "temporal": ("Temporal", 0.0, 20.0, 6.0, 0.5)},
                "Smooths sensor noise within a frame and across frames"),
    "lens": ("Lens Distortion", {"amount": ("Amount", -100.0, 100.0, -20.0, 1.0)},
             "Bends straight lines: minus straightens a wide lens' barrel, plus adds it"),
    "analog": ("Analog Damage", {"noise": ("Noise", 0.0, 100.0, 20.0, 1.0),
                                 "bleed": ("Colour bleed px", 0.0, 20.0, 4.0, 0.5),
                                 "soften": ("Tape softness px", 0.0, 20.0, 2.0, 0.5),
                                 "lines": ("Scan lines", 0.0, 100.0, 30.0, 1.0)},
               "An old tape: soft picture, colour running sideways, noise and scan lines"),
    "lens_flare": ("Lens Flare", {"x": ("Light X", -50.0, 50.0, -25.0, 1.0),
                                  "y": ("Light Y", -50.0, 50.0, 25.0, 1.0),
                                  "size": ("Size", 10.0, 300.0, 100.0, 1.0),
                                  "brightness": ("Brightness", 0.0, 100.0, 80.0, 1.0)},
                   "A light's glow with reflections across the frame"),
    "gamut_limit": ("Gamut Limiter", {"low": ("Black %", 0.0, 50.0, 0.0, 0.5),
                                      "high": ("White %", 50.0, 100.0, 100.0, 0.5),
                                      "saturation": ("Saturation %", 0.0, 100.0, 100.0, 1.0)},
                    "Keeps levels and colour inside limits (broadcast safe)"),
    "watercolor": ("Watercolor", {"brush": ("Brush size", 0.0, 20.0, 5.0, 1.0),
                                  "wash": ("Wash", 0.0, 20.0, 6.0, 0.5),
                                  "pale": ("Paleness", 0.0, 100.0, 20.0, 1.0),
                                  "paper": ("Paper", 0.0, 100.0, 25.0, 1.0)},
                   "The shot painted in watercolour: soft washes of colour on grained paper"),
    "motion_blur": ("Motion Blur", {"shutter": ("Shutter (frames)", 1.0, 8.0, 2.0, 1.0)},
                    "Each frame mixed evenly with its neighbours, as a longer shutter shows movement: still things "
                    "stay sharp, moving ones smear"),
    "motion_trails": ("Motion Trails", {"length": ("Trail frames", 2.0, 48.0, 12.0, 1.0),
                                        "strength": ("Strength", 0.0, 100.0, 70.0, 1.0)},
                      "Moving things leave fading copies of themselves behind"),
    "collage": ("Video Collage", {"columns": ("Columns", 1.0, 8.0, 2.0, 1.0),
                                  "rows": ("Rows", 1.0, 8.0, 2.0, 1.0),
                                  "column": ("Column", 1.0, 8.0, 1.0, 1.0),
                                  "row": ("Row", 1.0, 8.0, 1.0, 1.0),
                                  "gap": ("Gap", 0.0, 20.0, 2.0, 0.5)},
                "Shrinks the clip into one cell of a grid: clips on several tracks make a collage"),
    "glitch": ("Digital Glitch", {"amount": ("Amount", 0.0, 100.0, 30.0, 1.0),
                                  "strength": ("Strength", 0.0, 100.0, 40.0, 1.0),
                                  "size": ("Block size", 1.0, 20.0, 4.0, 0.5),
                                  "speed": ("Changes a second", 1.0, 30.0, 8.0, 1.0),
                                  "split": ("Color split", 0.0, 5.0, 1.0, 0.1)},
               "Bands of the picture torn sideways with their colours split, new ones every few frames"),
    "ca_removal": ("Chromatic Aberration Removal", {"red": ("Red / cyan", -5.0, 5.0, 0.0, 0.1),
                                                    "blue": ("Blue / yellow", -5.0, 5.0, 0.0, 0.1)},
                   "Puts red and blue back on green where a lens drew them larger or smaller"),
    "false_color": ("False Color", {"mix": ("Mix", 0.0, 100.0, 100.0, 1.0)},
                    "The picture's brightness in bands: crushed blacks, middle grey, a stop over, highlights, clipping"),
    "relight": ("Relight", {"x": ("Light X", -60.0, 60.0, -20.0, 1.0),
                            "y": ("Light Y", -60.0, 60.0, 20.0, 1.0),
                            "radius": ("Spread", 5.0, 150.0, 60.0, 1.0),
                            "intensity": ("Intensity", 0.0, 200.0, 80.0, 1.0),
                            "surface": ("Surface", 0.0, 100.0, 50.0, 1.0),
                            "color": ("Light colour", 0, 0, "#FFE4CC", 0)},
                "A light on the picture: what's near it brighter, edges facing it a little more (from the picture's "
                "own brightness, no depth model)"),
    "sky_replace": ("Sky Replacement", {"threshold": ("Sky brightness", 0.0, 100.0, 70.0, 1.0),
                                        "softness": ("Softness", 0.0, 50.0, 10.0, 1.0),
                                        "horizon": ("Horizon", 5.0, 100.0, 55.0, 1.0),
                                        "top": ("Sky top", 0, 0, "#3A0F24", 0),
                                        "bottom": ("Sky horizon", 0, 0, "#F09A4A", 0),
                                        "mix": ("Mix", 0.0, 100.0, 100.0, 1.0)},
                    "The bright sky above the horizon replaced by a gradient sky (top to horizon colours)"),
    "dehaze": ("Dehaze", {"strength": ("Strength", 0.0, 100.0, 60.0, 1.0),
                           "haze": ("Haze level", 50.0, 100.0, 92.0, 1.0)},
               "Haze, fog and smog lifted: contrast and colour come back to distant parts of the shot"),
    "stylize": ("Stylize", {"levels": ("Colour bands", 2.0, 12.0, 5.0, 1.0),
                            "smooth": ("Smoothing", 0.0, 10.0, 3.0, 1.0),
                            "outline": ("Outlines", 0.0, 100.0, 60.0, 1.0)},
                "A cartoon look: colours flattened into a few bands, dark lines along the edges"),
    "edge_detect": ("Edge Detect", {"strength": ("Strength", 0.0, 100.0, 50.0, 1.0),
                                    "threshold": ("Threshold", 0.0, 100.0, 15.0, 1.0),
                                    "blend": ("Blend", 0.0, 100.0, 0.0, 1.0)},
                    "The outlines of shapes drawn light on black"),
    "jpeg_damage": ("JPEG Damage", {"quality": ("Quality", 0.0, 100.0, 30.0, 1.0),
                                    "block": ("Block size", 4.0, 32.0, 8.0, 1.0)},
                    "Heavy compression: square blocks and banded colours, like a picture saved at a low quality"),
    "dead_pixel": ("Dead Pixel Fixer", {"threshold": ("Threshold", 1.0, 100.0, 15.0, 1.0)},
                   "Stuck or dead single pixels filled in from their neighbours; detail and edges are left alone"),
    "deband": ("Deband", {"strength": ("Strength", 0.0, 100.0, 30.0, 1.0)}, "Smooths steps in skies and gradients"),
    "directional": ("Directional Blur", {"length": ("Length", 0.0, 100.0, 20.0, 1.0),
                                         "angle": ("Angle", -180.0, 180.0, 0.0, 1.0)},
                    "Motion blur along one direction (0 = sideways, 90 = up and down)"),
    "lens_blur": ("Lens Blur", {"radius": ("Radius", 0.0, 100.0, 30.0, 1.0)},
                  "A camera's out-of-focus blur: each point spreads into a round disc, not a soft cloud"),
    "box_blur": ("Box Blur", {"strength": ("Strength", 0.0, 100.0, 10.0, 1.0),
                              "iterations": ("Iterations", 1.0, 5.0, 2.0, 1.0),
                              "ratio": ("Horizontal / Vertical", -100.0, 100.0, 0.0, 1.0)},
                 "Averages the picture in boxes: more iterations soften it more smoothly; the ratio favours one way"),
    "scanlines": ("Scanlines", {"spacing": ("Spacing", 2.0, 40.0, 6.0, 1.0),
                                "thickness": ("Thickness", 1.0, 20.0, 2.0, 1.0),
                                "strength": ("Strength", 0.0, 100.0, 60.0, 1.0)},
                  "Dark lines across the picture, an old screen's look"),
    "aberration": ("Chromatic Aberration", {"amount": ("Amount", 0.0, 40.0, 6.0, 1.0)},
                   "A cheap lens' colour fringes: red and blue pulled apart sideways"),
    "prism_blur": ("Prism Blur", {"blur": ("Blur", 0.0, 100.0, 20.0, 1.0),
                                  "spread": ("Colour spread", 0.0, 40.0, 8.0, 0.5),
                                  "angle": ("Angle", -180.0, 180.0, 0.0, 1.0)},
                   "A soft blur with the colours split apart along an angle, as light through a prism"),
    "lens_correction": ("Lens Correction", {"distortion": ("Distortion", -100.0, 100.0, 0.0, 1.0),
                                            "edges": ("Edge distortion", -100.0, 100.0, 0.0, 1.0),
                                            "x": ("Centre X", -50.0, 50.0, 0.0, 0.5),
                                            "y": ("Centre Y", -50.0, 50.0, 0.0, 0.5)},
                        "Straightens lines a lens bends: positive undoes a wide lens's barrel, negative a long "
                        "lens's pincushion (Edge distortion acts mostly near the corners)"),
    "mirror": ("Mirror", {"axis": ("Axis", 0.0, 1.0, 0.0, 1.0)}, "Flip left-right (axis 0) or upside down (1)"),
    "reframe_360": ("360° Reframe", {"yaw": ("Pan", -180.0, 180.0, 0.0, 1.0),
                                     "pitch": ("Tilt", -90.0, 90.0, 0.0, 1.0),
                                     "roll": ("Roll", -180.0, 180.0, 0.0, 1.0),
                                     "fov": ("Field of view", 20.0, 150.0, 90.0, 1.0)},
                    "Looks around inside 360° (equirectangular) footage: Pan turns right, Tilt looks up, Field of "
                    "view is the width seen, in degrees"),
    "invert": ("Invert", {}, "A negative"),
    "stabilize": ("Stabilizer", {"range": ("Search range", 4.0, 64.0, 16.0, 1.0)}, "Steadies shaky footage"),
    "chroma_key": ("Chroma Key", {"color": ("Key colour", 0, 0, "#00FF00", 0),
                                  "similarity": ("Similarity", 1.0, 100.0, 20.0, 1.0),
                                  "blend": ("Blend", 0.0, 100.0, 5.0, 1.0),
                                  # Resolve's keyer Despill: the screen's colour taken out of what's left (edges, hair)
                                  "despill": ("Despill", 0.0, 100.0, 0.0, 1.0)},
                   "Makes a green / blue screen see-through"),
    "shape_mask": ("Shape Mask", {"shape": ("Rectangle", 0.0, 1.0, 0.0, 1.0),
                                  "x": ("Center X", -100.0, 100.0, 0.0, 1.0),
                                  "y": ("Center Y", -100.0, 100.0, 0.0, 1.0),
                                  "width": ("Width", 1.0, 400.0, 60.0, 1.0),
                                  "height": ("Height", 1.0, 400.0, 60.0, 1.0),
                                  "angle": ("Angle", -180.0, 180.0, 0.0, 1.0),
                                  "softness": ("Softness", 0.0, 100.0, 5.0, 1.0),
                                  "invert": ("Invert", 0.0, 1.0, 0.0, 1.0)},
                   "Keeps the picture inside an ellipse or rectangle (Invert: outside it); the rest is see-through"),
    "magic_mask": ("Magic Mask", {"x": ("Center X", -100.0, 100.0, 0.0, 1.0),
                                  "y": ("Center Y", -100.0, 100.0, 0.0, 1.0),
                                  "tolerance": ("Tolerance", 1.0, 100.0, 25.0, 1.0),
                                  "softness": ("Softness", 0.0, 100.0, 20.0, 1.0),
                                  "track": ("Track", 0.0, 1.0, 1.0, 1.0),
                                  "invert": ("Invert", 0.0, 1.0, 0.0, 1.0)},
                   "Keeps the thing under the point (the patch of its colour joined to it), followed through the shot; "
                   "the rest is see-through (by colour, no trained model)"),
    "color_palette": ("Color Palette", {"colors": ("Colors", 2.0, 8.0, 5.0, 1.0),
                                        "position": ("Position", 0.0, 3.0, 0.0, 1.0),
                                        "size": ("Size", 2.0, 30.0, 10.0, 1.0),
                                        "every": ("Update", 1.0, 50.0, 12.0, 1.0)},
                      "Shows the picture's main colours as a strip of swatches (Position: bottom, top, left, right; "
                      "Update: every this many frames)"),
    "object_removal": ("Object Removal", {"x": ("Center X", -100.0, 100.0, 0.0, 1.0),
                                          "y": ("Center Y", -100.0, 100.0, 0.0, 1.0),
                                          "width": ("Width", 1.0, 400.0, 30.0, 1.0),
                                          "height": ("Height", 1.0, 400.0, 30.0, 1.0),
                                          "softness": ("Softness", 0.0, 100.0, 20.0, 1.0)},
                       "Paints out whatever passes through the box with the background the rest of the clip shows "
                       "there (a camera on a tripod; no trained model)"),
    "corner_pin": ("Corner Pin", {f"{c}_{a}": (f"{n} {a.upper()}", -100.0, 100.0, 0.0, 1.0)
                                  for c, n in (("tl", "Top left"), ("tr", "Top right"), ("bl", "Bottom left"),
                                               ("br", "Bottom right")) for a in ("x", "y")},
                   "Moves each corner of the picture (percent of the frame) to fit it onto a screen or a sign"),
    "transform_fx": ("Transform", {"zoom": ("Zoom", 10.0, 400.0, 100.0, 1.0),
                                   "x": ("Pan", -100.0, 100.0, 0.0, 0.5),
                                   "y": ("Tilt", -100.0, 100.0, 0.0, 0.5),
                                   "angle": ("Rotate", -180.0, 180.0, 0.0, 0.5),
                                   "edges": ("Edges", 0.0, 3.0, 0.0, 1.0)},
                     "A second zoom, pan, tilt and turn among the effects; Edges: 0 see-through, 1 stretch the edge, "
                     "2 repeat, 3 mirror"),
    "halftone": ("Halftone", {"size": ("Dot size % of height", 0.5, 10.0, 2.0, 0.1),
                              "angle": ("Angle", -90.0, 90.0, 45.0, 1.0),
                              "color": ("Color (0 black ink, 1 per channel)", 0.0, 1.0, 0.0, 1.0),
                              "mix": ("Mix", 0.0, 100.0, 100.0, 1.0)},
                 "Printed dots on paper: darker places get bigger dots on a turned grid"),
    "warper": ("Warper", {
                         "x1": ("Pin 1 X", -50.0, 50.0, -25.0, 0.5),
                         "y1": ("Pin 1 Y", -50.0, 50.0, 0.0, 0.5),
                         "dx1": ("Pin 1 move X", -50.0, 50.0, 0.0, 0.5),
                         "dy1": ("Pin 1 move Y", -50.0, 50.0, 0.0, 0.5),
                         "x2": ("Pin 2 X", -50.0, 50.0, 0.0, 0.5),
                         "y2": ("Pin 2 Y", -50.0, 50.0, 0.0, 0.5),
                         "dx2": ("Pin 2 move X", -50.0, 50.0, 0.0, 0.5),
                         "dy2": ("Pin 2 move Y", -50.0, 50.0, 0.0, 0.5),
                         "x3": ("Pin 3 X", -50.0, 50.0, 25.0, 0.5),
                         "y3": ("Pin 3 Y", -50.0, 50.0, 0.0, 0.5),
                         "dx3": ("Pin 3 move X", -50.0, 50.0, 0.0, 0.5),
                         "dy3": ("Pin 3 move Y", -50.0, 50.0, 0.0, 0.5),
                         "reach": ("Reach % of height", 2.0, 100.0, 25.0, 0.5)},
               "Pins that pull the picture: each pin's point moves by its move, the picture round it following "
               "within Reach (positions in % of the frame from the middle, Y up)"),
    "despill": ("Despill", {"screen": ("Screen (0 green, 1 blue)", 0.0, 1.0, 0.0, 1.0),
                            "method": ("Limit (0 average, 1 double, 2 the larger)", 0.0, 2.0, 0.0, 1.0),
                            "amount": ("Amount", 0.0, 100.0, 100.0, 1.0),
                            "keep": ("Keep brightness", 0.0, 1.0, 1.0, 1.0)},
                "Takes the screen's colour cast off what's left after a key: the screen's channel is held down to "
                "a limit made from the other two"),
    "mirrors": ("Mirrors", {"angle": ("Angle", -180.0, 180.0, 0.0, 1.0),
                            "x": ("Position X", -50.0, 50.0, 0.0, 0.5),
                            "y": ("Position Y", -50.0, 50.0, 0.0, 0.5)},
                "Reflects one side of the picture onto the other across a line (Angle 0: the right side kept)"),
    "cst": ("Color Space Transform", {"input": ("Input 1 S-Log3 2 V-Log 3 LogC3", 1.0, 3.0, 1.0, 1.0),
                                      "tone": ("Tone mapping", 0.0, 1.0, 1.0, 1.0)},
            "A camera's log picture turned into Rec.709 / Gamma 2.4 (1 Sony S-Log3, 2 Panasonic V-Log, 3 ARRI LogC3); "
            "Tone mapping 1 rolls the highlights off, 0 clips them"),
    "aces": ("ACES Transform", {"input": ("Input 1 ACEScct 2 ACEScc 3 ACEScg 4 ACES2065-1", 1.0, 4.0, 1.0, 1.0),
                                "exposure": ("Exposure (stops)", -4.0, 4.0, 0.0, 0.1)},
             "ACES footage (ACEScct, ACEScc, ACEScg or ACES2065-1) shown as Rec.709 through a filmic tone curve "
             "fitted to ACES's own rendering"),
    "keyer_3d": ("3D Keyer", {"color": ("Key colour", 0, 0, "#00FF00", 0),
                               "range": ("Range", 1.0, 100.0, 20.0, 1.0),
                               "softness": ("Softness", 0.0, 100.0, 10.0, 1.0),
                               "luma": ("Luma weight", 0.0, 100.0, 30.0, 1.0),
                               "invert": ("Invert", 0.0, 1.0, 0.0, 1.0)},
                 "Keys out the colours near a key colour in 3D colour space (light and shade of it too)"),
    "delta_key": ("Delta Keyer", {"color": ("Screen colour", 0, 0, "#00FF00", 0),
                                  "gain": ("Gain", 0.0, 200.0, 100.0, 1.0),
                                  "balance": ("Balance", 0.0, 100.0, 50.0, 1.0),
                                  "clean_black": ("Clean black", 0.0, 100.0, 0.0, 1.0),
                                  "clean_white": ("Clean white", 0.0, 100.0, 0.0, 1.0),
                                  "despill": ("Spill removal", 0.0, 100.0, 100.0, 1.0),
                                  "invert": ("Invert", 0.0, 1.0, 0.0, 1.0)},
                  "Fusion's Delta Keyer: a green or blue screen keyed by how much its colour stands above the other two, "
                  "with clean-up and the screen's spill taken off what stays"),
    "hsl_key": ("HSL Keyer", {"hue": ("Hue", 0.0, 360.0, 120.0, 1.0),
                              "width": ("Hue width", 5.0, 360.0, 60.0, 1.0),
                              "sat_low": ("Saturation low", 0.0, 100.0, 25.0, 1.0),
                              "lum_low": ("Luminance low", 0.0, 100.0, 5.0, 1.0),
                              "lum_high": ("Luminance high", 0.0, 100.0, 95.0, 1.0),
                              "softness": ("Softness", 0.0, 100.0, 10.0, 1.0),
                              "invert": ("Invert", 0.0, 1.0, 0.0, 1.0)},
                "Keys out the colours inside a hue, saturation and luminance range (Invert keeps only them)"),
    "luma_key": ("Luma Keyer", {"level": ("Luma", 0.0, 100.0, 0.0, 1.0),
                                "range": ("Range", 1.0, 100.0, 15.0, 1.0),
                                "softness": ("Softness", 0.0, 100.0, 5.0, 1.0)},
                 "Makes one brightness see-through: 0 keys out black (Luma), 100 white"),
    "matte": ("Alpha Matte Shrink and Grow", {"amount": ("Amount", -100.0, 100.0, -20.0, 1.0)},
              "After a keyer: pulls the see-through edge in (below 0) to lose a fringe, or pushes it out (above 0)"),
    "patch": ("Patch Replacer", {"x": ("Target X", -50.0, 50.0, 0.0, 0.5),
                                 "y": ("Target Y", -50.0, 50.0, 0.0, 0.5),
                                 "size": ("Size", 1.0, 50.0, 12.0, 0.5),
                                 "src_x": ("Source X", -50.0, 50.0, 15.0, 0.5),
                                 "src_y": ("Source Y", -50.0, 50.0, 0.0, 0.5),
                                 "softness": ("Softness", 0.0, 100.0, 30.0, 1.0)},
              "Covers a blemish, a sign or a sensor spot with a round patch copied from a clean place nearby"),
    "shake": ("Camera Shake", {"amount": ("Amount", 0.0, 100.0, 30.0, 1.0),
                               "speed": ("Speed", 1.0, 100.0, 40.0, 1.0),
                               "rotation": ("Rotation", 0.0, 100.0, 20.0, 1.0)},
              "A hand-held wobble: the picture drifts and turns a little, zoomed in so no edge shows"),
    "color_stab": ("Color Stabilizer", {"strength": ("Strength", 0.0, 100.0, 100.0, 1.0),
                                        "smooth": ("Smoothing", 3.0, 250.0, 50.0, 1.0),
                                        "brightness": ("Brightness too", 0.0, 1.0, 1.0, 1.0)},
                   "Evens out colour and brightness drifting from frame to frame"),
    "deflicker": ("Deflicker", {"strength": ("Strength", 0.0, 100.0, 100.0, 1.0),
                                "smooth": ("Smoothing", 3.0, 49.0, 9.0, 2.0)},
                  "Evens out brightness that jumps from frame to frame (lamps, time-lapses)"),
    "flicker": ("Flicker Addition", {"amount": ("Amount", 0.0, 100.0, 30.0, 1.0),
                                     "speed": ("Speed", 1.0, 100.0, 60.0, 1.0)},
                "Brightness that wavers like old film or a failing lamp"),
    "stop_motion": ("Stop Motion", {"frames": ("Hold Frames", 2.0, 24.0, 4.0, 1.0)},
                    "Every frame held for a few: the jerky look of animation shot on twos and fours"),
    "emboss": ("Emboss", {"strength": ("Strength", 0.0, 100.0, 50.0, 1.0)},
               "Grey relief: edges raised and lit from the top left"),
    "drop_shadow": ("Drop Shadow", {"strength": ("Strength", 0.0, 100.0, 70.0, 1.0),
                                    "distance": ("Distance", 0.0, 100.0, 25.0, 1.0),
                                    "angle": ("Angle", -180.0, 180.0, -45.0, 1.0),
                                    "softness": ("Softness", 0.0, 100.0, 30.0, 1.0)},
                    "A soft shadow behind a resized, moved or cropped picture, on what's under it"),
    "lens_reflections": ("Lens Reflections", {"threshold": ("Threshold", 0.0, 100.0, 70.0, 1.0),
                                              "brightness": ("Brightness", 0.0, 200.0, 60.0, 1.0),
                                              "softness": ("Softness", 0.0, 100.0, 40.0, 1.0)},
                         "Ghosts of the brightest lights mirrored across the frame, as a lens' inner reflections"),
    "aperture": ("Aperture Diffraction", {"threshold": ("Threshold", 0.0, 100.0, 75.0, 1.0),
                                          "brightness": ("Brightness", 0.0, 200.0, 100.0, 1.0),
                                          "length": ("Ray Length", 1.0, 100.0, 40.0, 1.0),
                                          "blades": ("Iris Blades", 3.0, 12.0, 6.0, 1.0),
                                          "rotation": ("Rotation", -180.0, 180.0, 0.0, 1.0)},
                 "Star-shaped streaks from the brightest lights, as a camera's iris blades draw them"),
    "glow": ("Glow", {"threshold": ("Threshold", 0.0, 99.0, 70.0, 1.0),
                      "spread": ("Spread", 1.0, 100.0, 20.0, 1.0),
                      "gain": ("Gain", 0.0, 300.0, 100.0, 1.0)},
             "A soft halo around the brightest parts of the picture"),
    "halation": ("Halation", {"threshold": ("Threshold", 0.0, 99.0, 75.0, 1.0),
                              "spread": ("Spread", 1.0, 100.0, 30.0, 1.0),
                              "amount": ("Amount", 0.0, 200.0, 60.0, 1.0),
                              "hue": ("Hue", 0.0, 60.0, 12.0, 1.0)},
                 "Film's red-orange fringe bleeding around the brightest parts of the picture"),
    "film_look": ("Film Look Creator", {"fade": ("Fade", 0.0, 100.0, 15.0, 1.0),
                                        "halation": ("Halation", 0.0, 100.0, 30.0, 1.0),
                                        "bloom": ("Bloom", 0.0, 100.0, 20.0, 1.0),
                                        "grain": ("Grain", 0.0, 100.0, 20.0, 1.0),
                                        "vignette": ("Vignette", 0.0, 100.0, 30.0, 1.0),
                                        "weave": ("Gate Weave", 0.0, 100.0, 10.0, 1.0)},
                  "A film print's look in one: lifted blacks, halation, bloom, grain, vignette and gate weave"),
    "waviness": ("Waviness", {"amount": ("Amount", 0.0, 100.0, 30.0, 1.0),
                              "wavelength": ("Wavelength", 2.0, 100.0, 25.0, 1.0),
                              "speed": ("Speed", -10.0, 10.0, 1.0, 0.1),
                              "angle": ("Angle", -90.0, 90.0, 0.0, 1.0)},
                 "Bends the picture in waves running across it (0 = rows shift sideways)"),
    "ripples": ("Ripples", {"amount": ("Amount", 0.0, 100.0, 30.0, 1.0),
                            "wavelength": ("Wavelength", 2.0, 100.0, 12.0, 1.0),
                            "speed": ("Speed", -10.0, 10.0, 1.0, 0.1),
                            "x": ("Centre X", -50.0, 50.0, 0.0, 1.0),
                            "y": ("Centre Y", -50.0, 50.0, 0.0, 1.0)},
                "Rings spreading out from a point, as on water"),
    "zoom_blur": ("Zoom Blur", {"amount": ("Amount", 0.0, 100.0, 30.0, 1.0),
                                "x": ("Centre X", -50.0, 50.0, 0.0, 1.0),
                                "y": ("Centre Y", -50.0, 50.0, 0.0, 1.0)},
                  "Streaks the picture towards a point, as a fast zoom during the exposure"),
    "light_rays": ("Light Rays", {"threshold": ("Threshold", 0.0, 99.0, 70.0, 1.0),
                                  "length": ("Ray length", 0.0, 100.0, 50.0, 1.0),
                                  "brightness": ("Brightness", 0.0, 400.0, 150.0, 1.0),
                                  "x": ("Centre X", -50.0, 50.0, 0.0, 1.0),
                                  "y": ("Centre Y", -50.0, 50.0, 0.0, 1.0)},
                   "Rays of light streaming from the bright parts, away from a point"),
    "radial_blur": ("Radial Blur", {"angle": ("Angle", 0.0, 45.0, 10.0, 0.5),
                                    "x": ("Centre X", -50.0, 50.0, 0.0, 1.0),
                                    "y": ("Centre Y", -50.0, 50.0, 0.0, 1.0)},
                    "Blurs the picture around a point, as a fast spin during the exposure"),
    "vortex": ("Vortex", {"angle": ("Angle", -720.0, 720.0, 180.0, 1.0),
                          "size": ("Size", 5.0, 100.0, 40.0, 1.0),
                          "x": ("Centre X", -50.0, 50.0, 0.0, 1.0),
                          "y": ("Centre Y", -50.0, 50.0, 0.0, 1.0)},
               "Twists the picture around a point, most at the centre (Size = the circle's radius)"),
    "blanking_fill": ("Blanking Fill", {"blur": ("Blur", 0.0, 100.0, 60.0, 1.0),
                                        "brightness": ("Brightness", 0.0, 100.0, 70.0, 1.0)},
                      "Fills the black bars beside a picture of another shape (a phone's tall video) with a blurred, "
                      "enlarged copy of it; Fit clips only"),
    "kaleidoscope": ("Kaleidoscope", {"segments": ("Segments", 2.0, 16.0, 6.0, 1.0),
                                      "angle": ("Angle", -180.0, 180.0, 0.0, 1.0),
                                      "x": ("Centre X", -50.0, 50.0, 0.0, 1.0),
                                      "y": ("Centre Y", -50.0, 50.0, 0.0, 1.0)},
                     "Mirrored slices around a point, as in a kaleidoscope (Angle turns the mirrors)"),
    "dent": ("Dent", {"amount": ("Amount", -100.0, 100.0, 50.0, 1.0),
                      "size": ("Size", 5.0, 100.0, 40.0, 1.0),
                      "x": ("Centre X", -50.0, 50.0, 0.0, 1.0),
                      "y": ("Centre Y", -50.0, 50.0, 0.0, 1.0)},
             "Bulges the picture out inside a circle (below 0 it pinches in)"),
    "tilt_shift": ("Tilt-Shift Blur", {"blur": ("Blur", 0.0, 100.0, 40.0, 1.0),
                                       "position": ("Position", 0.0, 100.0, 50.0, 1.0),
                                       "size": ("Focus band", 0.0, 100.0, 30.0, 1.0),
                                       "softness": ("Softness", 0.0, 100.0, 30.0, 1.0),
                                       "angle": ("Angle", -90.0, 90.0, 0.0, 1.0)},
                   "A sharp band with the rest blurred: a miniature look"),
}
ORDER = list(EFFECTS)

# Resolve's Fairlight FX on a sound clip: echo, reverb and modulation are SoX effects run by MLT's `sox` filter (the
# AUDIO page's EQ engine), the gate FFmpeg's agate (as the page's compressor is acompressor: SoX's compand changes
# nothing in MLT). SoX's `pitch` changes the length and plays silence in MLT, and MLT's rubberband filter isn't in
# every engine, so there's no pitch effect.
# Fairlight's Graphic EQ: ten octave bands, each a SoX equalizer one octave wide
GEQ_BANDS = (31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
GEQ_RANGE = 12.0


def geq_key(hz: int) -> str:
    return f"b{hz}" if hz < 1000 else f"b{hz // 1000}k"


def geq_label(hz: int) -> str:
    return (f"{hz} Hz" if hz < 1000 else f"{hz // 1000} kHz") + " dB"


AUDIO_EFFECTS: dict[str, tuple[str, dict, str]] = {
    "echo": ("Echo", {"delay": ("Delay ms", 20.0, 1000.0, 250.0, 10.0),
                      "feedback": ("Decay", 0.0, 90.0, 40.0, 1.0),
                      "mix": ("Wet", 0.0, 100.0, 50.0, 1.0)}, "Repeats of the sound, each quieter"),
    "reverb": ("Reverb", {"amount": ("Reverberance", 0.0, 100.0, 50.0, 1.0),
                          "room": ("Room size", 0.0, 100.0, 60.0, 1.0),
                          "wet": ("Wet dB", -20.0, 6.0, -6.0, 0.5)}, "The sound in a room"),
    "tremolo": ("Modulation", {"speed": ("Speed Hz", 0.1, 20.0, 5.0, 0.1),
                               "depth": ("Depth", 0.0, 100.0, 50.0, 1.0)}, "The level rising and falling"),
    "gate": ("Noise Gate", {"threshold": ("Threshold dB", -80.0, -10.0, -45.0, 1.0),
                            "release": ("Release ms", 10.0, 1000.0, 150.0, 10.0)},
             "Silences what's quieter than the threshold (hiss between words)"),
    "expander": ("Expander", {"threshold": ("Threshold dB", -80.0, 0.0, -40.0, 1.0),
                                "ratio": ("Ratio", 1.0, 10.0, 2.0, 0.5),
                                "range": ("Range dB", 0.0, 80.0, 20.0, 1.0),
                                "release": ("Release ms", 1.0, 20.0, 10.0, 1.0)},
                 "Quieter parts turned further down (Ratio), by no more than Range: room noise softened, not cut"),
    "filter": ("Filter", {"low_cut": ("Low cut Hz", 20.0, 2000.0, 80.0, 5.0),
                          "high_cut": ("High cut Hz", 1000.0, 20000.0, 20000.0, 100.0)},
               "Cuts rumble below and hiss above (20 Hz / 20 kHz = off)"),
    "compressor": ("Compressor", {"threshold": ("Threshold dB", -60.0, 0.0, -20.0, 1.0),
                                  "ratio": ("Ratio", 1.0, 20.0, 4.0, 0.5),
                                  "attack": ("Attack ms", 1.0, 200.0, 20.0, 1.0),
                                  "release": ("Release ms", 10.0, 1000.0, 250.0, 10.0),
                                  "makeup": ("Make-up dB", 0.0, 24.0, 0.0, 0.5)},
                   "Evens out loud and quiet parts"),
    "graphic_eq": ("Graphic EQ", {geq_key(f): (geq_label(f), -GEQ_RANGE, GEQ_RANGE, 0.0, 0.5) for f in GEQ_BANDS},
                   "Ten octave bands, 31 Hz to 16 kHz, each turned up or down"),
    "vocal": ("Vocal Channel", {"low_cut": ("Low cut Hz", 20.0, 300.0, 80.0, 5.0),
                                "warmth": ("Warmth dB", -12.0, 12.0, 0.0, 0.5),
                                "presence": ("Presence dB", -12.0, 12.0, 3.0, 0.5),
                                "compress": ("Compression", 0.0, 100.0, 30.0, 1.0)},
              "A voice's channel strip: rumble cut, warmth, presence and gentle compression"),
    "leveler": ("Dialogue Leveler", {"target": ("Target dBFS", -40.0, -6.0, -18.0, 0.5),
                                     "boost": ("Max boost dB", 0.0, 24.0, 12.0, 0.5),
                                     "cut": ("Max cut dB", 0.0, 24.0, 12.0, 0.5),
                                     "floor": ("Silence below dBFS", -80.0, -20.0, -50.0, 1.0),
                                     "smooth": ("Smoothing ms", 0.0, 2000.0, 300.0, 10.0)},
                "Quiet words up and loud ones down towards one level"),
    "multiband": ("Multiband Compressor", {"low_threshold": ("Low dB", -60.0, 0.0, -20.0, 0.5),
                                           "mid_threshold": ("Mid dB", -60.0, 0.0, -20.0, 0.5),
                                           "high_threshold": ("High dB", -60.0, 0.0, -20.0, 0.5),
                                           "ratio": ("Ratio", 1.0, 20.0, 3.0, 0.1),
                                           "low_cross": ("Low / Mid Hz", 40.0, 1000.0, 200.0, 10.0),
                                           "high_cross": ("Mid / High Hz", 1000.0, 12000.0, 3000.0, 50.0)},
                  "Three compressors, one per band (low, mid, high), so a boomy low end comes down without the voice"),
    "dialogue": ("Dialogue Processor", {"rumble": ("De-rumble Hz", 20.0, 200.0, 80.0, 5.0),
                                        "deess": ("De-ess", 0.0, 100.0, 40.0, 1.0),
                                        "expand": ("Expand", 0.0, 100.0, 30.0, 1.0),
                                        "compress": ("Compress", 0.0, 100.0, 40.0, 1.0),
                                        "makeup": ("Make-up dB", 0.0, 12.0, 3.0, 0.5)},
                 "Fairlight's dialogue strip in one: rumble cut, harsh s sounds down, room noise softened between "
                 "words, the voice evened and lifted"),
    "deesser": ("De-Esser", {"frequency": ("Frequency Hz", 3000.0, 12000.0, 6000.0, 50.0),
                             "threshold": ("Threshold dB", -60.0, 0.0, -30.0, 0.5),
                             "ratio": ("Ratio", 1.0, 20.0, 6.0, 0.1)},
                "Turns down harsh s and sh sounds: only what's above the frequency is compressed, the voice stays"),
    "stereo_fixer": ("Stereo Fixer", {"mapping": ("Channels (L/R, R/L, L/L, R/R, mono)", 0.0, 4.0, 0.0, 1.0),
                                      "invert_left": ("Invert left", 0.0, 1.0, 0.0, 1.0),
                                      "invert_right": ("Invert right", 0.0, 1.0, 0.0, 1.0)},
                     "Swaps, copies or folds the two channels, and turns either one upside down (out of phase)"),
    "lofi": ("Lo-Fi", {"bits": ("Bit depth", 1.0, 16.0, 8.0, 1.0),
                       "rate": ("Sample rate Hz", 1000.0, 48000.0, 11025.0, 25.0)},
             "Fewer bits and a lower sample rate: the grit of early samplers, games and phone lines"),
    "autopan": ("Auto Pan", {"rate": ("Rate Hz", 0.05, 10.0, 0.5, 0.05),
                             "depth": ("Depth %", 0.0, 100.0, 100.0, 1.0)},
                "Moves the sound from side to side and back, again and again"),
    "ring": ("Ring Modulator", {"frequency": ("Frequency Hz", 20.0, 2000.0, 440.0, 1.0),
                                "mix": ("Mix %", 0.0, 100.0, 100.0, 1.0)},
             "Multiplies the sound by a tone: metallic, robotic voices and bell-like clangs"),
    "pitch": ("Pitch", {"semitones": ("Semitones", -24.0, 24.0, 0.0, 1.0),
                        "cents": ("Cents", -100.0, 100.0, 0.0, 1.0)},
              "Moves the pitch up or down and keeps the length: on a clip, or on a whole track as Track FX"),
    "vibrato": ("Vibrato", {"rate": ("Rate Hz", 0.5, 20.0, 5.0, 0.5),
                            "depth": ("Depth %", 0.0, 100.0, 30.0, 1.0)},
                "The pitch wavers up and down, as a singer's or a worn tape's"),
    "soft_clip": ("Soft Clipper", {"threshold": ("Threshold dB", -30.0, 0.0, -6.0, 0.5),
                                   "output": ("Output dB", -12.0, 12.0, 0.0, 0.5)},
                  "Rounds loud peaks off under the threshold, as tape and valves do; quiet sound passes"),
    "limiter": ("Limiter", {"ceiling": ("Ceiling dB", -30.0, 0.0, -1.0, 0.5),
                            "gain": ("Input gain dB", 0.0, 24.0, 0.0, 0.5),
                            "release": ("Release ms", 1.0, 1000.0, 50.0, 1.0)},
                "Never louder than the ceiling: peaks are held down"),
    "chorus": ("Chorus", {"depth": ("Depth ms", 1.0, 10.0, 2.0, 0.5),
                          "speed": ("Speed Hz", 0.1, 5.0, 0.25, 0.05),
                          "mix": ("Wet", 0.0, 100.0, 40.0, 1.0)}, "A fuller sound, as if doubled"),
    "flanger": ("Flanger", {"depth": ("Depth ms", 0.0, 10.0, 2.0, 0.5),
                            "speed": ("Speed Hz", 0.1, 10.0, 0.5, 0.1),
                            "feedback": ("Feedback", -95.0, 95.0, 0.0, 1.0),
                            "mix": ("Wet", 0.0, 100.0, 71.0, 1.0)}, "A sweeping, jet-like sound"),
    "phaser": ("Phaser", {"delay": ("Delay ms", 0.1, 5.0, 3.0, 0.1),
                          "feedback": ("Feedback", 10.0, 50.0, 40.0, 1.0),
                          "speed": ("Speed Hz", 0.1, 2.0, 0.5, 0.05)}, "A soft, swirling sweep"),
    "distortion": ("Distortion", {"drive": ("Drive", 0.0, 100.0, 20.0, 1.0),
                                  "colour": ("Colour", 0.0, 100.0, 20.0, 1.0),
                                  "output": ("Output dB", -30.0, 0.0, -12.0, 0.5)},
                   "Overdriven, crunchy sound"),
    "width": ("Stereo Width", {"width": ("Width %", 0.0, 200.0, 100.0, 1.0)},
              "0 % = mono, 100 % = as recorded, 200 % = twice as wide (the left / right difference scaled)"),
}
AUDIO_ORDER = list(AUDIO_EFFECTS)
ALL = {**EFFECTS, **AUDIO_EFFECTS}


def pitch_fx_scale(e: dict) -> float:
    """The Pitch effect's frequency ratio: 2 ^ ((semitones + cents / 100) / 12), semitones whole; 1.0 = untouched
    (the effect is then left out)."""
    semi = max(-24, min(24, round(float(e.get("semitones") or 0))))
    cents = max(-100.0, min(100.0, float(e.get("cents") or 0)))
    if not semi and abs(cents) < 0.5:
        return 1.0
    return 2 ** ((semi + cents / 100) / 12)


def is_audio(kind: str) -> bool:
    return kind in AUDIO_EFFECTS


def name(kind: str) -> str:
    return ALL[kind][0]


def params(kind: str) -> dict:
    return ALL[kind][1]


def new(kind: str) -> dict:
    if kind not in ALL:
        raise EditError(f"There's no effect called {kind}.")
    return {"kind": kind, "on": True, **{k: p[3] for k, p in params(kind).items()}}


def of(clip) -> list[dict]:
    """The clip's effects, each with every parameter (defaults filled in for older ones)."""
    out = []
    for e in clip.props.get("fx") or ():
        if e.get("kind") in ALL:
            out.append({**new(e["kind"]), **e})
    return out


# ------------------------------------------------------------------ edits (through the window's `edit`)
def _video_clip(p, clip_id, kind: str | None = None):
    """The clip an effect is on or goes on: video effects on video clips, audio effects on sound clips (kind None:
    an effect already on the clip, so either)."""
    track = next((t for t in p.tracks if t.id == clip_id), None)
    if track is not None:                    # Fairlight's track FX: an audio track holds a list of its own
        if track.kind != "audio":
            raise EditError("Only audio tracks have track effects.")
        if kind is not None and not is_audio(kind):
            raise EditError(f"{name(kind)} is a video effect: track effects are audio effects.")
        if kind == "leveler":
            raise EditError("The Dialogue Leveler goes on clips: it reads each clip's own sound.")
        return track
    t, c = p.find(clip_id)
    want = ("video", "audio") if kind is None else ("audio",) if is_audio(kind) else ("video",)
    if t.kind not in want:
        if kind is None:
            raise EditError("Captions have no effects.")
        if is_audio(kind):
            raise EditError(f"{name(kind)} is an audio effect: it goes on a sound clip.")
        raise EditError(f"{name(kind)} is a video effect: it goes on a video clip (the picture).")
    p._writable(t)
    return c


def add(p, clip_id: str, kind: str) -> int:
    """Put an effect on the clip, after the ones it has. Returns its place."""
    if kind not in ALL:
        raise EditError(f"There's no effect called {kind}.")
    c = _video_clip(p, clip_id, kind)
    fx = list(c.props.get("fx") or ())
    fx.append(new(kind))
    c.props["fx"] = fx
    return len(fx) - 1


def change(p, clip_id: str, index: int, **values) -> None:
    c = _video_clip(p, clip_id)
    fx = [dict(e) for e in c.props.get("fx") or ()]
    if not 0 <= index < len(fx):
        raise EditError("That effect isn't on the clip any more.")
    kind = fx[index]["kind"]
    for k, v in values.items():
        if k == "on":
            fx[index]["on"] = bool(v)
            continue
        if k not in params(kind):
            raise EditError(f"{name(kind)} has no setting called {k}.")
        label, lo, hi, _d, _s = params(kind)[k]
        if isinstance(lo, (int, float)) and lo != hi:
            v = max(lo, min(hi, float(v)))
        fx[index][k] = v
    c.props["fx"] = fx


def set_all(p, target: str, effects) -> None:
    """Replace a clip's or an audio track's effects with `effects` (each checked: known kind, settings clamped)."""
    holder = _video_clip(p, target)
    out = []
    for e in effects:
        kind = e.get("kind")
        _video_clip(p, target, kind) if kind in ALL else None
        d = new(kind)
        for k, v in e.items():
            if k == "on":
                d["on"] = bool(v)
            elif k in params(kind):
                lo, hi = params(kind)[k][1:3]
                d[k] = max(lo, min(hi, float(v))) if isinstance(lo, (int, float)) and lo != hi else v
        out.append(d)
    if out:
        holder.props["fx"] = out
    else:
        holder.props.pop("fx", None)


def remove(p, clip_id: str, index: int) -> None:
    c = _video_clip(p, clip_id)
    fx = list(c.props.get("fx") or ())
    if not 0 <= index < len(fx):
        raise EditError("That effect isn't on the clip any more.")
    del fx[index]
    if fx:
        c.props["fx"] = fx
    else:
        c.props.pop("fx", None)
    _renumber_keys(c, {i: (i if i < index else i - 1) for i in range(len(fx) + 1) if i != index})


def move(p, clip_id: str, index: int, to: int) -> None:
    """Change an effect's place in the order (they run top to bottom)."""
    c = _video_clip(p, clip_id)
    fx = list(c.props.get("fx") or ())
    if not 0 <= index < len(fx):
        raise EditError("That effect isn't on the clip any more.")
    order = list(range(len(fx)))
    e = fx.pop(index)
    o = order.pop(index)
    to = max(0, min(len(fx), to))
    fx.insert(to, e)
    order.insert(to, o)
    c.props["fx"] = fx
    _renumber_keys(c, {old: new for new, old in enumerate(order)})


def _renumber_keys(c, mapping: dict) -> None:
    """Effect keys follow their effect when the list changes: `mapping` = old index -> new (missing = gone)."""
    from . import keys
    ks = dict(c.props.get("keys") or {})
    out = {}
    for name, v in ks.items():
        k = keys.effect_key(name)
        if k is None:
            out[name] = v
        elif k[0] in mapping:
            out[keys.effect_name(mapping[k[0]], k[1])] = v
    if out:
        c.props["keys"] = out
    else:
        c.props.pop("keys", None)


# ------------------------------------------------------------------ what build.py runs
def _rgb(color: str) -> str:
    return "0x" + color.lstrip("#")[:6].upper()


MB_ATTACK = 0.001       # s: slower attacks barely act through MLT (Vocal Channel's lesson: each frame starts afresh)
MB_DECAY = 0.1
MB_KNEE = 6.0           # dB
MB_TOP = 23000          # Hz: the last band's crossover (mcompand wants one per band)


def multiband_args(e: dict) -> str:
    """FFmpeg's mcompand bands "attack,decay knee in/out,... crossover", joined by " | ": each band a transfer curve
    that is 1 : 1 up to its threshold and Ratio : 1 above it."""
    def band(t: float, cross: float) -> str:
        top = t + (0 - t) / e["ratio"]
        return f"{MB_ATTACK},{MB_DECAY} {MB_KNEE:g} -90/-90,{t:.1f}/{t:.1f},0/{top:.2f} {cross:.0f}"
    low = min(e["low_cross"], e["high_cross"] - 100)
    return " | ".join((band(e["low_threshold"], low), band(e["mid_threshold"], e["high_cross"]),
                       band(e["high_threshold"], MB_TOP)))


def deesser_args(e: dict) -> str:
    """FFmpeg's mcompand for the De-Esser: two bands split at Frequency, the low one passed 1 : 1, the high one
    compressed Ratio : 1 above Threshold (the Multiband Compressor's band, its fast attack)."""
    t = e["threshold"]
    top = t + (0 - t) / e["ratio"]
    low = f"{MB_ATTACK},{MB_DECAY} {MB_KNEE:g} -90/-90,0/0 {e['frequency']:.0f}"
    high = f"{MB_ATTACK},{MB_DECAY} {MB_KNEE:g} -90/-90,{t:.1f}/{t:.1f},0/{top:.2f} {MB_TOP}"
    return f"{low} | {high}"


DIALOGUE_DEESS = (-20.0, -45.0)          # De-ess 0 -> 100 %: the de-esser's threshold from here to there
DIALOGUE_DEESS_RATIO = 6.0
DIALOGUE_DEESS_HZ = 5500.0
DIALOGUE_EXPAND = (-50.0, 12.0)          # Expand: threshold, the most Range (dB) at 100 %
DIALOGUE_COMPRESS = (-24.0, 6.0)         # Compress: threshold, the highest ratio at 100 %


def dialogue_parts(e: dict) -> list[dict]:
    """The Dialogue Processor as the effects it's made of, in Fairlight's order (each left out at 0)."""
    parts = []
    if e["rumble"] > 20:
        parts.append({**new("filter"), "low_cut": e["rumble"], "high_cut": 20000.0})
    if e["deess"] > 0:
        a = e["deess"] / 100
        parts.append({**new("deesser"), "frequency": DIALOGUE_DEESS_HZ, "ratio": DIALOGUE_DEESS_RATIO,
                      "threshold": DIALOGUE_DEESS[0] + a * (DIALOGUE_DEESS[1] - DIALOGUE_DEESS[0])})
    if e["expand"] > 0:
        parts.append({**new("expander"), "threshold": DIALOGUE_EXPAND[0], "ratio": 2.0,
                      "range": e["expand"] / 100 * DIALOGUE_EXPAND[1]})
    if e["compress"] > 0 or e["makeup"] > 0:
        parts.append({**new("compressor"), "threshold": DIALOGUE_COMPRESS[0],
                      "ratio": 1 + e["compress"] / 100 * (DIALOGUE_COMPRESS[1] - 1), "attack": 1.0,
                      "release": 150.0, "makeup": e["makeup"]})
    return parts


def audio_filters(clip) -> list[tuple[str, str | None, dict]]:
    """The sound clip's audio effects that are on, in order, as (MLT service, resource, properties): a SoX effect line
    is the `sox` filter's resource."""
    out = []
    for e in of(clip):
        if not e["on"] or not is_audio(e["kind"]):
            continue
        k = e["kind"]
        if k == "echo":
            # echo gain-in gain-out delay decay, three taps; gain-out keeps the dry level and the taps out of clipping
            d, f, wet = e["delay"], e["feedback"] / 100, e["mix"] / 100
            if wet > 0 and f > 0:
                taps = " ".join(f"{d * n:g} {wet * f ** n:.4f}" for n in (1, 2, 3))
                out.append(("sox", f"echo 1 {1 / (1 + wet * f * 1.5):.4f} {taps}", {}))
        elif k == "reverb":
            if e["amount"] > 0:
                out.append(("sox", f"reverb {e['amount']:g} 50 {e['room']:g} 100 0 {e['wet']:g}", {}))
        elif k == "tremolo":
            if e["depth"] > 0:
                out.append(("sox", f"tremolo {e['speed']:g} {e['depth']:g}", {}))
        elif k == "multiband":
            if e["ratio"] > 1 and min(e["low_threshold"], e["mid_threshold"], e["high_threshold"]) < 0:
                out.append(("avfilter.mcompand", None, {"av.args": multiband_args(e)}))
        elif k == "dialogue":                         # its parts, each built as the effect it is
            for part in dialogue_parts(e):
                out.extend(audio_filters(_One(clip, part)))
        elif k == "deesser":
            if e["ratio"] > 1 and e["threshold"] < 0:
                out.append(("avfilter.mcompand", None, {"av.args": deesser_args(e)}))
        elif k == "lofi":
            out.extend(lofi_filters(e))
        elif k == "autopan":                          # equal-power pan swinging with a sine: left cos, right sin
            if e["depth"] > 0:
                out.append(("avfilter.aeval", None, {"av.exprs": autopan_exprs(e), "av.channel_layout": "stereo"}))
        elif k == "ring":                             # FFmpeg's aeval: each channel times (dry share + wet sine)
            if e["mix"] > 0:
                m = e["mix"] / 100
                out.append(("avfilter.aeval", None, {
                    "av.exprs": f"val(ch)*({1 - m:.4f}+{m:.4f}*sin(2*PI*{e['frequency']:g}*t))",
                    "av.channel_layout": "same"}))
        elif k == "stereo_fixer":
            exprs = stereo_fixer_exprs(e)
            if exprs:
                out.append(("avfilter.aeval", None, {"av.exprs": exprs, "av.channel_layout": "stereo"}))
        elif k == "pitch":                            # MLT's rbpitch (Rubber Band), as the Inspector's clip Pitch
            scale = pitch_fx_scale(e)
            if scale != 1.0:
                out.append(("rbpitch", None, {"pitchscale": f"{scale:.8f}"}))
        elif k == "vibrato":                          # FFmpeg's vibrato: d is the pitch swing's depth, 0..1
            if e["depth"] > 0:
                out.append(("avfilter.vibrato", None, {"av.f": f"{e['rate']:g}", "av.d": f"{e['depth'] / 100:.4f}"}))
        elif k == "soft_clip":
            # asoftclip's tanh curve under the threshold (it passes low levels nearly as they are); the output gain
            # as MLT's volume, since asoftclip's own `output` also changes how hard it clips
            out.append(("avfilter.asoftclip", None, {"av.type": "tanh",
                                                     "av.threshold": f"{10 ** (e['threshold'] / 20):.6g}"}))
            if e["output"]:
                out.append(("volume", None, {"level": f"{e['output']:g}"}))
        elif k == "gate":
            # agate: under the threshold the sound drops by 80 dB (ratio at FFmpeg's top), 1 ms to open
            out.append(("avfilter.agate", None, {"av.threshold": f"{10 ** (e['threshold'] / 20):.6g}",
                                                 "av.range": "0.0001", "av.ratio": "9000", "av.attack": "1",
                                                 "av.release": f"{e['release']:g}"}))
        elif k == "expander":
            # compand's transfer curve drawn as a downward expander (agate through MLT took the whole Range at any
            # ratio): `expander_points`; left out at ratio 1 or range 0
            if e["ratio"] > 1 and e["range"] > 0:
                out.append(("avfilter.compand", None, {"av.attacks": "0.001", "av.volume": "-90",
                                                       "av.decays": f"{min(e['release'], EXP_RELEASE_MAX) / 1000:.4g}",
                                                       "av.points": expander_points(e), "av.soft-knee": "0.01"}))
        elif k == "filter":                           # SoX's two-pole filters (FFmpeg's biquads do nothing in MLT)
            if e["low_cut"] > 20:
                out.append(("sox", f"highpass {e['low_cut']:g}", {}))
            if e["high_cut"] < 20000:
                out.append(("sox", f"lowpass {e['high_cut']:g}", {}))
        elif k == "compressor":
            if e["ratio"] > 1:
                out.append(("avfilter.acompressor", None, {
                    "av.threshold": f"{10 ** (e['threshold'] / 20):.6g}", "av.ratio": f"{e['ratio']:g}",
                    "av.attack": f"{e['attack']:g}", "av.release": f"{e['release']:g}",
                    "av.makeup": f"{10 ** (e['makeup'] / 20):.6g}"}))
        elif k == "graphic_eq":                       # one SoX equalizer an octave wide per band that isn't flat
            for f in GEQ_BANDS:
                if e[geq_key(f)]:
                    out.append(("sox", f"equalizer {f} 1o {e[geq_key(f)]:g}", {}))
        elif k == "vocal":                            # Fairlight's Vocal Channel as SoX filters + acompressor
            if e["low_cut"] > 20:
                out.append(("sox", f"highpass {e['low_cut']:g}", {}))
            if e["warmth"]:
                out.append(("sox", f"equalizer {VOCAL_WARMTH_HZ} 1q {e['warmth']:g}", {}))
            if e["presence"]:
                out.append(("sox", f"equalizer {VOCAL_PRESENCE_HZ} 1q {e['presence']:g}", {}))
            if e["compress"] > 0:
                out.append(("avfilter.acompressor", None, {
                    "av.threshold": f"{10 ** (VOCAL_THRESHOLD / 20):.6g}",
                    "av.ratio": f"{1 + e['compress'] / 100 * (VOCAL_RATIO - 1):g}",
                    "av.attack": 1, "av.release": 100}))
        elif k == "leveler":                          # build.py works the gain out from the clip's peaks
            out.append((LEVELER, None, dict(e)))
        elif k == "limiter":                          # level 0: alimiter would otherwise turn it up to the ceiling
            out.append(("avfilter.alimiter", None, {
                "av.limit": f"{max(0.0625, 10 ** (e['ceiling'] / 20)):.6g}",
                "av.level_in": f"{10 ** (e['gain'] / 20):.6g}", "av.level": 0,
                "av.attack": 5, "av.release": f"{e['release']:g}"}))
        elif k == "chorus":                           # gain-in gain-out delay decay speed depth -t
            if e["mix"] > 0:
                out.append(("sox", f"chorus 0.7 0.9 40 {e['mix'] / 100:.3g} {e['speed']:g} {e['depth']:g} -t", {}))
        elif k == "flanger":                          # delay depth regen width speed shape phase interp
            if e["mix"] > 0 and e["depth"] > 0:
                out.append(("sox", f"flanger 0 {e['depth']:g} {e['feedback']:g} {e['mix']:g} {e['speed']:g} "
                                   "sine 25 linear", {}))
        elif k == "phaser":                           # gain-in gain-out delay decay speed -t
            out.append(("sox", f"phaser 0.8 0.74 {e['delay']:g} {e['feedback'] / 100:.3g} {e['speed']:g} -t", {}))
        elif k == "distortion":
            if e["drive"] > 0:
                out.append(("sox", f"overdrive {e['drive']:g} {e['colour']:g}", {}))
                out.append(("sox", f"gain {e['output']:g}", {}))
        elif k == "width":
            # FFmpeg's extrastereo: L / R = mid +- side x m (m 1 = untouched), clipped to full scale
            if abs(e["width"] - 100) > 1e-6:
                out.append(("avfilter.extrastereo", None, {"av.m": f"{e['width'] / 100:g}"}))
    return out


PIN = "pr7ve.corner_pin"
MASK = "pr7ve.shape_mask"      # Shape Mask: build.py's mask_filters (MLT's `shape` with nodes' window map)
MASK_SOFT = 0.5                # Softness 100 = a fade half the frame's height wide


def mask_window(e: dict, aspect: float) -> dict:
    """Shape Mask as a nodes window (frame fractions, y down): Center X / Y in % of the frame from its middle (Y up),
    Width / Height in % of the frame's HEIGHT (so equal values are a circle or a square on any frame), Angle
    anticlockwise, Softness the fade's width (MASK_SOFT frame heights at 100), Invert keeps the outside."""
    return {"shape": "linear" if float(e["shape"]) >= 0.5 else "circle",
            "x": 0.5 + float(e["x"]) / 200, "y": 0.5 - float(e["y"]) / 200,
            "w": max(0.005, float(e["width"]) / 100 / aspect), "h": max(0.005, float(e["height"]) / 100),
            "angle": -float(e["angle"]), "soft": float(e["softness"]) / 100 * MASK_SOFT,
            "invert": float(e["invert"]) >= 0.5, "track": mask_track(e)}


def mask_track(e: dict) -> tuple:
    """A Shape Mask's tracking data, normalised as a power window's: ((clip frame, dx, dy), ...) sorted, one per
    frame, offsets in frame fractions (y down) added to its centre."""
    out = {}
    for item in e.get("track") or ():
        try:
            f, dx, dy = item
            out[int(f)] = (float(dx), float(dy))
        except (TypeError, ValueError):
            continue
    return tuple((f, *out[f]) for f in sorted(out))


def mask_at(e: dict, rel: int) -> dict:
    """A Shape Mask's settings at clip frame `rel`: its keyed ones (`e["keys"]`, from `filters`) at their values there."""
    from . import keys
    out = dict(e)
    for s, ks in (e.get("keys") or {}).items():
        if ks:
            out[s] = keys._interp([tuple(k) for k in ks], rel)
    return out


def first_mask(clip) -> int:
    """The index of the clip's first Shape Mask in its effects list, else -1 (Track Shape Mask works on it)."""
    return next((i for i, e in enumerate(of(clip)) if e["kind"] == "shape_mask"), -1)


def _mask_at(p, clip_id: str, index: int):
    c = _video_clip(p, clip_id)
    effects = [dict(e) for e in c.props.get("fx") or ()]
    if not 0 <= index < len(effects) or effects[index].get("kind") != "shape_mask":
        raise EditError("That Shape Mask isn't on the clip any more.")
    return c, effects


def set_mask_track(p, clip_id: str, index: int, points: dict, replace: tuple[int, int] | None = None) -> None:
    """Tracking `points` ({clip frame: (dx, dy)}) merged into the Shape Mask: tracked frames inside `replace` (first,
    last) are dropped first, so tracking again over a stretch replaces it (nodes.set_track's rule)."""
    c, effects = _mask_at(p, clip_id, index)
    keep = {f: (dx, dy) for f, dx, dy in mask_track(effects[index])
            if replace is None or not (replace[0] <= f <= replace[1])}
    keep.update({int(f): (float(d[0]), float(d[1])) for f, d in points.items()})
    effects[index]["track"] = [[f, *keep[f]] for f in sorted(keep)]
    c.props["fx"] = effects


def clear_mask_track(p, clip_id: str, index: int) -> None:
    c, effects = _mask_at(p, clip_id, index)
    if not mask_track(effects[index]):
        raise EditError("This Shape Mask isn't tracked.")
    effects[index].pop("track", None)
    c.props["fx"] = effects
PENCIL_SIGMA = 4.0           # Ignore texture 100: a Gaussian sigma of 4 project pixels before the edges
PENCIL_SCALE = (0.1, 3.0)    # Line strength 0 .. 100 = Kirsch's scale (how dark an edge draws)
def compressor_table(e: dict, size: int = 33):
    """Color Compressor as a 3D table [b, g, r, 3]: each colour's HSV hue within Range degrees of Hue moves towards it
    by Compress % (all of it in the inner half of the range, then a raised cosine down to none at its edge); luma kept
    (grade.rotate_hue),
    greys untouched (they have no hue)."""
    import numpy as np
    axis = np.linspace(0.0, 1.0, size, dtype=np.float32)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    v = np.stack([r, g, b], axis=-1)
    hue, sat = grade.hsv_parts(v)
    d = (hue - e["hue"] / 360.0 + 0.5) % 1.0 - 0.5                  # turns from the target, -0.5 .. 0.5
    reach = e["range"] / 360.0
    edge = np.clip((np.abs(d) - reach / 2) / (reach / 2), 0.0, 1.0)  # inner half: all the way; then a cosine
    w = 0.5 + 0.5 * np.cos(np.pi * edge)
    w = np.where(np.abs(d) < reach, w, 0.0)
    w = np.where(sat > 1e-6, w, 0.0)
    return np.clip(grade.rotate_hue(v, -d * w * e["strength"] / 100.0), 0.0, 1.0)


def gamut_saturation(s, limit: float, knee: float):
    """Gamut Mapping's saturation curve: unchanged below Knee % of the limit, then eased towards the limit (an
    exponential shoulder whose slope starts at 1), never past it."""
    import numpy as np
    top = limit / 100.0
    k = top * knee / 100.0
    room = max(top - k, 1e-6)
    return np.where(s <= k, s, k + room * (1.0 - np.exp(-(s - k) / room)))


def gamut_table(e: dict, size: int = 33):
    """Gamut Mapping as a 3D table [b, g, r, 3]: each colour's HSV saturation through `gamut_saturation`, hue kept,
    scaled back to its Rec. 709 luma (as grade.rotate_hue); greys untouched."""
    import numpy as np
    axis = np.linspace(0.0, 1.0, size, dtype=np.float32)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    v = np.stack([r, g, b], axis=-1)
    hue, sat = grade.hsv_parts(v)
    out = grade.hsv_rgb(hue, gamut_saturation(sat, e["limit"], e["knee"]).astype(np.float32), v.max(axis=-1))
    y0 = (v * grade.LUMA).sum(axis=-1, keepdims=True)
    y1 = (out * grade.LUMA).sum(axis=-1, keepdims=True)
    out = out * np.where(y1 > 1e-6, y0 / np.where(y1 > 1e-6, y1, 1.0), 1.0)
    return np.clip(out, 0.0, 1.0)


def gamut_lut(e: dict) -> str:
    """The table as a .cube in the LUT folder, kept by its settings."""
    import os
    k = hashlib.sha1(f"gm1|{e['limit']:g}|{e['knee']:g}".encode()).hexdigest()[:20]
    folder = grade.lut_folder()
    path = os.path.join(folder, f"gamut-{k}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        rows = gamut_table(e).reshape(-1, 3)
        body = "\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in rows.tolist())
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(f"TITLE \"PR7-VE Gamut Mapping\"\nLUT_3D_SIZE 33\n{body}\n")
        os.replace(part, path)
    return path


CA_GAMMA = 2.4                   # Rec. 709 / sRGB display encoding, undone before adapting (as grade.py does)
BRADFORD = ((0.8951, 0.2664, -0.1614), (-0.7502, 1.7135, 0.0367), (0.0389, -0.0685, 1.0296))
RGB_XYZ = ((0.4124, 0.3576, 0.1805), (0.2126, 0.7152, 0.0722), (0.0193, 0.1192, 0.9505))   # Rec. 709, D65


def kelvin_xy(k: float) -> tuple[float, float]:
    """The Planckian locus's xy for a colour temperature (Kim et al.'s cubic fit, 1667 - 25000 K)."""
    t = min(25000.0, max(1667.0, k))
    if t <= 4000:
        x = -0.2661239e9 / t ** 3 - 0.2343589e6 / t ** 2 + 0.8776956e3 / t + 0.179910
    else:
        x = -3.0258469e9 / t ** 3 + 2.1070379e6 / t ** 2 + 0.2226347e3 / t + 0.240390
    if t <= 2222:
        y = -1.1063814 * x ** 3 - 1.34811020 * x ** 2 + 2.18555832 * x - 0.20219683
    elif t <= 4000:
        y = -0.9549476 * x ** 3 - 1.37418593 * x ** 2 + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * x ** 3 - 5.87338670 * x ** 2 + 3.75112997 * x - 0.37001483
    return x, y


def adaptation(e: dict):
    """Chromatic Adaptation's 3 x 3 matrix on linear Rec. 709: RGB -> XYZ, Bradford from the source illuminant's
    white to the target's, -> RGB."""
    import numpy as np
    def white(k):
        x, y = kelvin_xy(k)
        return np.array([x / y, 1.0, (1 - x - y) / y])
    b = np.array(BRADFORD)
    src, dst = b @ white(e["source"]), b @ white(e["target"])
    m = np.linalg.inv(b) @ np.diag(dst / src) @ b
    to_xyz = np.array(RGB_XYZ)
    full = np.linalg.inv(to_xyz) @ m @ to_xyz
    s = e["strength"] / 100
    return np.eye(3) * (1 - s) + full * s


def adaptation_table(e: dict, size: int = 33):
    import numpy as np
    g = np.linspace(0, 1, size)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")              # .cube order: red fastest
    rgb = np.stack([r, gg, b], -1) ** CA_GAMMA
    out = np.clip(rgb @ adaptation(e).T, 0, 1) ** (1 / CA_GAMMA)
    return out


def adaptation_lut(e: dict) -> str:
    """Chromatic Adaptation's table as a .cube in the LUT folder, kept by its settings."""
    import os
    k = hashlib.sha1(f"ca1|{e['source']:g}|{e['target']:g}|{e['strength']:g}".encode()).hexdigest()[:20]
    folder = grade.lut_folder()
    path = os.path.join(folder, f"adapt-{k}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        rows = adaptation_table(e).reshape(-1, 3)
        body = "\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in rows.tolist())
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(f"TITLE \"PR7-VE Chromatic Adaptation\"\nLUT_3D_SIZE 33\n{body}\n")
        os.replace(part, path)
    return path


def compressor_lut(e: dict) -> str:
    """The table as a .cube in the LUT folder, kept by its settings."""
    import os
    k = hashlib.sha1(f"cc2|{e['hue']:g}|{e['range']:g}|{e['strength']:g}".encode()).hexdigest()[:20]
    folder = grade.lut_folder()
    path = os.path.join(folder, f"compress-{k}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        rows = compressor_table(e).reshape(-1, 3)
        body = "\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in rows.tolist())
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(f"TITLE \"PR7-VE Color Compressor\"\nLUT_3D_SIZE 33\n{body}\n")
        os.replace(part, path)
    return path


MEDIAN_MAX = 127             # FFmpeg median's largest radius
TRAIL_COPIES = 8             # Motion Trails lays at most this many earlier frames under the clip (spread over Length)
DEHAZE_MAX = 0.95            # Dehaze at Strength 100 takes 95 % of the haze it finds (all of it looks fake)
DEHAZE_T = 0.1               # Dehaze never divides by less: in white areas the haze can't be told from the scene
EDGE_GAIN = 4.0              # Edge Detect's Strength 100: the Sobel gradient (/ 4) times 4
EDGE_FLOOR = 64.0            # Edge Detect's Threshold 100: gradients under 64 (of 255) draw nothing
JPEG_STEPS = 24             # JPEG Damage at Quality 0: levels quantised in steps of 1 + 24 (of 255)
WATER_PALE = 0.5             # Watercolor's Paleness 100: blacks lifted half way to white (colorlevels' output floor)
WATER_PAPER = 0.4            # Watercolor's Paper 100: FFmpeg noise strength 40 (of 100)
WATER_RANGE = 0.1            # Watercolor's wash: bilateral's range sigma (colours further apart than this stay apart)
VOCAL_WARMTH_HZ, VOCAL_PRESENCE_HZ = 200, 4000   # Vocal Channel's two bells (one octave wide)
VOCAL_THRESHOLD, VOCAL_RATIO = -30.0, 8.0        # Compression 100: 8 : 1 above -30 dBFS (attack 1 ms: slower attacks barely act through MLT)
LEVELER = "pr7ve.leveler"      # Dialogue Leveler: volume keys from leveler.py (a clip's effect only, not a track's)


def pin_corners(e: dict) -> list[tuple[float, float]]:
    """Corner Pin's four corners as frame fractions, in FFmpeg perspective's order: top left, top right, bottom left,
    bottom right (each moved by its X / Y percent of the frame from where it sits)."""
    return [(0 + e["tl_x"] / 100, 0 + e["tl_y"] / 100), (1 + e["tr_x"] / 100, 0 + e["tr_y"] / 100),
            (0 + e["bl_x"] / 100, 1 + e["bl_y"] / 100), (1 + e["br_x"] / 100, 1 + e["br_y"] / 100)]


VIEW_DISTANCE = 2.0          # Pitch / Yaw's camera: this many frame widths from the picture (a ~28 degree lens)


def view_corners(pitch: float, yaw: float, w: float, h: float) -> list[tuple[float, float]]:
    """Resolve's Pitch / Yaw: the picture's corners (perspective's order) as frame fractions after turning it about
    its middle, yaw about the up axis (positive: the right edge goes away) then pitch about the across axis (positive:
    the top goes away), seen from VIEW_DISTANCE widths."""
    py, yy = math.radians(pitch), math.radians(yaw)
    f = VIEW_DISTANCE * w
    out = []
    for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (-w / 2, h / 2), (w / 2, h / 2)):
        x1, z1 = x * math.cos(yy), x * math.sin(yy)
        y2, z2 = y * math.cos(py) + z1 * math.sin(py), -y * math.sin(py) + z1 * math.cos(py)
        k = f / max(f * 0.05, f + z2)
        out.append((0.5 + x1 * k / w, 0.5 + y2 * k / h))
    return out


def corners_window(corners) -> dict:
    """Four corners (perspective's order) as a hard-edged polygon window (nodes.py)."""
    tl, tr, bl, br = corners
    return {"shape": "polygon", "points": (tl, tr, br, bl), "soft": 0.0}


def pin_window(e: dict) -> dict:
    """The pinned picture's outline as a hard-edged polygon window (nodes.py), so build.py makes the rest see-through."""
    return corners_window(pin_corners(e))


MATTE_REACH = 0.02          # Alpha Matte Shrink and Grow at +-100: the edge moves this share of the frame height
COLOR_STAB = "pr7ve.color_stab"   # build.py: lift_gamma_gain keyed per frame from colorstab.py's measurements
DEFLICKER = "pr7ve.deflicker"   # build.py: brightness keyed per frame from deflicker.py's measurements
MAGIC = "pr7ve.magic_mask"   # build.py: magicmask.py's mattes per frame through MLT's shape
PALETTE = "pr7ve.color_palette"
REFRAME = "pr7ve.reframe_360"      # build.py: FFmpeg's v360 with the field of view fitted to the frame's shape  # build.py: colorpalette.py's strips per frame laid on by MLT's watermark
REMOVAL = "pr7ve.object_removal"  # build.py: objremove.py's clean plate laid over the box by MLT's watermark
DAMAGE = "pr7ve.film_damage"  # build.py: scratches (white) and dust (black), each a mask pair with fx.damage_alpha
DAMAGE_SIGMA = 3.0           # Softness 100: gblur's sigma at the project's size (x the engine's scale)
DAMAGE_RATE = 12             # the marks jump this many times a second (film's damage changes every frame or two)
DAMAGE_SCRATCHES = 3         # Scratches 100: up to this many lines, each on a share of the frames
DAMAGE_DUST = 0.004          # Dust 100: this share of the grid's squares hold a speck
SEPIA = ((0.393, 0.769, 0.189), (0.349, 0.686, 0.168), (0.272, 0.534, 0.131))   # the classic sepia print
MIX = "pr7ve.mix"            # build.py: a mask pair, {"filters": [(service, props)], "amount": 0..1} over the original
EDGES = "pr7ve.sharpen_edges"  # build.py: a mask pair, the sharpened picture kept only on edges (fx.edge_alpha)
EDGE_STEP = 2               # pixels each side the edge measure looks (at 540 lines; scaled with the picture)
EDGE_LEVELS = 2             # Threshold 100 = a 200-level slope: above what Sharpen leaves even on a hard edge
EDGE_RAMP = 8               # alpha rises this many steps per luma level past the threshold (32 levels to full)
LENS = "pr7ve.lens_blur"     # build.py: a small gblur (fills between the samples), then the disc average (geq)
LENS_REACH = 0.06           # Radius 100: the disc is this share of the frame height across each way from the point
LENS_RINGS = (6, 12)        # samples on the half-radius and the full-radius ring (plus the middle one)
LENS_FILL = 0.25            # the gblur's sigma as a share of the disc's radius
TILT = "pr7ve.tilt_shift"
SHADOW = "pr7ve.drop_shadow"  # build.py lays it on after the clip's transform (the picture's outline is known there)
SHADOW_REACH = 0.2          # Distance 100: the shadow falls this share of the frame height away
SHADOW_SOFT = 0.1           # Softness 100: its edge spreads over this share of the frame height
SHADOW_RINGS = (8, 8)       # samples on the half-radius and the full-radius ring (plus the middle one)
BLANK_FILL = "pr7ve.blanking_fill"
BLANK_SIGMA = 0.12   # Blanking Fill's Blur 100 = a Gaussian sigma of this share of the frame's height


def fill_bars(mw: int, mh: int, pw: int, ph: int) -> tuple[tuple[float, float, float, float], float] | None:
    """Where a Fit picture of mw x mh leaves bars in a pw x ph frame: ((left, right, top, bottom) as fractions of the
    frame, the zoom that makes the picture cover the frame), or None when it fills the frame already."""
    if min(mw, mh, pw, ph) <= 0:
        return None
    s = min(pw / mw, ph / mh)
    bw, bh = mw * s / pw, mh * s / ph                 # the picture's share of the frame
    if bw > 0.995 and bh > 0.995:
        return None
    side, top = (1 - bw) / 2, (1 - bh) / 2
    return (side, side, top, top), max(1 / bw, 1 / bh)
OVERLAY = "pr7ve.overlay"   # a picture drawn by overlays.py, laid over the clip by MLT's watermark (Grid, Lens Flare)
TILT_SIGMA = 0.3     # Blur 100 = a Gaussian sigma of 30 project pixels (Gaussian Blur's scale)


def tilt_window(e: dict) -> dict:
    """The focus band as a COLOR window (nodes.py): a long soft-edged rectangle across the frame, inverted so the blur
    lands outside it. Position is the band's centre from the top, Focus band its height, both in frame heights."""
    return {"shape": "linear", "x": 0.5, "y": e["position"] / 100, "w": 8.0, "h": max(e["size"] / 100, 0.005),
            "angle": float(e["angle"]), "soft": e["softness"] / 100 * 0.5, "invert": True}


GLOW_SIGMA = 0.5     # Spread 100 = a Gaussian sigma of 50 project pixels


def glow_levels(threshold: float, gain: float) -> dict:
    """FFmpeg colorlevels for Glow's bright pass: everything below Threshold black, the rest stretched to full and
    scaled by Gain (above 100 % the stretch ends sooner, so more of the bright part reaches white)."""
    t = min(max(threshold / 100, 0.0), 0.99)
    g = max(gain / 100, 0.0)
    imax = t + (1 - t) / g if g > 1 else 1.0
    out = {}
    for c in "rgb":
        out.update({f"filter.av.{c}imin": f"{t:.4f}", f"filter.av.{c}imax": f"{imax:.4f}",
                    f"filter.av.{c}omax": f"{min(g, 1.0):.4f}"})
    return out


def glow(e: dict, scale: float) -> list[tuple[str, dict]]:
    """Resolve's Glow as MLT's mask pair: mask_start keeps the picture and runs the bright pass on a copy, gblur
    spreads it, and mask_apply lays it back over the kept picture with frei0r cairoblend's Screen (only ever lighter:
    a black pass changes nothing, so the parts below Threshold stay as they were)."""
    if e["gain"] <= 0:
        return []
    sigma = max(e["spread"] * GLOW_SIGMA * scale, 0.5)
    return [("mask_start", {"filter": "avfilter.colorlevels", **glow_levels(e["threshold"], e["gain"])}),
            ("avfilter.gblur", {"av.sigma": f"{sigma:g}", "av.steps": 2}),
            ("mask_apply", {"transition": "frei0r.cairoblend", "transition.1": "screen"})]


def halation_levels(threshold: float, amount: float, hue: float) -> dict:
    """FFmpeg colorlevels for Halation's bright pass: below Threshold black, the rest stretched to full and tinted the
    film fringe's colour: red full, green hue / 60 of it (0 = red, 30 = orange), no blue; Amount scales it."""
    t = min(max(threshold / 100, 0.0), 0.99)
    a = max(amount / 100, 0.0)
    share = {"r": 1.0, "g": min(max(hue, 0.0), 60.0) / 60, "b": 0.0}
    imax = t + (1 - t) / a if a > 1 else 1.0
    out = {}
    for c in "rgb":
        out.update({f"filter.av.{c}imin": f"{t:.4f}", f"filter.av.{c}imax": f"{imax:.4f}",
                    f"filter.av.{c}omax": f"{min(a, 1.0) * share[c]:.4f}"})
    return out


WAVE_MOVE = 0.08        # Waviness at 100: rows move up to this share of the frame's width
RIPPLE_MOVE = 0.04      # Ripples at 100: pixels move up to this share of the frame's height


WARPS = ("waviness", "ripples", "vortex", "dent", "zoom_blur", "radial_blur", "kaleidoscope")
BLUR_SAMPLES = 12        # Zoom / Radial Blur average this many points along the ray / arc
ZOOM_REACH = 0.4         # Zoom Blur at 100: samples reach this share closer to the centre


def warp_expr(e: dict) -> str | None:
    """FFmpeg geq's expression for Waviness / Ripples (None when it changes nothing). geq runs it on each plane with
    that plane's W / H (chroma is smaller), so everything is in shares of the frame: SW / SH turn a plane's size back
    into the picture's, T is the time in seconds (Speed = waves a second; 0 = still) and p() clamps at the edges."""
    if e["kind"] in ("vortex", "dent"):
        return _circle_warp(e)
    if e["kind"] in ("zoom_blur", "radial_blur"):
        return _spin_zoom(e)
    if e["kind"] == "kaleidoscope":
        return _kaleidoscope(e)
    a = float(e.get("amount", 0.0)) / 100
    if a <= 0:
        return None
    wl = max(0.02, float(e.get("wavelength", 25.0)) / 100)       # a wave's length as a share of the frame's height
    sp = float(e.get("speed", 0.0))
    aspect = "(W/SW)/(H/SH)"                                     # the picture's width / height, from any plane
    if e["kind"] == "waviness":
        t = math.radians(float(e.get("angle", 0.0)))
        c, s = math.cos(t), math.sin(t)
        # waves along the direction (-s, c) in height units: displaced at right angles to it, along (c, s)
        phase = f"2*PI*(((Y/H-0.5)*{c:.6f}-(X/W-0.5)*{aspect}*{s:.6f})/{wl:.5f}-{sp:.4f}*T)"
        d = f"{a * WAVE_MOVE:.6f}*sin({phase})"                  # in widths
        return (f"st(0,{d});p(X+ld(0)*{c:.6f}*W,Y+ld(0)*{s:.6f}*{aspect}*H)")
    # ripples: rings around (x, y) (shares of the width / height from the middle), pixels pushed along the radius
    cx, cy = 0.5 + float(e.get("x", 0.0)) / 100, 0.5 - float(e.get("y", 0.0)) / 100
    return (f"st(0,(X/W-{cx:.5f})*{aspect});st(1,Y/H-{cy:.5f});st(2,hypot(ld(0),ld(1))+0.000001);"
            f"st(3,{a * RIPPLE_MOVE:.6f}*sin(2*PI*(ld(2)/{wl:.5f}-{sp:.4f}*T)));"
            f"p(X+ld(3)*ld(0)/ld(2)/({aspect})*W,Y+ld(3)*ld(1)/ld(2)*H)")


POP_AMOUNT = 1.5         # Contrast Pop at 100 = unsharp's luma amount
POP_MIN, POP_MAX = 5, 25    # the mask's size in project pixels, capped at FFmpeg's grade.UNSHARP_MAX


TEX_AMOUNT = 2.0         # Texture Pop at 100 = unsharp's luma amount (fine masks need more than Contrast Pop's)
TEX_MIN, TEX_MAX = 3, 9  # Texture Pop's mask in project pixels: fine detail only (Contrast Pop starts at 5)


SS_SIZES = {"small": 3, "medium": 7, "large": 13}   # unsharp's matrix per texture size, project px
SS_AMOUNT = 1.5                                     # 100 = unsharp amount 1.5 (-100 = -1.5: a blur)


def soften_sharpen(e: dict, scale: float) -> list[tuple[str, dict]]:
    """Soften & Sharpen: one FFmpeg unsharp per texture size that isn't 0, largest first; its matrix is the size's
    project pixels scaled to the engine (odd, 3..grade.UNSHARP_MAX; a size can't go below 3) and its amount
    SS_AMOUNT x the slider / 100 (negative softens)."""
    out = []
    for name in ("large", "medium", "small"):
        v = float(e[name])
        if v:
            px = SS_SIZES[name] * scale
            n = max(3, min(grade.UNSHARP_MAX, int(round(px)) | 1))
            out.append(("avfilter.unsharp", {"av.luma_msize_x": n, "av.luma_msize_y": n,
                                             "av.luma_amount": f"{v / 100 * SS_AMOUNT:.3f}"}))
    return out


def texture_size(size: float, scale: float) -> int:
    """Texture Pop's Detail size 0..100 -> unsharp's odd matrix: 3..TEX_MAX project pixels, scaled to the engine,
    never past grade.UNSHARP_MAX."""
    px = (TEX_MIN + (TEX_MAX - TEX_MIN) * min(max(size, 0.0), 100.0) / 100) * scale
    return max(3, min(grade.UNSHARP_MAX, int(round(px)) | 1))


def pop_size(size: float, scale: float) -> int:
    """Contrast Pop's Size 0..100 -> unsharp's odd matrix size: 5..25 project pixels, scaled to the engine, never
    past grade.UNSHARP_MAX."""
    px = (POP_MIN + (POP_MAX - POP_MIN) * min(max(size, 0.0), 100.0) / 100) * scale
    return max(3, min(grade.UNSHARP_MAX, int(round(px)) | 1))


def prism_blur(e: dict, scale: float) -> list[tuple[str, dict]]:
    """Resolve's Prism Blur: red moved one way along Angle and blue the other (FFmpeg's rgbashift, by Colour spread
    project px, edges smeared), green left where it is, then a Gaussian blur (Blur 100 = sigma 20 project px)."""
    out = []
    a = math.radians(float(e["angle"]))
    n = float(e["spread"]) * scale
    dx, dy = round(n * math.cos(a)), round(-n * math.sin(a))     # angle anticlockwise from the right, Y down
    if dx or dy:
        out.append(("avfilter.rgbashift", {"av.rh": dx, "av.rv": dy, "av.bh": -dx, "av.bv": -dy, "av.edge": "smear"}))
    sigma = float(e["blur"]) / 100 * PRISM_SIGMA * scale
    if sigma >= 0.3:
        out.append(("avfilter.gblur", {"av.sigma": f"{sigma:g}", "av.steps": 2}))
    return out


PRISM_SIGMA = 20.0
LENS_K1 = 0.5            # Lens Correction at Distortion 100: FFmpeg lenscorrection's k1 = -0.5 (edges pushed out)
LENS_K2 = 0.3            # and Edge distortion 100: k2 = -0.3


def reframe_360(e: dict, aspect: float) -> list[tuple[str, dict]]:
    """A flat view out of an equirectangular (360°) picture through FFmpeg's v360: Pan (yaw) right, Tilt (pitch) up,
    Roll clockwise, Field of view across the width; the height's from the frame's shape (`aspect` = w / h)."""
    h_fov = float(e["fov"])
    v_fov = math.degrees(2 * math.atan(math.tan(math.radians(h_fov) / 2) / max(0.01, aspect)))
    return [("avfilter.v360", {"av.input": "e", "av.output": "flat", "av.interp": "linear",
                               "av.yaw": f"{float(e['yaw']):.3f}", "av.pitch": f"{float(e['pitch']):.3f}",
                               "av.roll": f"{float(e['roll']):.3f}", "av.h_fov": f"{h_fov:.3f}",
                               "av.v_fov": f"{v_fov:.3f}"})]


def lens_correction(e: dict) -> list[tuple[str, dict]]:
    """Resolve's Lens Correction (the Inspector's Distortion) through FFmpeg's lenscorrection: each pixel shows the
    picture at r (1 + k1 r^2 + k2 r^4) from the centre (FFmpeg's own scale). A barrel lens squeezes the edges in, so
    positive Distortion gives a negative k1, which reaches further out for the edges and straightens the lines;
    negative undoes pincushion. Centre X / Y move the lens's middle (% of the frame, Y up). [] when it changes
    nothing."""
    k1 = -float(e["distortion"]) / 100 * LENS_K1
    k2 = -float(e["edges"]) / 100 * LENS_K2
    if abs(k1) < 1e-6 and abs(k2) < 1e-6:
        return []
    return [("avfilter.lenscorrection", {"av.cx": f"{0.5 + float(e['x']) / 100:.4f}",
                                         "av.cy": f"{0.5 - float(e['y']) / 100:.4f}",
                                         "av.k1": f"{k1:.5f}", "av.k2": f"{k2:.5f}", "av.i": "bilinear"})]
RAYS_REACH = 0.8         # Light Rays at length 100: a ray reaches back this share of the way to the centre


REFLECT_GHOSTS = (0.35, 0.7, 1.25)   # Lens Reflections: each ghost is the bright pass mirrored through the middle, x s
REFLECT_SIGMA = 6.0                  # Softness 100: a Gaussian sigma of 6 project px


APERTURE = "pr7ve.aperture"  # build.py: fx.aperture(props, engine height)
APERTURE_REACH = 0.5         # Ray Length 100: the streaks reach half the frame's height from the light
APERTURE_STEPS = 8           # samples along each streak (the falloff makes the farthest faint)
APERTURE_JOIN = 0.4          # the blur's sigma as a share of the gap between samples


def aperture_arms(blades: float, rotation: float) -> list[float]:
    """The streaks' directions in degrees (0 = right, anticlockwise): a lens with an even number of blades draws as many
    spikes as it has blades (opposite edges share a line), an odd number twice as many, as Resolve's and real lenses'
    stars do. Each arm is listed once; the geq samples both ways along it."""
    n = max(3, int(round(blades)))
    lines = n // 2 if n % 2 == 0 else n
    return [rotation + 180.0 * i / lines for i in range(lines)]


def aperture_expr(e: dict) -> str:
    """One geq luma expression: the brightest bright-pass sample along every arm, both ways out to Ray Length, each
    faded by (1 - its distance / the reach)^2 (max(), not a sum: geq runs on every plane). Offsets are in frame heights,
    x H (x SW / SH across), so the colour planes move alike."""
    reach = float(e["length"]) / 100 * APERTURE_REACH
    terms = ["p(X,Y)"]
    for a in aperture_arms(e["blades"], e["rotation"]):
        c, s = math.cos(math.radians(a)), -math.sin(math.radians(a))       # Y down
        for i in range(1, APERTURE_STEPS + 1):
            d = reach * i / APERTURE_STEPS
            fade = (1 - i / (APERTURE_STEPS + 1)) ** 2
            dx, dy = d * c, d * s
            for sign in (1, -1):
                terms.append(f"{fade:.3f}*p(X+{sign * dx:.5f}*H*SW/SH,Y+{sign * dy:.5f}*H)")
    expr = terms[0]
    for t in terms[1:]:
        expr = f"max({expr},{t})"
    return expr


def aperture_sigma(e: dict, height: float) -> float:
    """The blur that joins the sampled copies into a streak: a share of the gap between samples, in px of a frame
    `height` px tall (the engine's: MLT asks for the engine's size)."""
    gap = float(e["length"]) / 100 * APERTURE_REACH * height / APERTURE_STEPS
    return max(0.5, gap * APERTURE_JOIN)


def aperture(e: dict, height: float) -> list[tuple[str, dict]]:
    """Resolve's Aperture Diffraction as one of Glow's mask pairs: the bright pass on a copy, `aperture_expr` draws the
    star, a gblur (`aperture_sigma`) joins the sampled streaks, colorlevels sets Brightness, cairoblend's Screen lays
    it on. `height` = the engine's frame height (build.py passes it: filters() only knows the width ratio)."""
    gain = float(e["brightness"]) / 100
    if gain <= 0:
        return []
    level = {f"av.{c}imax": f"{min(1 / gain, 1.0):.4f}" for c in "rgb"}
    level.update({f"av.{c}omax": f"{min(gain, 1.0):.4f}" for c in "rgb"})
    return [("mask_start", {"filter": "avfilter.colorlevels", **glow_levels(e["threshold"], 100.0)}),
            ("avfilter.geq", {"av.lum_expr": aperture_expr(e), "av.a": "255"}),
            ("avfilter.gblur", {"av.sigma": f"{aperture_sigma(e, height):.3f}", "av.steps": 1}),
            ("avfilter.colorlevels", level),
            ("mask_apply", {"transition": "frei0r.cairoblend", "transition.1": "screen"})]


def dead_pixel_expr(e: dict) -> str:
    """One geq expression per plane: a pixel brighter than its 8 neighbours' brightest, or darker than their darkest, by
    more than Threshold (a share of full scale) takes their average; anything else passes. Real detail is hardly ever
    outside its whole neighbourhood's range by that much, so texture and edges stay sharp."""
    t = float(e["threshold"]) / 100 * 255
    near = [f"p(X+{dx},Y+{dy})" for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]
    hi, lo = near[0], near[0]
    for n in near[1:]:
        hi, lo = f"max({hi},{n})", f"min({lo},{n})"
    mean = "(" + "+".join(near) + ")/8"
    return f"if(gt(p(X,Y),{hi}+{t:.2f})+lt(p(X,Y),{lo}-{t:.2f}),{mean},p(X,Y))"


def lens_reflections(e: dict, scale: float) -> list[tuple[str, dict]]:
    """Resolve's Lens Reflections as one of Glow's mask pairs: the bright pass (Glow's levels) on a copy, one geq that
    mirrors it through the frame's middle at each REFLECT_GHOSTS scale and keeps the brightest (max(), not a sum: geq
    may get Y / U / V planes; a point mirrored off the frame gives 0, not geq's repeated edge), gblur softens it,
    colorlevels sets Brightness, and mask_apply lays it on with cairoblend's Screen (only ever lighter). Every ghost
    comes from one geq, so the effect is one mask pair whatever comes before or after it."""
    gain = float(e["brightness"]) / 100
    if gain <= 0:
        return []
    level = {f"av.{c}imax": f"{min(1 / gain, 1.0):.4f}" for c in "rgb"}
    level.update({f"av.{c}omax": f"{min(gain, 1.0):.4f}" for c in "rgb"})
    sigma = float(e["softness"]) / 100 * REFLECT_SIGMA * scale
    ghosts = []
    for s in REFLECT_GHOSTS:
        sx, sy = f"(W/2-(X-W/2)/{s})", f"(H/2-(Y-H/2)/{s})"
        ghosts.append(f"if(lt(abs(X-W/2),W/2*{s})*lt(abs(Y-H/2),H/2*{s}),p({sx},{sy}),0)")
    expr = ghosts[0]
    for g in ghosts[1:]:
        expr = f"max({expr},{g})"
    out = [("mask_start", {"filter": "avfilter.colorlevels", **glow_levels(e["threshold"], 100.0)}),
           ("avfilter.geq", {"av.lum_expr": expr, "av.a": "255"})]
    if sigma >= 0.5:
        out.append(("avfilter.gblur", {"av.sigma": f"{sigma:g}", "av.steps": 2}))
    return out + [("avfilter.colorlevels", level),
                  ("mask_apply", {"transition": "frei0r.cairoblend", "transition.1": "screen"})]


def light_rays(e: dict) -> list[tuple[str, dict]]:
    """Resolve's Light Rays as Glow's mask pair: mask_start keeps the picture and runs the bright pass (Glow's levels,
    so below Threshold is black) on a copy, geq smears that copy outwards from the centre (each pixel averages the bright
    pass along its line back towards the centre, so light streams away from it) and scales it by Brightness, and
    mask_apply lays it over the kept picture with cairoblend's Screen (only ever lighter)."""
    reach = float(e["length"]) / 100 * RAYS_REACH
    gain = float(e["brightness"]) / 100
    if reach <= 0 or gain <= 0:
        return []
    ray = {"kind": "zoom_blur", "x": e["x"], "y": e["y"]}
    expr = _spin_zoom(ray, reach=reach)
    # Brightness through colorlevels after the smear, not inside geq: geq runs its expression on every plane, and MLT
    # may hand it Y / U / V, where scaling the colour planes turns grey magenta
    level = {f"av.{c}imax": f"{min(1 / gain, 1.0):.4f}" for c in "rgb"}
    level.update({f"av.{c}omax": f"{min(gain, 1.0):.4f}" for c in "rgb"})
    return [("mask_start", {"filter": "avfilter.colorlevels", **glow_levels(e["threshold"], 100.0)}),
            ("avfilter.geq", {"av.lum_expr": expr, "av.a": alpha_of(expr)}),
            ("avfilter.colorlevels", level),
            ("mask_apply", {"transition": "frei0r.cairoblend", "transition.1": "screen"})]


def _spin_zoom(e: dict, reach: float | None = None) -> str | None:
    """Zoom / Radial Blur: the mean of BLUR_SAMPLES points between the pixel and a scaled (towards the centre by up to
    ZOOM_REACH x Amount) or turned (by up to Angle, both ways) copy of it. geq's p() clamps at the edges; alpha() is
    averaged alike (the caller swaps p( for alpha()."""
    aspect = "(W/SW)/(H/SH)"
    cx, cy = 0.5 + float(e.get("x", 0.0)) / 100, 0.5 - float(e.get("y", 0.0)) / 100
    n = BLUR_SAMPLES
    head = f"st(0,(X/W-{cx:.5f})*{aspect});st(1,Y/H-{cy:.5f});"   # the offset from the centre, in heights
    if e["kind"] == "zoom_blur":
        if reach is None:
            reach = float(e.get("amount", 0.0)) / 100 * ZOOM_REACH
        if reach <= 0:
            return None
        parts = [f"p(({cx:.5f}+ld(0)*{1 - reach * k / (n - 1):.6f}/({aspect}))*W,"
                 f"({cy:.5f}+ld(1)*{1 - reach * k / (n - 1):.6f})*H)" for k in range(n)]
    else:
        spread = math.radians(float(e.get("angle", 0.0)))
        if spread <= 0:
            return None
        parts = []
        for k in range(n):
            a = spread * (2 * k / (n - 1) - 1)
            c, s = math.cos(a), math.sin(a)
            parts.append(f"p(({cx:.5f}+(ld(0)*{c:.6f}-ld(1)*{s:.6f})/({aspect}))*W,"
                         f"({cy:.5f}+ld(0)*{s:.6f}+ld(1)*{c:.6f})*H)")
    return head + "(" + "+".join(parts) + f")/{n}"


def _circle_warp(e: dict) -> str | None:
    """Vortex / Dent: inside a circle of radius Size (a share of the frame's height) around (x, y), each pixel takes
    the colour from a turned (Vortex: angle x (1 - r / R)^2, so the edge doesn't move) or moved-along-the-radius
    (Dent: r_src = R (r / R)^2^(amount / 100): above 0 the middle is magnified) point; outside it nothing moves."""
    aspect = "(W/SW)/(H/SH)"
    big = max(0.05, float(e.get("size", 40.0)) / 100)
    cx, cy = 0.5 + float(e.get("x", 0.0)) / 100, 0.5 - float(e.get("y", 0.0)) / 100
    head = (f"st(0,(X/W-{cx:.5f})*{aspect});st(1,Y/H-{cy:.5f});st(2,hypot(ld(0),ld(1)));"
            f"st(4,lt(ld(2),{big:.5f}));")                       # ld(0..1) in heights, ld(2) = r, ld(4) = inside
    if e["kind"] == "vortex":
        turn = math.radians(float(e.get("angle", 0.0)))
        if abs(turn) < 1e-6:
            return None
        body = (f"st(3,ld(4)*{turn:.6f}*pow(1-ld(2)/{big:.5f},2));"
                f"st(5,ld(0)*cos(ld(3))-ld(1)*sin(ld(3)));st(6,ld(0)*sin(ld(3))+ld(1)*cos(ld(3)));")
    else:
        power = 2 ** (float(e.get("amount", 0.0)) / 100)
        if abs(power - 1) < 1e-6:
            return None
        body = (f"st(3,if(ld(4)*gt(ld(2),0),pow(ld(2)/{big:.5f},{power - 1:.6f}),1));"
                f"st(5,ld(0)*ld(3));st(6,ld(1)*ld(3));")         # r_src / r = (r / R)^(power - 1)
    return head + body + f"p(({cx:.5f}+ld(5)/({aspect}))*W,({cy:.5f}+ld(6))*H)"


def kaleidoscope_angle(theta: float, segments: float, turn: float) -> float:
    """Where Kaleidoscope reads a pixel at `theta` (radians about the centre) from: the angle folded into the first
    wedge (2 pi / segments wide, starting at `turn`) and mirrored about the wedge's middle, so neighbouring wedges are
    mirror images and the joins are seamless. The same sum `_kaleidoscope` gives geq (the tile and tests use this)."""
    seg = 2 * math.pi / max(2, round(segments))
    t = (theta - turn) % seg
    return turn + (seg - t if t > seg / 2 else t)


def _kaleidoscope(e: dict) -> str:
    """ResolveFX Kaleidoscope: every pixel takes the colour at the same distance from (x, y) but at
    `kaleidoscope_angle` (one wedge of the picture, mirrored round the circle); distances in frame heights so the
    wedges are true angles whatever the frame's shape."""
    aspect = "(W/SW)/(H/SH)"
    seg = 2 * math.pi / max(2, round(float(e.get("segments", 6.0))))
    turn = math.radians(float(e.get("angle", 0.0)))
    cx, cy = 0.5 + float(e.get("x", 0.0)) / 100, 0.5 - float(e.get("y", 0.0)) / 100
    return (f"st(0,(X/W-{cx:.5f})*{aspect});st(1,Y/H-{cy:.5f});st(2,hypot(ld(0),ld(1)));"
            f"st(3,atan2(ld(1),ld(0))-{turn:.6f}+{64 * math.pi:.6f});"        # kept positive for floor()
            f"st(3,ld(3)-{seg:.6f}*floor(ld(3)/{seg:.6f}));"
            f"st(3,if(gt(ld(3),{seg / 2:.6f}),{seg:.6f}-ld(3),ld(3))+{turn:.6f});"
            f"p(({cx:.5f}+ld(2)*cos(ld(3))/({aspect}))*W,({cy:.5f}+ld(2)*sin(ld(3)))*H)")


FILM_FADE = 0.12                   # Film Look Creator: Fade 100 lifts black to 12 % (a print's milky blacks)
FILM_WEAVE = 0.15                  # Gate Weave 100 = Camera Shake's Amount 15, no turn: the frame drifting in the gate


def film_look_parts(e: dict) -> list[dict]:
    """The Film Look Creator's pieces as ordinary effects (Halation, Glow as bloom, Film Grain, Vignette, Camera Shake
    as gate weave), in the order they run; a piece at 0 is left out."""
    parts = []
    if e["halation"] > 0:
        parts.append({**new("halation"), "amount": e["halation"] * 2})
    if e["bloom"] > 0:
        parts.append({**new("glow"), "threshold": 70.0, "spread": 40.0, "gain": e["bloom"] * 2})
    if e["grain"] > 0:
        parts.append({**new("grain"), "amount": e["grain"] * 0.6})
    if e["vignette"] > 0:
        parts.append({**new("vignette"), "amount": e["vignette"] * 0.6})
    if e["weave"] > 0:
        parts.append({**new("shake"), "amount": e["weave"] * FILM_WEAVE, "speed": 12.0, "rotation": 0.0})
    return parts


def film_look(clip, e: dict, scale: float) -> list[tuple[str, dict]]:
    """Resolve's Film Look Creator: Fade lifts the blacks (colorlevels' output minimum), then `film_look_parts`, each
    through the same code as the effect it is."""
    out = []
    if e["fade"] > 0:
        lift = e["fade"] / 100 * FILM_FADE
        out.append(("avfilter.colorlevels", {f"av.{c}omin": f"{lift:.4f}" for c in "rgb"}))
    for part in film_look_parts(e):
        out.extend(_static_filters(_One(clip, part), scale))
    return out


def halation(e: dict, scale: float) -> list[tuple[str, dict]]:
    """Resolve's Halation: Glow's mask pair with a tinted bright pass, so the halo is red-orange whatever the light's
    colour (as light scattered back through film's red layer), laid over with Screen (only ever lighter)."""
    if e["amount"] <= 0:
        return []
    sigma = max(e["spread"] * GLOW_SIGMA * scale, 0.5)
    return [("mask_start", {"filter": "avfilter.colorlevels",
                            **halation_levels(e["threshold"], e["amount"], e["hue"])}),
            ("avfilter.gblur", {"av.sigma": f"{sigma:g}", "av.steps": 2}),
            ("mask_apply", {"transition": "frei0r.cairoblend", "transition.1": "screen"})]


def trails(clip) -> list:
    """Resolve FX Motion Trails as [(frames back, opacity)], oldest first ([] = off: no such effect on, or Strength 0).
    Played by build.py as earlier frames of the source laid under the clip (Lighten), not a filter: FFmpeg's lagfun
    remembers whatever frames it was handed last, so after a seek the viewer showed a trail of the wrong frames.
    Copies: up to TRAIL_COPIES spread evenly over Length; copy k of n at Strength x (1 - k / (n + 1))."""
    for e in of(clip):
        if e["on"] and e["kind"] == "motion_trails" and e["strength"] > 0:
            length = max(1.0, float(e["length"]))
            n = max(1, min(TRAIL_COPIES, int(round(length))))
            out = []
            for k in range(n, 0, -1):
                back = max(1, int(round(k * length / n)))
                out.append((back, e["strength"] / 100 * (1 - k / (n + 1))))
            return out
    return []


def blur_offsets(clip) -> list[int]:
    """Resolve's Motion Blur (Motion Effects) as the source frames mixed into each one, relative to it ([] = off).
    Shutter s spans s frames centred on the frame: s + 1 samples from -s // 2 to s - s // 2 (1 = this frame and the
    next, 2 = the one before, this, the one after). Played by build.py as lanes, not a filter (FFmpeg's tmix keeps the
    frames it was handed last: after a seek it mixed in the wrong ones, as lagfun did for Motion Trails)."""
    for e in of(clip):
        if e["on"] and e["kind"] == "motion_blur":
            s = max(1, min(BLUR_SHUTTER, int(round(e["shutter"]))))
            return list(range(-(s // 2), s - s // 2 + 1))
    return []


BLUR_SHUTTER = 8         # Motion Blur's longest shutter: 9 samples, i.e. the source decoded 9 times per frame


def stop_motion(clip) -> int:
    """ResolveFX Stop Motion: how many frames each shown frame is held (the first such effect that's on), 1 = off.
    Played by build.py as held single frames, not a filter."""
    for e in of(clip):
        if e["on"] and e["kind"] == "stop_motion":
            return max(1, int(round(e["frames"])))
    return 1


def stop_runs(first: int, last: int, hold: int, anchor: int) -> list[tuple[int, int]]:
    """Source frames first..last as (frame shown, frames held): steps of `hold` counted from `anchor` (the clip's
    In, so trims and transition handles keep the steps where they were); the first and last runs are cut short."""
    out = []
    i = first
    while i <= last:
        start = anchor + (i - anchor) // hold * hold
        end = min(last, start + hold - 1)
        out.append((max(first, start) if start < first else start, end - i + 1))
        i = end + 1
    return out


class _One:
    """A clip seen with one effect (and no keys): what `_static_filters` turns into filters for that effect alone."""

    def __init__(self, clip, e: dict):
        self._clip = clip
        self.props = {k: v for k, v in dict(getattr(clip, "props", {}) or {}).items() if k != "keys"}
        self.props["fx"] = [e]

    def __getattr__(self, name):
        return getattr(self._clip, name)

    def get(self, key, default=None):
        if key in self.props:
            return self.props[key]
        getter = getattr(self._clip, "get", None)
        return getter(key, default) if getter else default


_ANIMATABLE: dict = {}
# measured with keys against the value set by hand (tests/test_fx_keys.py): FFmpeg's vignette angle is an expression
# string MLT doesn't animate; Pencil Sketch's edges magnify the keyed blur's small differences
NOT_ANIMATED = {("vignette", "amount"), ("pencil", "smooth")}
# drawn by build.py's own code, which animates them itself (a mask picture per frame): the setting's keys travel to
# it as the effect's "keys" ({setting: keys}) instead of MLT keyframe strings
OWN_ANIMATION = {("shape_mask", s) for s in ("x", "y", "width", "height", "angle", "softness")}


def _shape(fl) -> tuple:
    return tuple((svc, tuple(sorted(props))) for svc, props in fl)


def _number(v):
    if isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def animatable(kind: str, setting: str) -> bool:
    """Whether a setting can hold keyframes: it changes only numbers on real MLT / FFmpeg filters, the same filters at
    every value (MLT animates such numbers; an FFmpeg expression or a list of filters that changes can't be), so
    switches (0 / 1), colours and effects drawn by build.py's own code (pr7ve.*) can't."""
    if (kind, setting) in OWN_ANIMATION:
        return True
    if (kind, setting) in _ANIMATABLE:
        return _ANIMATABLE[(kind, setting)]
    ok = False
    spec = params(kind).get(setting) if kind in EFFECTS else None
    if spec is not None and (kind, setting) not in NOT_ANIMATED and not isinstance(spec[3], str) and not (spec[1] == 0 and spec[2] == 1 and spec[4] >= 1):
        lo, hi = float(spec[1]), float(spec[2])
        d = (hi - lo) * 1e-3
        base = new(kind)
        try:
            lists = [_static_filters(_One(_Probe(), {**base, setting: v}), 1.0)
                     for v in (lo + d, float(spec[3]), (lo + hi) / 2, hi - d)]
            shapes = {_shape(fl) for fl in lists}
            if len(shapes) == 1 and lists[0] and not any(svc.startswith("pr7ve.") for svc, _ in lists[0]):
                ok = True
                differs = False
                for j, (_svc, props) in enumerate(lists[0]):
                    for k in props:
                        vals = [fl[j][1][k] for fl in lists]
                        if any(v != vals[0] for v in vals):
                            differs = True
                            nums = [_number(v) for v in vals]
                            if any(n is None for n in nums):
                                ok = False
                            elif all(isinstance(v, int) or float(n).is_integer() for v, n in zip(vals, nums)):
                                ok = False           # rounded (a kernel size, a count): FFmpeg wants whole numbers
                ok = ok and differs
        except Exception:
            ok = False
    _ANIMATABLE[(kind, setting)] = ok
    return ok


class _Probe:
    """A stand-in clip for `animatable`'s trial runs."""
    id, start, frames, media = "probe", 0, 100, ""
    props: dict = {}

    def get(self, key, default=None):
        return default


def _fmt(v: float) -> str:
    return f"{v:.6g}"


def _animated(clip, index: int, e: dict, settings: list, scale: float, head: int) -> list:
    """One effect with keyed settings: its filters with MLT keyframe strings for every number that changes. Each
    stretch between keys is one MLT key with the key's ease when the numbers follow the setting in a straight line
    (checked a third of the way), else a key on every frame of it; a value where the effect leaves a filter out (0 for
    many) is nudged by a thousandth of the range so the filters stay the same."""
    from . import keys
    ks = {s: keys.of(clip, keys.effect_name(index, s)) for s in settings}
    spec = params(e["kind"])

    def value(s, f):
        return keys._interp(ks[s], f)

    def at(vals: dict):
        fl = _static_filters(_One(clip, {**e, **vals}), scale)
        return fl

    want = None

    def sample(vals: dict):
        fl = at(vals)
        if want is not None and _shape(fl) != want:
            for nudge in (1e-3, 1e-2):
                moved = {}
                for s, v in vals.items():
                    lo, hi = float(spec[s][1]), float(spec[s][2])
                    mid = (lo + hi) / 2
                    moved[s] = v + (hi - lo) * nudge * (1 if v < mid else -1)
                fl = at(moved)
                if _shape(fl) == want:
                    break
        return fl

    mids = {s: (float(spec[s][1]) + float(spec[s][2])) / 2 for s in settings}
    want = _shape(at(mids))
    frames = sorted({f for s in settings for f, _v, _e in ks[s]})
    rows = {f: sample({s: value(s, f) for s in settings}) for f in frames}
    ops = {}
    extra = []
    for a, b in zip(frames, frames[1:]):
        varying = [s for s in settings if value(s, a) != value(s, b) or any(a < f < b for f, _v, _e in ks[s])]
        op = ""
        if varying:
            eases = set()
            simple = True
            for s in varying:
                fs = {f: ease for f, _v, ease in ks[s]}
                if a not in fs or b not in fs or any(a < f < b for f in fs):
                    simple = False
                    break
                eases.add(fs[a])
            if simple and len(eases) == 1:
                t = 1 / 3
                third = sample({s: value(s, a) + (value(s, b) - value(s, a)) * t for s in settings})
                if _shape(third) == want == _shape(rows[a]) == _shape(rows[b]):
                    for j, (_svc, props) in enumerate(third):
                        for k, v in props.items():
                            va, vb, vm = (_number(rows[a][j][1][k]), _number(rows[b][j][1][k]), _number(v))
                            if None in (va, vb, vm):
                                simple = simple and rows[a][j][1][k] == v == rows[b][j][1][k]
                            elif abs(vm - (va + (vb - va) * t)) > 1e-4 * (1 + abs(vm)):
                                simple = False
                else:
                    simple = False
            if simple and len(eases) == 1:
                op = keys.MLT_OP[eases.pop()]
            else:
                extra += list(range(a + 1, b))
        ops[a] = op
    for f in extra:
        rows[f] = sample({s: value(s, f) for s in settings})
        ops[f] = ""
    order = sorted(rows)
    first = rows[order[0]]
    if any(_shape(rows[f]) != _shape(first) for f in order):
        return first                             # the filters change with the value: played as at the first key
    out = []
    for j, (svc, props) in enumerate(first):
        merged = {}
        for k, v in props.items():
            vals = [rows[f][j][1][k] for f in order]
            if all(x == vals[0] for x in vals) or any(_number(x) is None for x in vals):
                merged[k] = v
            else:
                merged[k] = ";".join(f"{f + head}{ops.get(f, '')}={_fmt(_number(x))}" for f, x in zip(order, vals))
        out.append((svc, merged))
    return out


def filters(clip, scale: float = 1.0, head: int = 0) -> list[tuple[str, dict]]:
    """(MLT service, properties) per video effect that's on; `scale` = engine width / project width. Keyed settings
    (keys named "fx<index>.<setting>" among the clip's keys) become MLT keyframe strings counted from the clip
    wrapper's first frame (`head` = a transition's frames before the clip)."""
    from . import keys
    keyed: dict[int, list[str]] = {}
    for name in (getattr(clip, "props", {}) or {}).get("keys") or {}:
        k = keys.effect_key(name)
        if k is not None:
            keyed.setdefault(k[0], []).append(k[1])
    if not keyed:
        return _static_filters(clip, scale)
    out = []
    for i, e in enumerate(of(clip)):
        settings = [s for s in keyed.get(i, ()) if s in e and animatable(e["kind"], s)]
        own = [s for s in settings if (e["kind"], s) in OWN_ANIMATION]
        if own and e["on"]:
            ks = {s: [list(k) for k in keys.of(clip, keys.effect_name(i, s))] for s in own}
            out.extend((svc, {**props, "keys": ks}) if svc == MASK else (svc, props)
                       for svc, props in _static_filters(_One(clip, e), scale))
        elif not settings or not e["on"] or is_audio(e["kind"]):
            out.extend(_static_filters(_One(clip, e), scale))
        else:
            out.extend(_animated(clip, i, e, settings, scale, head))
    return out


def _static_filters(clip, scale: float = 1.0) -> list[tuple[str, dict]]:
    """(MLT service, properties) per video effect that's on, at its set values; `scale` = engine width / project
    width."""
    out = []
    for e in of(clip):
        if not e["on"] or is_audio(e["kind"]):
            continue
        k = e["kind"]
        if k == "blur":
            sigma = e["strength"] / 100 * 30 * scale
            if sigma > 0:
                out.append(("avfilter.gblur", {"av.sigma": f"{sigma:g}", "av.steps": 2}))
        elif k == "sharpen":
            out.append(("avfilter.unsharp", unsharp(e)))      # the matrix is odd-sized, 3..13 (FFmpeg's limit)
        elif k == "abstraction":
            radius = int(round(e["smooth"] * scale))
            if radius >= 1:                   # median keeps edges sharp while it smooths the detail inside shapes
                out.append(("avfilter.median", {"av.radius": min(radius, MEDIAN_MAX)}))
            # elbg = k-means colours of each frame; a fixed seed so a still shot doesn't shimmer
            out.append(("avfilter.elbg", {"av.codebook_length": int(e["colors"]), "av.seed": 1, "av.pal8": 0}))
        elif k == "pencil":
            # grey, softened (texture smaller than the blur draws no line), Kirsch's eight-way edges, then negated:
            # white paper, dark strokes; grey planes give the same result in any plane order MLT hands FFmpeg
            grey = {f"av.{o}{i}": c for o in "rgb" for i, c in zip("rgb", ("0.2126", "0.7152", "0.0722"))}
            out.append(("avfilter.colorchannelmixer", grey))
            if e["smooth"] > 0:
                out.append(("avfilter.gblur", {"av.sigma": f"{e['smooth'] / 100 * PENCIL_SIGMA * scale:.3f}"}))
            out.append(("avfilter.kirsch", {"av.scale": f"{PENCIL_SCALE[0] + e['lines'] / 100 * (PENCIL_SCALE[1] - PENCIL_SCALE[0]):.3f}",
                                            "av.planes": 7}))
            out.append(("avfilter.negate", {}))
        elif k == "chromatic":
            if e["strength"] > 0 and e["source"] != e["target"]:
                out.append(("avfilter.lut3d", {"av.file": adaptation_lut(e), "av.interp": "tetrahedral"}))
        elif k == "gamut_map":
            if e["limit"] < 100 or e["knee"] < 100:
                out.append(("avfilter.lut3d", {"av.file": gamut_lut(e), "av.interp": "tetrahedral"}))
        elif k == "color_compressor":
            if e["strength"] > 0:
                out.append(("avfilter.lut3d", {"av.file": compressor_lut(e), "av.interp": "tetrahedral"}))
        elif k == "beauty":
            if e["amount"] > 0:
                # an edge-keeping bilateral blur (luma steps above Edge Threshold survive), mixed over the original
                # by Amount (build.py's mask pair with a constant alpha)
                inner = [("avfilter.bilateral", {"av.sigmaS": f"{max(0.1, e['smoothing'] * scale):.3f}",
                                                  "av.sigmaR": f"{e['threshold'] / 100:.3f}", "av.planes": 7})]
                out.append((MIX, {"filters": inner, "amount": e["amount"] / 100}))
        elif k == "soften_sharpen":
            out.extend(soften_sharpen(e, scale))
        elif k == "contrast_pop":
            if e["amount"] > 0:
                # a wide unsharp mask on the light only: each pixel pushed away from its surroundings' average, so
                # textures and shapes stand out while flat areas (whose average is themselves) don't change
                size = pop_size(e["size"], scale)
                out.append(("avfilter.unsharp", {"av.luma_msize_x": size, "av.luma_msize_y": size,
                                                  "av.luma_amount": f"{e['amount'] / 100 * POP_AMOUNT:.3f}"}))
        elif k == "texture_pop":
            if e["amount"] > 0:
                # Contrast Pop's unsharp mask on a fine scale: each pixel pushed away from its nearest neighbours'
                # average, so small detail gains contrast while flat areas and the broad shape of a picture don't
                size = texture_size(e["size"], scale)
                out.append(("avfilter.unsharp", {"av.luma_msize_x": size, "av.luma_msize_y": size,
                                                  "av.luma_amount": f"{e['amount'] / 100 * TEX_AMOUNT:.3f}"}))
        elif k == "lens_flare":
            if e["brightness"] > 0:
                out.append((OVERLAY, dict(e)))
        elif k == "grid":
            if e["opacity"] > 0:
                out.append((OVERLAY, dict(e)))          # build.py: a drawn picture through MLT's watermark
        elif k == "mosaic":
            n = max(1, round(e["size"] * scale))
            out.append(("avfilter.pixelize", {"av.width": n, "av.height": n}))
        elif k == "vignette":
            if e["amount"] > 0:
                out.append(("avfilter.vignette", {"av.angle": f"{e['amount'] / 100 * math.pi / 2:.4f}"}))
        elif k == "color_stab":
            if e["strength"] > 0:
                out.append((COLOR_STAB, e))
        elif k == "deflicker":
            if e["strength"] > 0:
                out.append((DEFLICKER, dict(e)))
        elif k == "object_removal":
            out.append((REMOVAL, dict(e)))
        elif k == "magic_mask":
            out.append((MAGIC, dict(e)))
        elif k == "color_palette":
            out.append((PALETTE, dict(e)))
        elif k == "film_damage":
            if e["softness"] > 0:
                out.append(("avfilter.gblur", {"av.sigma": f"{e['softness'] / 100 * DAMAGE_SIGMA * scale:g}",
                                               "av.steps": 2}))
            if e["age"] > 0:
                out.append(("avfilter.colorchannelmixer", aged(e["age"] / 100)))
            if e["scratches"] > 0 or e["dust"] > 0:
                out.append((DAMAGE, dict(e)))
        elif k == "grain":
            if e["amount"] > 0:
                out.append(("avfilter.noise", {"av.alls": round(e["amount"]), "av.allf": "t+u"}))
        elif k == "denoise":
            # Spatial: FFmpeg's bilateral (smooths flat areas, keeps edges; hqdn3d's own spatial part hardly
            # touches one frame). Temporal: hqdn3d with its spatial part off (averages along time where still).
            if e["spatial"] > 0:
                s = e["spatial"] / 20
                out.append(("avfilter.bilateral", {"av.sigmaS": f"{max(0.1, (0.5 + 3.5 * s) * scale):.3f}",
                                                    "av.sigmaR": f"{0.02 + 0.13 * s:.3f}", "av.planes": 7}))
            if e["temporal"] > 0:
                t = e["temporal"]
                out.append(("avfilter.hqdn3d", {"av.luma_spatial": "0", "av.chroma_spatial": "0",
                                                 "av.luma_tmp": f"{t:g}", "av.chroma_tmp": f"{t * 0.75:g}"}))
        elif k == "lens":
            if e["amount"]:
                k1 = e["amount"] / 100 * 0.3
                out.append(("avfilter.lenscorrection", {"av.k1": f"{k1:.4f}", "av.k2": "0",
                                                         "av.i": "bilinear"}))
        elif k == "gamut_limit":
            if e["low"] > 0 or e["high"] < 100 or e["saturation"] < 100:
                out.append(("avfilter.lutyuv", gamut_exprs(e)))
        elif k == "deband":
            if e["strength"] > 0:
                th = 0.005 + e["strength"] / 100 * 0.045
                out.append(("avfilter.deband", {"av.1thr": f"{th:.4f}", "av.2thr": f"{th:.4f}",
                                                 "av.3thr": f"{th:.4f}", "av.range": max(4, round(16 * scale))}))
        elif k == "directional":
            # FFmpeg's dblur: radius in pixels, angle 0..360 counter-clockwise (ours -180..180, the same direction)
            radius = e["length"] * scale
            if radius >= 0.5:
                out.append(("avfilter.dblur", {"av.radius": f"{radius:.2f}", "av.angle": f"{e['angle'] % 360:g}"}))
        elif k == "scanlines":
            args = scanlines(e, scale)
            if args:
                out.append(("avfilter.drawgrid", args))
        elif k == "analog":
            out.extend(analog(e, scale))
        elif k == "box_blur":
            for args in box_blur(e, scale):
                out.append(("avfilter.avgblur", args))
        elif k == "aberration":
            n = round(e["amount"] * scale)
            if n:
                out.append(("avfilter.rgbashift", {"av.rh": n, "av.bh": -n, "av.edge": "smear"}))
        elif k == "prism_blur":
            out.extend(prism_blur(e, scale))
        elif k == "lens_correction":
            out.extend(lens_correction(e))
        elif k == "reframe_360":
            out.append((REFRAME, dict(e)))         # build.py: v360 for the frame's shape
        elif k == "mirror":
            out.append(("avfilter.vflip" if e["axis"] >= 0.5 else "avfilter.hflip", {}))
        elif k == "invert":
            out.append(("avfilter.negate", {}))
        elif k == "stabilize":
            r = max(4, min(64, round(e["range"] * scale)))
            out.append(("avfilter.deshake", {"av.rx": r - r % 4 or 4, "av.ry": r - r % 4 or 4, "av.edge": "mirror"}))
        elif k == "shake":
            if e["amount"] > 0 or e["rotation"] > 0:
                out.append((SHAKE, dict(e)))            # build.py turns it into keyed affine filter (it knows the size)
        elif k == "flicker":
            if e["amount"] > 0:
                out.append((FLICKER, dict(e)))          # build.py keys brightness on every frame (it knows the rate)
        elif k == "emboss":
            if e["strength"] > 0:
                # grey first (Rec. 709 luma in every channel), then one sum-zero kernel on every plane: MLT may hand
                # FFmpeg planar G / B / R or Y / U / V, and grey planes give the same relief either way (flat areas
                # -> the 128 bias = mid grey, no colour, as Resolve's Emboss); rdiv scales it with Strength
                grey = {f"av.{o}{i}": c for o in "rgb" for i, c in zip("rgb", ("0.2126", "0.7152", "0.0722"))}
                out.append(("avfilter.colorchannelmixer", grey))
                conv = {}
                for plane in "012":
                    conv.update({f"av.{plane}m": EMBOSS, f"av.{plane}rdiv": f"{e['strength'] / 100:.4f}",
                                 f"av.{plane}bias": 128})
                out.append(("avfilter.convolution", conv))
        elif k == "sharpen_edges":
            if e["amount"] > 0:
                out.append((EDGES, dict(e)))
        elif k == "lens_blur":
            if e["radius"] > 0:
                out.append((LENS, dict(e)))             # build.py: the pre-blur needs the engine's height
        elif k == "tilt_shift":
            if e["blur"] > 0:
                out.append((TILT, dict(e)))             # build.py draws the band's map at the engine's size
        elif k == "glow":
            out.extend(glow(e, scale))
        elif k == "light_rays":
            out.extend(light_rays(e))
        elif k == "lens_reflections":
            out.extend(lens_reflections(e, scale))
        elif k == "watercolor":
            out.extend(watercolor(e, scale))
        elif k == "collage":
            if collage(e):
                out.append((COLLAGE, e))
        elif k == "mirrors":
            out.extend(mirrors(e))
        elif k == "halftone":
            out.extend(halftone(e))
        elif k == "despill":
            out.extend(despill(e))
        elif k == "warper":
            out.extend(warper(e))
        elif k == "transform_fx":
            out.extend(transform_fx(e))
        elif k == "hsl_key":
            out.extend(hsl_key(e))
        elif k == "cst":
            out.append(("avfilter.lut3d", {"av.file": cst_lut(e), "av.interp": "tetrahedral"}))
        elif k == "aces":
            out.append(("avfilter.lut3d", {"av.file": aces_lut(e), "av.interp": "tetrahedral"}))
        elif k == "keyer_3d":
            out.extend(keyer_3d(e))
        elif k == "delta_key":
            out.extend(delta_key(e))
        elif k == "ca_removal":
            out.extend(ca_removal(e))
        elif k == "glitch":
            out.extend(glitch(e))
        elif k == "dehaze":
            out.extend(dehaze(e))
        elif k == "sky_replace":
            out.extend(sky_replace(e))
        elif k == "relight":
            out.extend(relight(e))
        elif k == "stylize":
            out.extend(stylize(e, scale))
        elif k == "false_color":
            out.extend(false_color(e))
        elif k == "edge_detect":
            out.extend(edge_detect(e))
        elif k == "jpeg_damage":
            out.extend(jpeg_damage(e, scale))
        elif k == "dead_pixel":
            expr = dead_pixel_expr(e)
            out.append(("avfilter.geq", {"av.lum_expr": expr, "av.a": alpha_of(expr)}))
        elif k == "aperture":
            if e["brightness"] > 0:
                out.append((APERTURE, dict(e)))         # build.py: fx.aperture with the engine's height
        elif k == "halation":
            out.extend(halation(e, scale))
        elif k == "film_look":
            out.extend(film_look(clip, e, scale))
        elif k == "drop_shadow":
            if e["strength"] > 0:
                out.append((SHADOW, dict(e)))           # build.py: after the transform
        elif k == "blanking_fill":
            out.append((BLANK_FILL, dict(e)))           # build.py: it needs the clip's picture shape
        elif k in WARPS:
            expr = warp_expr(e)
            if expr:
                # alpha moved with the picture (geq's option "a"): left out, the timeline (which works with alpha)
                # got a see-through clip, i.e. black
                out.append(("avfilter.geq", {"av.lum_expr": expr, "av.a": alpha_of(expr)}))
        elif k == "shape_mask":
            out.append((MASK, dict(e)))                 # build.py: the window's map through MLT's shape
        elif k == "corner_pin":
            if any(e[key] for key in EFFECTS["corner_pin"][1]):
                out.append((PIN, dict(e)))              # build.py: perspective, then the outline's alpha
        elif k == "patch":
            expr = patch_expr(e)
            out.append(("avfilter.geq", {"av.lum_expr": expr, "av.a": alpha_of(expr)}))
        elif k == "matte":
            if e["amount"]:
                out.append(("avfilter.geq", {"av.lum_expr": "p(X,Y)", "av.a": matte_alpha(e)}))
        elif k == "luma_key":
            # FFmpeg's lumakey: luma within threshold +- tolerance goes see-through, softness feathers the edge
            out.append(("avfilter.lumakey", {"av.threshold": f"{e['level'] / 100:.3f}",
                                             "av.tolerance": f"{e['range'] / 100:.3f}",
                                             "av.softness": f"{e['softness'] / 100:.3f}"}))
        elif k == "chroma_key":
            out.append(("avfilter.chromakey", {"av.color": _rgb(str(e["color"])),
                                               "av.similarity": f"{e['similarity'] / 100:.3f}",
                                               "av.blend": f"{e['blend'] / 100:.3f}"}))
            if e.get("despill", 0) > 0:
                # FFmpeg's despill: the screen channel's excess over the other two's mix is taken off, scaled by
                # its channel option (-1 = all of it); a blue screen when the key colour is bluer than green
                c = _rgb(str(e["color"]))[2:]
                screen = "blue" if int(c[4:6], 16) > int(c[2:4], 16) else "green"
                out.append(("avfilter.despill", {"av.type": screen, "av.mix": "0.5", "av.expand": "0",
                                                 f"av.{screen}": f"{-e['despill'] / 100:.3f}"}))
    return out


EMBOSS = "-2 -1 0 -1 0 1 0 1 2"   # light from the top left: right / lower edges of a bright shape come out light
FLICKER = "pr7ve.flicker"
FLICKER_DEPTH = 0.45       # Amount 100: brightness wanders between 55 % and 145 %
FLICKER_HZ = (0.5, 12.0)   # Speed 1 .. 100: new brightness targets a second


def flicker_levels(e: dict, seed: int, seconds) -> list[float]:
    """Brightness (1 = unchanged) at each time: random targets FLICKER_HZ apart, joined by a cosine so it wavers
    rather than jumps, seeded by the clip (playback, renders and Undo agree)."""
    lo, hi = FLICKER_HZ
    hz = lo + (hi - lo) * ((float(e["speed"]) - 1) / 99) ** 1.5
    depth = float(e["amount"]) / 100 * FLICKER_DEPTH
    rnd = random.Random(seed)
    targets: list[float] = []
    out = []
    for t in seconds:
        x = max(0.0, t) * hz
        i = int(x)
        while len(targets) < i + 2:
            targets.append(rnd.uniform(-1, 1))
        f = (1 - math.cos(math.pi * (x - i))) / 2
        out.append(1 + depth * (targets[i] * (1 - f) + targets[i + 1] * f))
    return out


SHAKE = "pr7ve.shake"
SHAKE_MOVE = 0.03          # Amount 100: the picture drifts up to 3 % of the frame height off centre
SHAKE_TURN = 2.0           # Rotation 100: up to 2 degrees either way
SHAKE_HZ = (0.15, 3.0)     # Speed 1 .. 100: the main wobble's rate in cycles a second


def shake_seed(clip) -> int:
    """The same clip always shakes the same way (its id), so playback, renders and Undo agree."""
    return int(hashlib.sha1(str(getattr(clip, "id", clip)).encode()).hexdigest()[:8], 16)


def shake_path(e: dict, seed: int, seconds) -> list[tuple[float, float, float]]:
    """(dx, dy as fractions of the frame height, degrees) at each time: a few sines at unrelated rates, so it never
    repeats visibly and moves smoothly (Resolve's Camera Shake); the sum stays within the amounts."""
    rnd = random.Random(seed)
    lo, hi = SHAKE_HZ
    hz = lo + (hi - lo) * ((float(e["speed"]) - 1) / 99) ** 1.5
    parts = []
    for _axis in range(3):
        parts.append([(w, hz * rnd.uniform(0.7, 1.3) * m, rnd.uniform(0, 2 * math.pi))
                      for w, m in ((0.6, 1.0), (0.3, 2.3), (0.1, 5.1))])
    move = float(e["amount"]) / 100 * SHAKE_MOVE
    turn = float(e["rotation"]) / 100 * SHAKE_TURN
    out = []
    for t in seconds:
        v = [sum(w * math.sin(2 * math.pi * f * t + ph) for w, f, ph in axis) for axis in parts]
        out.append((v[0] * move, v[1] * move, v[2] * turn))
    return out


def shake_zoom(e: dict, aspect: float) -> float:
    """How much bigger the picture is drawn so the moved and turned frame never shows an edge."""
    move = float(e["amount"]) / 100 * SHAKE_MOVE
    a = math.radians(float(e["rotation"]) / 100 * SHAKE_TURN)
    # a turned frame needs cos a + sin a * (the other side / this side) to cover its own corners
    turn = max(math.cos(a) + math.sin(a) / aspect, math.cos(a) + math.sin(a) * aspect)
    return turn + 2 * move * max(1.0, 1 / aspect) + 0.004


def describe(e: dict) -> str:
    """One line for the inspector's list."""
    bits = []
    for k, (label, lo, hi, _d, _s) in params(e["kind"]).items():
        v = e.get(k)
        bits.append(f"{label} {v}" if isinstance(v, str) else f"{label} {v:g}")
    return name(e["kind"]) + (" · " + ", ".join(bits) if bits else "")


def box_blur(e: dict, scale: float = 1.0) -> list[dict]:
    """Resolve's Box Blur as FFmpeg avgblur passes: the box's half sizes across and down (Strength in the project's
    pixels, the ratio taking from one side: +100 = across only, -100 = down only), repeated Iterations times (a box
    run twice is a tent, three times close to a Gaussian). [] when it changes nothing."""
    r = e["strength"] * scale
    t = max(-1.0, min(1.0, e["ratio"] / 100))
    sx, sy = round(r * min(1.0, 1 + t)), round(r * min(1.0, 1 - t))
    if sx < 1 and sy < 1:
        return []
    # avgblur's sizes start at 1 (0 for sizeY means "as sizeX"), so the side the ratio leaves out keeps the smallest box
    args = {"av.sizeX": max(1, sx), "av.sizeY": max(1, sy)}
    return [dict(args) for _ in range(int(round(e["iterations"])))]


def scanlines(e: dict, scale: float = 1.0) -> dict | None:
    """Resolve's Scanlines as FFmpeg drawgrid: a row of black lines `thickness` high every `spacing` (the project's
    pixels, scaled to the engine), see-through by 1 - strength. None when it changes nothing."""
    a = max(0.0, min(1.0, e["strength"] / 100))
    if a <= 0:
        return None
    gap = max(2, round(e["spacing"] * scale))
    t = max(1, min(gap - 1, round(e["thickness"] * scale)))
    # w 0 = cells as wide as the picture (no upright lines); x / y 0 = the first line at the top
    return {"av.x": 0, "av.y": 0, "av.w": 0, "av.h": gap, "av.t": t, "av.color": f"black@{a:.3f}"}


def analog(e: dict, scale: float = 1.0) -> list:
    """Analog Damage as a chain of filters that run through MLT: a sideways-only box blur (tape softness), red
    shifted right (colour bleed: chroma runs after the luma on tape), moving noise, then dim scan lines every
    ANALOG_LINE_GAP rows. Each step is left out at 0."""
    out = []
    soft = round(e["soften"] * scale)
    if soft > 0:
        out.append(("avfilter.avgblur", {"av.sizeX": soft, "av.sizeY": 1}))
    bleed = round(e["bleed"] * scale)
    if bleed:
        out.append(("avfilter.rgbashift", {"av.rh": bleed, "av.edge": "smear"}))
    if e["noise"] > 0:
        out.append(("avfilter.noise", {"av.alls": round(e["noise"] * ANALOG_NOISE), "av.allf": "t+u"}))
    lines = scanlines({"strength": e["lines"] * ANALOG_LINE_STRENGTH, "spacing": ANALOG_LINE_GAP, "thickness": 1},
                      scale)
    if lines:
        out.append(("avfilter.drawgrid", lines))
    return out


ANALOG_NOISE = 0.6              # the Noise slider's 100 = FFmpeg noise strength 60
ANALOG_LINE_GAP = 3             # project rows between scan lines
ANALOG_LINE_STRENGTH = 0.5      # the Scan lines slider's 100 = lines half see-through


def gamut_exprs(e) -> dict:
    """FFmpeg lutyuv expressions for the Gamut Limiter: luma held between Black % and White % of the video range
    (16..235, where MLT's pictures live), each chroma plane's distance from neutral held to Saturation % of its
    range (a box, as a broadcast-safe clip does)."""
    lo = 16 + 219 * e["low"] / 100
    hi = 16 + 219 * e["high"] / 100
    s = 112 * e["saturation"] / 100
    c = f"clip(val,{128 - s:.3f},{128 + s:.3f})"
    return {"av.y": f"clip(val,{lo:.3f},{hi:.3f})", "av.u": c, "av.v": c}



def shadow_offset(e: dict) -> tuple[float, float]:
    """Where the shadow falls, in frame heights (Y down): Angle 0 = to the right, 90 = up (anticlockwise, as the
    Inspector's rotation)."""
    d = e["distance"] / 100 * SHADOW_REACH
    a = math.radians(e["angle"])
    return d * math.cos(a), -d * math.sin(a)


def shadow_points(e: dict) -> list[tuple[float, float]]:
    """The sample offsets (frame heights) averaged for the shadow's soft edge: the middle and two rings."""
    radius = e["softness"] / 100 * SHADOW_SOFT
    pts = [(0.0, 0.0)]
    if radius > 0:
        for ring, (n, r) in enumerate(zip(SHADOW_RINGS, (radius / 2, radius))):
            turn = math.pi / n * ring                 # the outer ring between the inner one's samples
            pts += [(r * math.cos(2 * math.pi * k / n + turn), r * math.sin(2 * math.pi * k / n + turn))
                    for k in range(n)]
    return pts


def shadow_alpha(e: dict) -> str:
    """geq's alpha for the shadow: the picture's own alpha moved by the offset and averaged over `shadow_points`,
    times Strength, and none where the picture itself is (so the copy kept by mask_start shows there)."""
    dx, dy = shadow_offset(e)
    pts = shadow_points(e)
    taps = "+".join(f"alpha(X-({dx + ox:.5f})*H,Y-({dy + oy:.5f})*H)" for ox, oy in pts)
    return f"{e['strength'] / 100:.4f}*({taps})/{len(pts)}*(255-alpha(X,Y))/255"


def lens_points(e: dict) -> list[tuple[float, float]]:
    """Lens Blur's sample offsets (frame heights): the middle and LENS_RINGS rings out to the disc's edge, so every
    point spreads into a flat round disc (a Gaussian spreads into a cloud that fades from its middle)."""
    radius = e["radius"] / 100 * LENS_REACH
    pts = [(0.0, 0.0)]
    for ring, (n, r) in enumerate(zip(LENS_RINGS, (radius / 2, radius))):
        turn = math.pi / n * ring
        pts += [(r * math.cos(2 * math.pi * k / n + turn), r * math.sin(2 * math.pi * k / n + turn)) for k in range(n)]
    return pts


def aged(t: float) -> dict:
    """colorchannelmixer's settings for Film Damage's Age: the picture mixed t of the way to SEPIA (warm, faded)."""
    out = {}
    for i, row in enumerate("rgb"):
        for j, col in enumerate("rgb"):
            out[f"av.{row}{col}"] = f"{(1 - t) * (i == j) + t * SEPIA[i][j]:.4f}"
    return out


def _hash(v: str) -> str:
    """A repeatable 0..1 'random' number of v, as a geq expression (the same frame gives the same marks on a seek)."""
    return f"mod(abs(sin({v})*43758.5453),1)"


def damage_alpha(e: dict, part: str, height: int) -> str:
    """geq's alpha for Film Damage's marks (the alpha plane is full size: X / Y are pixels). Scratches: up to
    DAMAGE_SCRATCHES upright lines, each shown on a Scratches share of the DAMAGE_RATE steps a second at a place
    picked from the step's number; Dust: squares of a grid lit on a Dust share; both new each step."""
    step = f"floor(T*{DAMAGE_RATE})"
    if part == "scratches":
        width = max(1.0, height / 360)
        share = e["scratches"] / 100
        lines = []
        for i in range(DAMAGE_SCRATCHES):
            x = f"(W*{_hash(f'({step}+{i * 7.31 + 1:g})*12.9898')})"
            on = f"lt({_hash(f'({step}+{i * 3.77 + 0.5:g})*78.233')},{share:g})"
            lines.append(f"{on}*clip(1.5-abs(X-{x})/{width:g},0,1)")
        return f"255*clip({'+'.join(lines)},0,1)"
    size = max(2, round(height / 90))
    cell = f"floor(X/{size})*1.37+floor(Y/{size})*7.91+{step}*13.3"
    return f"255*lt({_hash(cell)},{e['dust'] / 100 * DAMAGE_DUST:g})"


def unsharp(e: dict) -> dict:
    """Sharpen's unsharp settings (odd matrix 3..grade.UNSHARP_MAX)."""
    size = max(3, min(grade.UNSHARP_MAX, int(e["radius"]) | 1))
    return {"av.luma_msize_x": size, "av.luma_msize_y": size, "av.luma_amount": f"{e['amount']:g}"}


def edge_alpha(e: dict, height: int) -> str:
    """geq's alpha for Sharpen Edges: how steep the luma is round a pixel (both ways, EDGE_STEP pixels out), minus the
    Threshold (x EDGE_LEVELS luma levels: the sharpened picture is measured, its overshoot steepens every edge),
    ramped up EDGE_RAMP times; 0 on flat areas and noise, 255 on clear edges."""
    d = max(1, round(EDGE_STEP * height / 540))
    g = f"(abs(lum(X+{d},Y)-lum(X-{d},Y))+abs(lum(X,Y+{d})-lum(X,Y-{d})))"
    return f"clip(({g}-{e['threshold'] * EDGE_LEVELS:g})*{EDGE_RAMP},0,255)"


def lens_expr(e: dict) -> str:
    """geq's sum for Lens Blur on any plane: offsets in frame heights times the plane's own scale (SW / SH: the
    colour planes can be smaller than the picture). The caller swaps p( for alpha( so the edges stay solid."""
    pts = lens_points(e)
    taps = "+".join(f"p(X+({ox:.5f})*H*SW,Y+({oy:.5f})*H*SH)" for ox, oy in pts)
    return f"({taps})/{len(pts)}"


def alpha_of(expr: str) -> str:
    """The same geq expression on the alpha plane: every p( sample becomes alpha( (clip( and other names ending in
    p are left alone)."""
    return re.sub(r"(?<![A-Za-z_])p\(", "alpha(", expr)


def patch_expr(e: dict) -> str:
    """geq's expression for Patch Replacer: inside a disc of Size % of the frame height round the Target (X / Y in %
    of the frame from the middle, Y up) the picture is taken from the same spot moved to the Source; Softness % of the
    radius fades the edge. X / Y / W / H are the plane's own and SW / SH its share of the frame, so the colour planes
    (smaller in 4:2:0 / 4:2:2) get the same disc."""
    tx = f"(0.5+({e['x'] / 100:.5f}))*W"
    ty = f"(0.5-({e['y'] / 100:.5f}))*H"
    ox = f"({(e['src_x'] - e['x']) / 100:.5f})*W"
    oy = f"({-(e['src_y'] - e['y']) / 100:.5f})*H"
    rad = f"({e['size'] / 100:.5f})*H/SH"                       # frame pixels
    soft = e["softness"] / 100
    weight = f"clip(({rad}-hypot((X-{tx})/SW,(Y-{ty})/SH))/({rad}*{soft:.4f}+1),0,1)"
    return f"p(X,Y)+(p(X+{ox},Y+{oy})-p(X,Y))*{weight}"


def matte_alpha(e: dict) -> str:
    """geq's alpha for Alpha Matte Shrink and Grow: the smallest (shrink, Amount < 0) or largest (grow) alpha over a
    disc of MATTE_REACH x |Amount| / 100 frame heights (the middle, a half-radius ring and the full ring: 17 taps).
    The alpha plane is full size, so H alone scales the offsets."""
    reach = abs(e["amount"]) / 100 * MATTE_REACH
    pts = [(0.0, 0.0)]
    for ring, r in enumerate((reach / 2, reach)):
        pts += [(r * math.cos(2 * math.pi * k / 8 + math.pi / 8 * ring),
                 r * math.sin(2 * math.pi * k / 8 + math.pi / 8 * ring)) for k in range(8)]
    fn = "min" if e["amount"] < 0 else "max"
    out = None
    for ox, oy in pts:
        tap = f"alpha(X+({ox:.5f})*H,Y+({oy:.5f})*H)"
        out = tap if out is None else f"{fn}({out},{tap})"
    return out


def watercolor(e: dict, scale: float) -> list:
    """Resolve FX Watercolor as FFmpeg filters: median (the brush: detail inside shapes smoothed away, edges kept),
    bilateral (the wash: colours flatten into soft areas, a hard edge between two colours stays), colorlevels (the
    paleness: every channel's output starts above black, as pigment on white paper) and noise without its temporal
    flag (the paper's grain: the same pattern on every frame, so it doesn't crawl). Each is left out at 0."""
    out = []
    radius = int(round(e["brush"] * scale))
    if radius >= 1:
        out.append(("avfilter.median", {"av.radius": min(radius, MEDIAN_MAX)}))
    if e["wash"] > 0:
        out.append(("avfilter.bilateral", {"av.sigmaS": f"{max(0.1, e['wash'] * scale):.3f}",
                                           "av.sigmaR": f"{WATER_RANGE:.3f}", "av.planes": 7}))
    if e["pale"] > 0:
        floor = f"{e['pale'] / 100 * WATER_PALE:.4f}"
        out.append(("avfilter.colorlevels", {"av.romin": floor, "av.gomin": floor, "av.bomin": floor}))
    if e["paper"] > 0:
        out.append(("avfilter.noise", {"av.alls": max(1, round(e["paper"] * WATER_PAPER)), "av.allf": "u"}))
    return out


def jpeg_damage(e: dict, scale: float) -> list:
    """Resolve FX JPEG Damage: what a very low JPEG quality does, made with FFmpeg filters. Damage = 1 - Quality / 100.
    Each Block size square (on the frame's grid, as JPEG's 8 x 8 blocks) is averaged by pixelize and mixed over the
    picture at Damage (MIX: the detail inside a block fades, its edges show), then lutyuv quantises Y, U and V in steps
    of 1 + Damage x JPEG_STEPS (the banding of coarse quantisers). Quality 100 leaves the picture alone."""
    damage = (100.0 - e["quality"]) / 100
    if damage <= 0:
        return []
    n = max(2, round(e["block"] * scale))
    out = [(MIX, {"filters": [("avfilter.pixelize", {"av.width": n, "av.height": n})], "amount": damage})]
    step = 1 + round(damage * JPEG_STEPS)
    if step >= 2:
        q = f"clip(floor(val/{step})*{step}+{step // 2},minval,maxval)"
        out.append(("avfilter.lutyuv", {"av.y": q, "av.u": q, "av.v": q}))
    return out


def edge_expr(e: dict) -> str:
    """Edge Detect's luma: the Sobel gradient of the luma plane (3 x 3, its size / 4 = a full step from black to white
    reads 255), less Threshold, times Strength, on black (video range 16..235)."""
    def p(x, y):
        return f"p(X+{x},Y+{y})"
    gx = f"({p(1, -1)}+2*{p(1, 0)}+{p(1, 1)}-{p(-1, -1)}-2*{p(-1, 0)}-{p(-1, 1)})"
    gy = f"({p(-1, 1)}+2*{p(0, 1)}+{p(1, 1)}-{p(-1, -1)}-2*{p(0, -1)}-{p(1, -1)})"
    floor = e["threshold"] / 100 * EDGE_FLOOR
    gain = e["strength"] / 100 * EDGE_GAIN
    return f"clip(16+(hypot({gx},{gy})/4-{floor:.3f})*{gain:.4f},16,235)"


def edge_detect(e: dict) -> list:
    """Resolve FX Edge Detect as one geq (FFmpeg's edgedetect / sobel give black or wrong planes through MLT 7.22):
    the luma's Sobel edges, chroma set to 128 (grey lines; giving only lum_expr would run it on the chroma planes too
    and tint them), alpha kept. Blend lays it over the original at 1 - Blend (fx.MIX)."""
    edges = ("avfilter.geq", {"av.lum_expr": edge_expr(e), "av.cb_expr": "128", "av.cr_expr": "128",
                               "av.a": "alpha(X,Y)"})
    if e["blend"] <= 0:
        return [edges]
    if e["blend"] >= 100:
        return []
    return [(MIX, {"filters": [edges], "amount": 1 - e["blend"] / 100})]


def collage_cell(e: dict) -> tuple:
    """Video Collage's cell as (x, y, w, h) in % of the frame: COLUMNS x ROWS cells with GAP % of the frame's width
    (between columns and round the edge) and of its height (between rows); COLUMN / ROW counted from 1 at the top
    left, clamped to the grid."""
    cols, rows = max(1, round(e["columns"])), max(1, round(e["rows"]))
    col = min(cols, max(1, round(e["column"]))) - 1
    row = min(rows, max(1, round(e["row"]))) - 1
    g = e["gap"]
    w = (100 - g * (cols + 1)) / cols
    h = (100 - g * (rows + 1)) / rows
    return g + col * (w + g), g + row * (h + g), w, h


COLLAGE = "pr7ve.collage"   # Video Collage: build.py's collage_filters (the affine below, then the cell's mask)


def collage(e: dict) -> list:
    """Resolve FX Video Collage: the picture scaled to cover its cell (`collage_cell`, aspect kept, centred) by an
    affine filter over a see-through background, so the tracks below show round it; build.py then cuts what spills
    past the cell with a `shape` mask. [] for one cell with no gap."""
    x, y, w, h = collage_cell(e)
    if w >= 100 and h >= 100:
        return []
    return [("affine", {"background": "color:#00000000", "transition.rect": f"{x:.4f}% {y:.4f}% {w:.4f}% {h:.4f}% 1",
                        "transition.distort": 0, "transition.fill": 1})]


HSL_SOFT = 0.3             # Softness 100: each range's edge fades over 30 % of its scale (hue: of half a turn)


def hsl_key_expr(e: dict) -> str:
    """The HSL Keyer's alpha as a geq (RGB mode) expression: how far the pixel lies inside the hue band (HSV hue from
    atan2(sqrt 3 (g - b), 2r - g - b), in degrees), above Saturation low (HSV saturation) and between the Luminance
    limits (Rec. 709 luma), each edge faded over Softness; inside = keyed out (alpha 0), Invert the other way."""
    s = max(1e-3, e["softness"] / 100 * HSL_SOFT)
    r, g, b = "r(X,Y)", "g(X,Y)", "b(X,Y)"
    mx, mn = f"max({r},max({g},{b}))", f"min({r},min({g},{b}))"
    hue = f"mod(atan2(1.7320508*({g}-{b}),2*{r}-{g}-{b})*57.29578+360,360)"
    dist = f"abs(mod({hue}-{e['hue']:.2f}+540,360)-180)/180"
    half = min(1.0, e["width"] / 360)
    in_hue = f"clip(({half:.5f}-{dist})/{s:.5f}+0.5,0,1)"
    sat = f"({mx}-{mn})/max({mx},1)"
    in_sat = f"clip(({sat}-{e['sat_low'] / 100:.5f})/{s:.5f}+0.5,0,1)"
    lum = f"(0.2126*{r}+0.7152*{g}+0.0722*{b})/255"
    in_lum = (f"clip(({lum}-{e['lum_low'] / 100:.5f})/{s:.5f}+0.5,0,1)"
              f"*clip(({e['lum_high'] / 100:.5f}-{lum})/{s:.5f}+0.5,0,1)")
    inside = f"({in_hue}*{in_sat}*{in_lum})"
    keep = inside if e["invert"] >= 0.5 else f"(1-{inside})"
    return f"alpha(X,Y)*{keep}"


CST_ORDER = ("slog3", "vlog", "logc3")      # the Color Space Transform effect's Input 1 / 2 / 3


def cst_grade(e: dict) -> dict:
    """The effect's settings as the COLOR page's node keys (grade.color_space reads cst_in / cst_tone)."""
    i = min(len(CST_ORDER), max(1, round(e["input"]))) - 1
    return {"cst_in": CST_ORDER[i], "cst_tone": "simple" if e["tone"] >= 0.5 else "none"}


def cst_table(e: dict, size: int = 33):
    """The effect as a 3D table [b, g, r, 3]: grade.color_space (the node's own transform) on every colour."""
    import numpy as np
    axis = np.linspace(0.0, 1.0, size, dtype=np.float32)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    v = np.stack([r, g, b], axis=-1)
    return np.clip(grade.color_space(cst_grade(e), v), 0.0, 1.0)


ACES_ORDER = ("acescct", "acescc", "acescg", "aces2065")     # the ACES Transform's Input 1 .. 4
# AP0 / AP1 (D60) -> Rec. 709 (D65, Bradford), from the ACES specification's published matrices
AP0_TO_AP1 = ((1.4514393161, -0.2365107469, -0.2149285693), (-0.0765537734, 1.1762296998, -0.0996759264),
              (0.0083161484, -0.0060324498, 0.9977163014))
AP1_TO_709 = ((1.70505, -0.62179, -0.08326), (-0.13026, 1.14080, -0.01055), (-0.02400, -0.12897, 1.15297))
# Stephen Hill's fit of ACES's RRT + Rec. 709 ODT on AP1 values (the "ACES fitted" curve; 18 % grey -> ~0.1)
ACES_FIT = (0.0245786, 0.000090537, 0.983729, 0.4329510, 0.238081)


def aces_decode(code, which: str):
    """ACES code values (numpy) -> linear AP1 values."""
    import numpy as np
    v = np.asarray(code, dtype=np.float64)
    if which == "acescct":
        return np.where(v <= 0.155251141552511, (v - 0.0729055341958355) / 10.5402377416545,
                        2.0 ** (v * 17.52 - 9.72))
    if which == "acescc":
        return np.where(v < (9.72 - 15) / 17.52, (2.0 ** (v * 17.52 - 9.72) - 2.0 ** -16) * 2.0,
                        2.0 ** (v * 17.52 - 9.72))
    if which == "aces2065":
        return v @ np.array(AP0_TO_AP1).T
    return v


def aces_render(ap1, exposure: float = 0.0):
    """Linear AP1 -> display Rec. 709 (2.4 gamma, 0..1): the fitted RRT + ODT, then AP1 -> Rec. 709."""
    import numpy as np
    x = np.asarray(ap1, dtype=np.float64) * (2.0 ** exposure)
    a, b, c, d, f = ACES_FIT
    t = (x * (x + a) - b) / (x * (c * x + d) + f)
    rgb = np.clip(t @ np.array(AP1_TO_709).T, 0.0, 1.0)
    return rgb ** (1 / 2.4)


def aces_table(e: dict, size: int = 33):
    """The effect as a 3D table [b, g, r, 3]."""
    import numpy as np
    axis = np.linspace(0.0, 1.0, size)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    which = ACES_ORDER[min(len(ACES_ORDER), max(1, round(e["input"]))) - 1]
    return aces_render(aces_decode(np.stack([r, g, b], axis=-1), which), e["exposure"]).astype(np.float32)


def aces_lut(e: dict) -> str:
    """The table as a .cube in the LUT folder, kept by its settings."""
    import os
    which = ACES_ORDER[min(len(ACES_ORDER), max(1, round(e["input"]))) - 1]
    k = hashlib.sha1(f"aces1|{which}|{e['exposure']:.3f}".encode()).hexdigest()[:20]
    folder = grade.lut_folder()
    path = os.path.join(folder, f"aces-{k}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        rows = aces_table(e).reshape(-1, 3)
        body = "\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in rows.tolist())
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(f"TITLE \"PR7-VE ACES Transform\"\nLUT_3D_SIZE 33\n{body}\n")
        os.replace(part, path)
    return path


def cst_lut(e: dict) -> str:
    """The table as a .cube in the LUT folder, kept by its settings."""
    import os
    g = cst_grade(e)
    k = hashlib.sha1(f"cst1|{g['cst_in']}|{g['cst_tone']}".encode()).hexdigest()[:20]
    folder = grade.lut_folder()
    path = os.path.join(folder, f"cst-{k}.cube")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        rows = cst_table(e).reshape(-1, 3)
        body = "\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in rows.tolist())
        part = f"{path}.{os.getpid()}.part"
        with open(part, "w", encoding="ascii", newline="\n") as fh:
            fh.write(f"TITLE \"PR7-VE Color Space Transform\"\nLUT_3D_SIZE 33\n{body}\n")
        os.replace(part, path)
    return path


KEY3D_SOFT = 0.5        # 3D Keyer: Softness 100 fades the edge over this distance (the colour cube's diagonal = 1)


def ycc(r: float, g: float, b: float) -> tuple[float, float, float]:
    """Rec. 709 luma and the two colour differences of an 0..255 RGB, each 0..1 (Cb / Cr within +-0.5)."""
    y = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
    return y, (b / 255 - y) / 1.8556, (r / 255 - y) / 1.5748


def keyer_3d_distance(e: dict, rgb) -> float:
    """How far `rgb` lies from the key colour, the rule `keyer_3d_expr` writes: Euclidean in (luma x Luma weight, Cb,
    Cr), so a shadow or highlight of the screen (the same colour differences, another luma) stays near it."""
    c = _rgb(str(e["color"]))[2:]
    key = ycc(int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    px = ycc(*rgb)
    k = e["luma"] / 100
    return math.sqrt((k * (px[0] - key[0])) ** 2 + (px[1] - key[1]) ** 2 + (px[2] - key[2]) ** 2)


def keyer_3d_expr(e: dict) -> str:
    """The 3D Keyer's alpha as a geq (RGB mode) expression: inside Range of the key colour (`keyer_3d_distance`) =
    keyed out, faded over Softness x KEY3D_SOFT past it; Invert keeps only the near colours."""
    c = _rgb(str(e["color"]))[2:]
    ky, kb, kr = ycc(int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    r, g, b = "r(X,Y)", "g(X,Y)", "b(X,Y)"
    y = f"((0.2126*{r}+0.7152*{g}+0.0722*{b})/255)"
    cb, cr = f"(({b}/255-{y})/1.8556)", f"(({r}/255-{y})/1.5748)"
    k = e["luma"] / 100
    d = f"sqrt(pow({k:.4f}*({y}-{ky:.5f}),2)+pow({cb}-{kb:.5f},2)+pow({cr}-{kr:.5f},2))"
    s = max(1e-3, e["softness"] / 100 * KEY3D_SOFT)
    inside = f"clip(({e['range'] / 100 * 0.5:.5f}-{d})/{s:.5f}+0.5,0,1)"
    keep = inside if e["invert"] >= 0.5 else f"(1-{inside})"
    return f"alpha(X,Y)*{keep}"


def keyer_3d(e: dict) -> list:
    """Resolve FX 3D Keyer: one geq in RGB mode, the colours kept and the alpha from `keyer_3d_expr`."""
    return [("avfilter.geq", {"av.r": "r(X,Y)", "av.g": "g(X,Y)", "av.b": "b(X,Y)", "av.a": keyer_3d_expr(e)})]


def _delta_parts(e: dict):
    """(screen channel, the two others, balance 0..1, the screen colour's own difference) for the Delta Keyer."""
    c = _rgb(str(e["color"]))[2:]
    key = [int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)]
    s = max(range(3), key=lambda i: key[i])
    o1, o2 = [i for i in range(3) if i != s]
    bal = e["balance"] / 100
    own = key[s] - (bal * key[o1] + (1 - bal) * key[o2])
    return s, o1, o2, bal, max(own, 1.0)


def delta_alpha(e: dict, rgb) -> float:
    """The Delta Keyer's alpha (0 = keyed out) for an RGB pixel 0..255, the rule `delta_key` writes as a geq: how far
    the screen channel stands above the balanced mix of the other two, as a share of the screen colour's own (x Gain),
    turned into alpha, then Clean Black / Clean White push the matte's greys to 0 / 1."""
    s, o1, o2, bal, own = _delta_parts(e)
    d = rgb[s] - (bal * rgb[o1] + (1 - bal) * rgb[o2])
    a = 1 - min(1.0, max(0.0, e["gain"] / 100 * d / own))
    lo, hi = e["clean_black"] / 200, 1 - e["clean_white"] / 200
    a = min(1.0, max(0.0, (a - lo) / max(1e-3, hi - lo)))
    return 1 - a if e["invert"] >= 0.5 else a


def delta_colour(e: dict, rgb) -> tuple:
    """What stays of a pixel's colour: the screen channel brought down towards the others' mix (Spill removal)."""
    s, o1, o2, bal, _own = _delta_parts(e)
    out = list(rgb)
    mix = bal * rgb[o1] + (1 - bal) * rgb[o2]
    out[s] = rgb[s] - e["despill"] / 100 * max(0.0, rgb[s] - mix)
    return tuple(out)


def delta_key(e: dict) -> list:
    """Fusion's Delta Keyer as one geq in RGB mode (`delta_alpha` / `delta_colour` are the rule in Python)."""
    s, o1, o2, bal, own = _delta_parts(e)
    ch = ["r(X,Y)", "g(X,Y)", "b(X,Y)"]
    mix = f"({bal:.4f}*{ch[o1]}+{1 - bal:.4f}*{ch[o2]})"
    d = f"({ch[s]}-{mix})"
    a = f"(1-clip({e['gain'] / 100:.4f}*{d}/{own:.4f},0,1))"
    lo, hi = e["clean_black"] / 200, 1 - e["clean_white"] / 200
    a = f"clip(({a}-{lo:.4f})/{max(1e-3, hi - lo):.4f},0,1)"
    if e["invert"] >= 0.5:
        a = f"(1-{a})"
    colours = list(ch)
    if e["despill"] > 0:
        colours[s] = f"({ch[s]}-{e['despill'] / 100:.4f}*max(0,{ch[s]}-{mix}))"
    return [("avfilter.geq", {"av.r": colours[0], "av.g": colours[1], "av.b": colours[2],
                              "av.a": f"alpha(X,Y)*{a}"})]


def hsl_key(e: dict) -> list:
    """Resolve FX HSL Keyer: one geq in RGB mode, the colours kept and the alpha from `hsl_key_expr`."""
    return [("avfilter.geq", {"av.r": "r(X,Y)", "av.g": "g(X,Y)", "av.b": "b(X,Y)", "av.a": hsl_key_expr(e)})]


def mirrors_point(e: dict, w: float, h: float, px: float, py: float) -> tuple[float, float]:
    """Where Mirrors samples for the pixel (px, py) in a w x h frame (the rule `mirrors` writes as a geq): the line
    runs through the frame's middle moved by Position (% of the frame, Y up) at right angles to the direction Angle
    (degrees anticlockwise from pointing right); pixels behind the line take the reflection of those in front."""
    a = math.radians(e["angle"])
    nx, ny = math.cos(a), -math.sin(a)
    cx, cy = w * (0.5 + e["x"] / 100), h * (0.5 - e["y"] / 100)
    d = min(0.0, (px - cx) * nx + (py - cy) * ny)
    return px - 2 * d * nx, py - 2 * d * ny


EDGES = ("transparent", "stretch", "repeat", "mirror")


def transform_point(e: dict, w: float, h: float, px: float, py: float) -> tuple[float, float]:
    """Where Transform samples for the output pixel (px, py) of a w x h frame, before the edge rule: the picture is
    zoomed about its middle, turned Rotate degrees anticlockwise and moved by Pan / Tilt (% of the frame, Tilt up), so
    the sample is that move undone (the rule `transform_fx` writes as a geq)."""
    a = math.radians(e["angle"])
    z = e["zoom"] / 100
    u = px - w / 2 - w * e["x"] / 100
    v = h / 2 - py - h * e["y"] / 100
    su, sv = (u * math.cos(a) + v * math.sin(a)) / z, (-u * math.sin(a) + v * math.cos(a)) / z
    return w / 2 + su, h / 2 - sv


def _edge(x: str, size: str, rule: str) -> str:
    if rule == "repeat":
        return f"mod(mod({x},{size})+{size},{size})"
    if rule == "mirror":
        return f"({size}-abs(mod(mod({x},2*{size})+2*{size},2*{size})-{size}))"
    return x                                           # geq holds a sample past the edge at the edge (stretch)


def transform_fx(e: dict) -> list:
    """Resolve FX Transform: one geq in RGB mode sampling at `transform_point`, past the frame by the Edges rule
    (EDGES); see-through edges take the alpha away outside. Nothing at the neutral settings."""
    if e["zoom"] == 100 and e["x"] == 0 and e["y"] == 0 and e["angle"] == 0:
        return []
    a = math.radians(e["angle"])
    z = e["zoom"] / 100
    c, s = math.cos(a) / z, math.sin(a) / z
    u = f"(X-W/2-W*{e['x'] / 100:.5f})"
    v = f"(H/2-Y-H*{e['y'] / 100:.5f})"
    sx = f"(W/2+{u}*{c:.6f}+{v}*{s:.6f})"
    sy = f"(H/2+{u}*{s:.6f}-{v}*{c:.6f})"
    rule = EDGES[max(0, min(3, int(round(e["edges"]))))]
    x, y = _edge(sx, "W", rule), _edge(sy, "H", rule)
    alpha = f"alpha({x},{y})"
    if rule == "transparent":
        alpha += f"*gte({sx},0)*lt({sx},W)*gte({sy},0)*lt({sy},H)"
    return [("avfilter.geq", {f"av.{ch}": f"{ch}({x},{y})" for ch in "rgb"} | {"av.a": alpha})]


def mirrors(e: dict) -> list:
    """Resolve FX Mirrors: one geq in RGB mode; colours and alpha sampled at `mirrors_point`."""
    a = math.radians(e["angle"])
    nx, ny = math.cos(a), -math.sin(a)
    cx, cy = f"W*{0.5 + e['x'] / 100:.5f}", f"H*{0.5 - e['y'] / 100:.5f}"
    d = f"min(0,(X-{cx})*{nx:.6f}+(Y-{cy})*{ny:.6f})"
    sx, sy = f"X-2*{d}*{nx:.6f}", f"Y-2*{d}*{ny:.6f}"
    return [("avfilter.geq", {f"av.{c}": f"{c}({sx},{sy})" for c in "rgb"} | {"av.a": f"alpha({sx},{sy})"})]


WARP_PINS = (1, 2, 3)


def warper_pins(e: dict) -> list:
    """The pins that move: [(to_x, to_y, dx, dy)] in frame shares from the top left (y down)."""
    out = []
    for i in WARP_PINS:
        dx, dy = e[f"dx{i}"] / 100, -e[f"dy{i}"] / 100
        if dx or dy:
            x, y = 0.5 + e[f"x{i}"] / 100, 0.5 - e[f"y{i}"] / 100
            out.append((x + dx, y + dy, dx, dy))
    return out


def warper_point(e: dict, w: int, h: int, x: float, y: float) -> tuple[float, float]:
    """Where the picture at pixel (x, y) is read from: each pin pulls its moved point back by its move, by a
    Gaussian weight of the distance (frame heights) to it over Reach."""
    reach = e["reach"] / 100
    sx, sy = x, y
    for tx, ty, dx, dy in warper_pins(e):
        d2 = ((x / w - tx) * w / h) ** 2 + (y / h - ty) ** 2
        k = math.exp(-d2 / (reach * reach))
        sx -= k * dx * w
        sy -= k * dy * h
    return sx, sy


def warper(e: dict) -> list:
    """Resolve FX Warper as one geq in RGB mode sampling at `warper_point`; [] when no pin moves."""
    pins = warper_pins(e)
    if not pins:
        return []
    r2 = (e["reach"] / 100) ** 2
    sx, sy = "X", "Y"
    for tx, ty, dx, dy in pins:
        k = f"exp(-(pow((X/W-{tx:.5f})*W/H,2)+pow(Y/H-{ty:.5f},2))/{r2:.6f})"
        sx += f"-{k}*{dx:.5f}*W"
        sy += f"-{k}*{dy:.5f}*H"
    return [("avfilter.geq", {f"av.{c}": f"{c}({sx},{sy})" for c in "rgb"} | {"av.a": f"alpha({sx},{sy})"})]


DESPILL_LIMITS = ("({a}+{b})/2", "({a}+{b})", "max({a},{b})")   # average / double average / the larger


def despill_rgb(rgb, e: dict):
    """The rule in Python (floats 0..255, shape (..., 3)): the screen's channel s is held to at most `limit` of the
    other two; Amount of the way; Keep brightness adds the luma taken back evenly to all three."""
    import numpy as np
    rgb = np.asarray(rgb, float)
    si = 1 if int(round(e["screen"])) == 0 else 2
    a, b = [rgb[..., i] for i in (0, 1, 2) if i != si]
    m = int(round(e["method"]))
    limit = (a + b) / 2 if m == 0 else np.minimum(a + b, 255) if m == 1 else np.maximum(a, b)
    spill = np.maximum(rgb[..., si] - limit, 0) * e["amount"] / 100
    out = rgb.copy()
    out[..., si] -= spill
    if e["keep"] >= 0.5:
        luma = (0.2126, 0.7152, 0.0722)[si] * spill
        out += luma[..., None]
    return np.clip(out, 0, 255)


def despill(e: dict) -> list:
    """Resolve's Despill as one geq in RGB mode (see `despill_rgb`); [] at Amount 0."""
    if e["amount"] <= 0:
        return []
    si = 1 if int(round(e["screen"])) == 0 else 2
    ch = "rgb"
    s = f"{ch[si]}(X,Y)"
    a, b = [f"{c}(X,Y)" for i, c in enumerate(ch) if i != si]
    m = int(round(e["method"]))
    limit = f"min({a}+{b},255)" if m == 1 else DESPILL_LIMITS[m].format(a=a, b=b)
    spill = f"max({s}-{limit},0)*{e['amount'] / 100:.4f}"
    back = f"+{(0.2126, 0.7152, 0.0722)[si]:.4f}*{spill}" if e["keep"] >= 0.5 else ""
    exprs = {}
    for i, c in enumerate(ch):
        own = f"{c}(X,Y)" + (f"-{spill}" if i == si else "")
        exprs[f"av.{c}"] = f"clip({own}{back},0,255)"
    return [("avfilter.geq", exprs | {"av.a": "alpha(X,Y)"})]


HALF_REACH = math.sqrt(0.5)   # a dot at full ink just covers its cell (its radius = half the cell's diagonal)


def halftone_cell(e: dict, w: float, h: float, px: float, py: float) -> tuple[float, float, float]:
    """(the middle of the grid cell holding the pixel (px, py), x then y, and the pixel's distance from it, in cell
    sizes): the grid is turned by Angle (anticlockwise) about the frame's top-left, cells Dot size % of the height."""
    s = h * e["size"] / 100
    a = math.radians(e["angle"])
    u = (px * math.cos(a) - py * math.sin(a)) / s
    v = (px * math.sin(a) + py * math.cos(a)) / s
    cu, cv = math.floor(u) + 0.5, math.floor(v) + 0.5
    x = (cu * math.cos(a) + cv * math.sin(a)) * s
    y = (-cu * math.sin(a) + cv * math.cos(a)) * s
    return x, y, math.hypot(u - cu, v - cv)


def halftone_ink(value: float, distance: float) -> bool:
    """Whether a pixel `distance` cell sizes from its dot's middle is inked when the dot's place has `value` (0 dark ..
    1 light): the dot's area follows the darkness, so its radius is HALF_REACH x sqrt(1 - value)."""
    return distance < HALF_REACH * math.sqrt(max(0.0, 1 - value))


def halftone(e: dict) -> list:
    """Resolve FX Halftone: one geq in RGB mode. Each pixel finds its cell on the turned grid (`halftone_cell`), reads
    the picture at the cell's middle and is ink (0) inside that value's dot (`halftone_ink`), paper (255) outside;
    Color 0 uses the luma for all three channels (black ink), 1 each channel's own value (coloured dots); Mix lays the
    result over the picture."""
    m = e["mix"] / 100
    if m <= 0:
        return []
    a = math.radians(e["angle"])
    c, s = f"{math.cos(a):.6f}", f"{math.sin(a):.6f}"
    size = f"(H*{e['size'] / 100:g})"
    cell = (f"st(1,(X*{c}-Y*{s})/{size});st(2,(X*{s}+Y*{c})/{size});"
            f"st(3,floor(ld(1))+0.5);st(4,floor(ld(2))+0.5);"
            f"st(5,(ld(3)*{c}+ld(4)*{s})*{size});st(6,(-ld(3)*{s}+ld(4)*{c})*{size});"
            f"st(7,hypot(ld(1)-ld(3),ld(2)-ld(4)));")

    def at(ch):
        return f"{ch}(clip(ld(5),0,W-1),clip(ld(6),0,H-1))"

    luma = f"(0.2126*{at('r')}+0.7152*{at('g')}+0.0722*{at('b')})"

    def channel(ch):
        value = luma if e["color"] < 0.5 else at(ch)
        dot = f"255*gte(ld(7),{HALF_REACH:.6f}*sqrt(max(0,1-{value}/255)))"
        return f"{cell}{ch}(X,Y)*{1 - m:.4f}+{dot}*{m:.4f}"
    return [("avfilter.geq", {"av.r": channel("r"), "av.g": channel("g"), "av.b": channel("b"),
                              "av.a": "alpha(X,Y)"})]


GLITCH_MAX = 0.2        # Digital Glitch: Strength 100 tears a band up to this share of the width either way


def glitch_parts(e: dict) -> tuple[str, str] | None:
    """(the sideways move of the pixel's band, its colour split) as geq expressions of X / Y / T in pixels, or None
    when nothing is torn. Bands are Block size % of the height; each Changes-a-second step a band is torn when its
    hash falls under Amount, by a hashed share of Strength x GLITCH_MAX of the width."""
    if e["amount"] <= 0 or e["strength"] <= 0 and e["split"] <= 0:
        return None
    step = f"floor(T*{e['speed']:g})"
    band = f"floor(Y/(H*{e['size'] / 100:g}))"
    on = f"lt({_hash(f'({band}*1.37+{step}*13.3+0.5)*12.9898')},{e['amount'] / 100:g})"
    move = f"{on}*({_hash(f'({band}*7.91+{step}*3.1+0.25)*78.233')}-0.5)*2*W*{e['strength'] / 100 * GLITCH_MAX:g}"
    return move, f"{on}*W*{e['split'] / 100:g}"


def glitch(e: dict) -> list:
    """Resolve FX Digital Glitch: one geq in RGB mode; each channel (and alpha) read from its torn band's place,
    red and blue a Color split either side of green. The same frame tears the same way on every play (hashes of T)."""
    parts = glitch_parts(e)
    if parts is None:
        return []
    move, split = parts
    return [("avfilter.geq", {"av.r": f"r(X+({move})+({split}),Y)", "av.g": f"g(X+({move}),Y)",
                              "av.b": f"b(X+({move})-({split}),Y)", "av.a": f"alpha(X+({move}),Y)"})]


def ca_removal(e: dict) -> list:
    """Resolve FX Chromatic Aberration Removal: a lens's lateral fault draws red and blue a little larger or smaller
    than green, so fringes grow towards the corners. Each of them is scaled about the middle by 1 + value / 100 (a
    positive value pulls a too-large channel in), green kept: one geq in RGB mode, alpha kept; [] when both are 0."""
    red, blue = e["red"], e["blue"]
    if not red and not blue:
        return []
    def channel(c, v):
        k = 1 + v / 100
        return f"{c}(W/2+(X-W/2)*{k:.5f},H/2+(Y-H/2)*{k:.5f})" if v else f"{c}(X,Y)"
    return [("avfilter.geq", {"av.r": channel("r", red), "av.g": "g(X,Y)", "av.b": channel("b", blue),
                              "av.a": "alpha(X,Y)"})]


def false_color(e: dict) -> list:
    """Resolve FX False Color: the picture's Rec. 709 luma painted in `falsecolor.BANDS` (the viewer aid's bands, in
    the family's colours), the rest as dimmed grey; Mix lays it over the picture. One geq in RGB mode: ld(0) = luma
    0..1 (geq's own Y is the row)."""
    from . import falsecolor
    m = e["mix"] / 100
    if m <= 0:
        return []
    luma = "st(0,(0.2126*r(X,Y)+0.7152*g(X,Y)+0.0722*b(X,Y))/255);"
    def channel(i, c):
        out = f"ld(0)*{255 * falsecolor.GREY_DIM:.3f}"
        for lo, hi, _name, colour in reversed(falsecolor.BANDS):
            if colour is not None:
                out = f"if(gte(ld(0),{lo})*lt(ld(0),{hi}),{colour[i]},{out})"
        return f"{luma}clip({c}(X,Y)*{1 - m:.4f}+({out})*{m:.4f},0,255)"
    return [("avfilter.geq", {"av.r": channel(0, "r"), "av.g": channel(1, "g"), "av.b": channel(2, "b"),
                              "av.a": "alpha(X,Y)"})]


STEREO_MAPS = ("val(0)", "val(1)"), ("val(1)", "val(0)"), ("val(0)", "val(0)"), ("val(1)", "val(1)"), \
    ("(val(0)+val(1))/2", "(val(0)+val(1))/2")


def stereo_fixer_exprs(e: dict) -> str:
    """Fairlight's Stereo Fixer as FFmpeg aeval's two channel expressions ("left|right"): Channels picks what each
    side plays (STEREO_MAPS: as is, swapped, left on both, right on both, mono), Invert flips a side's polarity. ""
    when it changes nothing."""
    m = int(round(e["mapping"]))
    left, right = STEREO_MAPS[max(0, min(len(STEREO_MAPS) - 1, m))]
    if e["invert_left"] >= 0.5:
        left = f"-({left})"
    if e["invert_right"] >= 0.5:
        right = f"-({right})"
    exprs = f"{left}|{right}"
    return "" if exprs == "val(0)|val(1)" else exprs


def dehaze(e: dict) -> list:
    """Resolve FX Dehaze with the dark channel prior (He et al.), per pixel: a clear scene's pixels nearly always have
    one dark channel, so a pixel's darkest channel says how much haze (the airlight A = Haze level of white) lies over
    it. Transmission t = 1 - w x dark / A (w = Strength x DEHAZE_MAX, never under DEHAZE_T); the scene comes back as
    (I - A (1 - t)) / t in each channel. One geq in RGB mode (r / g / b read all three channels), alpha kept."""
    w = e["strength"] / 100 * DEHAZE_MAX
    if w <= 0:
        return []
    a = e["haze"] / 100 * 255
    dark = "min(r(X,Y),min(g(X,Y),b(X,Y)))"
    t = f"max({DEHAZE_T},1-{w:.4f}*{dark}/{a:.2f})"
    def channel(c):
        return f"clip(({c}(X,Y)-{a:.2f}*(1-{t}))/{t},0,255)"
    return [("avfilter.geq", {"av.r": channel("r"), "av.g": channel("g"), "av.b": channel("b"),
                              "av.a": "alpha(X,Y)"})]


EXP_RELEASE_MAX = 20.0   # ms: MLT starts each frame's compand afresh, so a slower release never settles in time


def expander_out(e: dict, level_db: float) -> float:
    """The Expander's steady output level for a level in dB: over the threshold untouched; under it the distance
    times Ratio, but never more than Range dB lower than it came in."""
    t = e["threshold"]
    if level_db >= t:
        return level_db
    return max(t + (level_db - t) * e["ratio"], level_db - e["range"])


def expander_points(e: dict) -> str:
    """`expander_out` as compand's points (in/out dB, "|" between): -90, where the Range floor starts, the threshold,
    0."""
    t, r = e["threshold"], e["range"]
    knee = t - r / (e["ratio"] - 1)              # under this the drop is the whole Range
    pts = [(-90.0, -90.0 - r)]
    if knee > -90:
        pts.append((knee, knee - r))
    pts += [(t, t), (0.0, 0.0)]
    return "|".join(f"{a:g}/{b:g}" for a, b in pts)


SKY_LUMA = "(0.2126*r(X,Y)+0.7152*g(X,Y)+0.0722*b(X,Y))/255"     # Rec. 709 luma 0..1 in RGB mode


def _hex_rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")[:6]
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def sky_weight(e: dict, luma: float, y: float) -> float:
    """How much of a pixel is sky (0..1), the rule `sky_replace` writes as a geq: bright enough (Sky brightness, faded
    over Softness, both % of full scale) and above the horizon (Horizon % down the frame), faded over Softness % of the
    height just above it. y = the row as a share of the height (0 = top)."""
    soft = max(0.5, e["softness"]) / 100
    t = e["threshold"] / 100
    bright = min(1.0, max(0.0, (luma - (t - soft)) / soft))
    h = e["horizon"] / 100
    above = min(1.0, max(0.0, (h - y) / soft))
    return bright * above * e["mix"] / 100


def sky_colour(e: dict, y: float) -> tuple[float, float, float]:
    """The new sky's colour at the row y (share of the height): Sky top at the top to Sky horizon at the horizon."""
    k = min(1.0, max(0.0, y / max(0.05, e["horizon"] / 100)))
    a, b = _hex_rgb(e["top"]), _hex_rgb(e["bottom"])
    return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))


def sky_replace(e: dict) -> list:
    """Resolve FX Sky Replacement without a trained model: one geq in RGB mode; each pixel's weight from `sky_weight`
    (brightness and place, not what the thing is: a bright wall above the horizon is taken for sky too), mixed towards
    the gradient of `sky_colour`; alpha kept."""
    if e["mix"] <= 0:
        return []
    soft = max(0.5, e["softness"]) / 100
    t, h = e["threshold"] / 100, e["horizon"] / 100
    w = (f"clip(({SKY_LUMA}-{t - soft:.4f})/{soft:.4f},0,1)*clip(({h:.4f}-Y/H)/{soft:.4f},0,1)"
         f"*{e['mix'] / 100:.4f}")
    k = f"clip(Y/H/{max(0.05, h):.4f},0,1)"
    a, b = _hex_rgb(e["top"]), _hex_rgb(e["bottom"])

    def channel(c, i):
        sky = f"({a[i]}+({b[i] - a[i]})*{k})"
        return f"{c}(X,Y)+({sky}-{c}(X,Y))*{w}"
    return [("avfilter.geq", {"av.r": channel("r", 0), "av.g": channel("g", 1), "av.b": channel("b", 2),
                              "av.a": "alpha(X,Y)"})]


RELIGHT_STEP = 0.01      # the surface's slope is read this share of the frame height either side
RELIGHT_GAIN = 4.0       # how much a slope facing the light (per unit of full scale) adds at Surface 100
RELIGHT_LUMA = "(0.2126*r({x},{y})+0.7152*g({x},{y})+0.0722*b({x},{y}))"


def relight_light(e: dict, w: int, h: int) -> tuple[float, float]:
    """The light's place in pixels: Light X / Y are % of the width / height from the middle, Y up."""
    return w * (0.5 + e["x"] / 100), h * (0.5 - e["y"] / 100)


def relight_gain(e: dict, x: float, y: float, w: int, h: int, gx: float = 0.0, gy: float = 0.0) -> float:
    """How much brighter a pixel gets (0 = unchanged; the colour multiplies by 1 + gain x the light's colour / 255),
    the rule `relight` writes as a geq. Falls off as exp(-(d / Spread)^2) with d in frame heights; the surface term is
    the brightness slope (gx, gy: the luma to the right minus the left, below minus above, over 2 RELIGHT_STEP x h, in
    0..1 units) along the way to the light, x Surface."""
    lx, ly = relight_light(e, w, h)
    dx, dy = lx - x, ly - y
    dist = (dx * dx + dy * dy) ** 0.5
    fall = math.exp(-((dist / h) / (e["radius"] / 100)) ** 2)
    facing = (gx * dx + gy * dy) / (dist + 1.0)
    shade = min(2.0, max(0.0, 1.0 + e["surface"] / 100 * RELIGHT_GAIN * facing))
    return e["intensity"] / 100 * fall * shade


def relight(e: dict) -> list:
    """Resolve 19's Relight without its depth / normal model: a coloured light that multiplies the picture by
    1 + `relight_gain` x colour (blacks stay black, as surfaces do), one geq in RGB mode; alpha kept. [] at Intensity 0."""
    if e["intensity"] <= 0:
        return []
    lx = f"(W*{0.5 + e['x'] / 100:.5f})"
    ly = f"(H*{0.5 - e['y'] / 100:.5f})"
    k = f"(H*{RELIGHT_STEP})"
    lum = RELIGHT_LUMA.format
    gx = f"(({lum(x=f'X+{k}', y='Y')}-{lum(x=f'X-{k}', y='Y')})/255)"
    gy = f"(({lum(x='X', y=f'Y+{k}')}-{lum(x='X', y=f'Y-{k}')})/255)"
    dx, dy = f"({lx}-X)", f"({ly}-Y)"
    dist = f"hypot({dx},{dy})"
    fall = f"exp(-pow({dist}/H/{e['radius'] / 100:.5f},2))"
    shade = f"clip(1+{e['surface'] / 100 * RELIGHT_GAIN:.5f}*({gx}*{dx}+{gy}*{dy})/({dist}+1),0,2)"
    gain = f"({e['intensity'] / 100:.5f}*{fall}*{shade})"
    col = _hex_rgb(e["color"])

    def channel(c, i):
        return f"{c}(X,Y)*(1+{gain}*{col[i] / 255:.5f})"
    return [("avfilter.geq", {"av.r": channel("r", 0), "av.g": channel("g", 1), "av.b": channel("b", 2),
                              "av.a": "alpha(X,Y)"})]


LOFI_RATE = 48000         # the sound's own rate (mlt.Producer.sound / render)


def lofi_hold(e) -> int:
    """Lo-Fi's sample rate as a hold: each sample is repeated this many times (1 = untouched)."""
    return max(1, int(round(LOFI_RATE / max(1.0, float(e["rate"])))))


def lofi_filters(e) -> list:
    """Fairlight's Lo-Fi (0.321.0): FFmpeg's acrusher holds every n-th sample (bits 64 and no anti-aliasing, so only
    the hold acts; its own bit crushing did nothing through MLT 7.22), then aeval rounds each sample to 2^(bits - 1)
    steps either side of silence. Each is left out at its neutral value (16 bits, 48 kHz)."""
    out = []
    n = lofi_hold(e)
    if n > 1:
        out.append(("avfilter.acrusher", None, {"av.bits": "64", "av.samples": str(n), "av.mix": "1", "av.aa": "0"}))
    bits = int(round(float(e["bits"])))
    if bits < 16:
        q = 2 ** (bits - 1)
        out.append(("avfilter.aeval", None, {"av.exprs": f"round(val(ch)*{q})/{q}", "av.channel_layout": "same"}))
    return out


STYLE_LINE = 0.35         # Stylize: a Sobel step of this share of full scale (on 0..1 luma) draws a full line
STYLE_SOFT = 0.08         # edges weaker than this share draw nothing (texture and noise stay clean)


def stylize_band(v: float, levels: int) -> float:
    """Stylize's colour bands on one channel (0..255): the band's middle, the end bands pinned to 0 and 255."""
    n = max(2, int(levels))
    return min(255.0, max(0.0, round(min(n - 1, int(v / 256 * n)) * 255 / (n - 1))))


def stylize_line(sobel: float, outline: float) -> float:
    """How much of a pixel goes black, from the luma's Sobel size (3 x 3 / 4, 0..1 per full step) and Outlines %."""
    k = outline / 100
    return max(0.0, min(1.0, (sobel - STYLE_SOFT) / (STYLE_LINE - STYLE_SOFT))) * k


def stylize(e: dict, scale: float) -> list:
    """Resolve FX Stylize: median smoothing (shapes keep their edges while the detail inside them goes), then one geq
    in RGB mode: each channel cut into Colour bands (`stylize_band`) and darkened along edges by `stylize_line` on the
    smoothed picture's Rec. 709 luma (3 x 3 Sobel). Alpha kept."""
    out = []
    radius = int(round(e["smooth"] * scale))
    if radius >= 1:
        out.append(("avfilter.median", {"av.radius": min(radius, MEDIAN_MAX)}))
    n = max(2, int(round(e["levels"])))
    def lum(x, y):
        return f"(0.2126*r(X+{x},Y+{y})+0.7152*g(X+{x},Y+{y})+0.0722*b(X+{x},Y+{y}))"
    gx = f"({lum(1, -1)}+2*{lum(1, 0)}+{lum(1, 1)}-{lum(-1, -1)}-2*{lum(-1, 0)}-{lum(-1, 1)})"
    gy = f"({lum(-1, 1)}+2*{lum(0, 1)}+{lum(1, 1)}-{lum(-1, -1)}-2*{lum(0, -1)}-{lum(1, -1)})"
    k = e["outline"] / 100
    keep = "1" if k <= 0 else (f"(1-{k:.4f}*clip((hypot({gx},{gy})/1020-{STYLE_SOFT})/{STYLE_LINE - STYLE_SOFT:.4f}"
                               f",0,1))")
    def channel(c):
        band = f"round(min({n - 1},floor({c}(X,Y)*{n}/256))*{255 / (n - 1):.6f})"
        return f"clip({band}*{keep},0,255)"
    out.append(("avfilter.geq", {"av.r": channel("r"), "av.g": channel("g"), "av.b": channel("b"),
                                 "av.a": "alpha(X,Y)"}))
    return out


def autopan_position(e: dict, t: float) -> float:
    """Auto Pan's place at t seconds: -1 left .. 1 right (a sine at Rate, Depth of the way out)."""
    return e["depth"] / 100 * math.sin(2 * math.pi * e["rate"] * t)


def autopan_exprs(e: dict) -> str:
    """aeval's "left|right": the stereo sum (mono) panned with equal power to `autopan_position` (0 = both at
    cos(pi / 4), so the middle keeps the level)."""
    p = f"({e['depth'] / 100:.4f}*sin(2*PI*{e['rate']:g}*t))"
    a = f"(PI/4*(1+{p}))"
    return f"(val(0)+val(1))/2*sqrt(2)*cos{a}|(val(0)+val(1))/2*sqrt(2)*sin{a}"
