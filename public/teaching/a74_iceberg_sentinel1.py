"""Iceberg A-74 passing the Brunt Ice Shelf, Antarctica, in Sentinel-1 radar images (2021).

Iceberg A-74 (about 1,270 square kilometers) broke off the Brunt Ice Shelf in February 2021.
In August 2021 it swung around the western tip of the ice shelf and drifted away along the coast.
Radar sees through cloud and the polar night, so Sentinel-1 recorded the whole sequence.

The script asks Google Earth Engine for every Sentinel-1 pass that covers the scene, downloads
one picture per pass, writes the date on each, and saves an animated GIF.

Requirements: an Earth Engine account and Cloud project, and
    pip install earthengine-api pillow requests

Usage:
    earthengine authenticate
    python3 a74_iceberg_sentinel1.py --project YOUR_CLOUD_PROJECT

Data: Copernicus Sentinel-1 GRD (European Space Agency), accessed through Google Earth Engine.
"""
import argparse
import datetime
import io
import os

import ee
import requests
from PIL import Image, ImageDraw, ImageFont

# The scene, in Antarctic Polar Stereographic coordinates (EPSG:3031, kilometers).
# A polar projection keeps shapes and distances true near the pole, where longitude and
# latitude would stretch the picture.
CRS = "EPSG:3031"
XMIN, XMAX = -860.0, -650.0
YMIN, YMAX = 1300.0, 1510.0

START, END = "2021-07-12", "2021-09-15"
BACKSCATTER_DB = {"min": -25, "max": 0}   # HH backscatter range shown from black to white
MIN_COVERAGE = 0.99                        # keep only the passes that cover the whole scene
SIZE = 540                                 # GIF width and height in pixels
FRAME_MS, FIRST_MS, LAST_MS = 550, 2600, 1800

# Labels drawn on the first frame only (text position, optional arrow tip), in kilometers.
LABELS = [
    ("Iceberg A-74", (-808, 1463), (-737, 1440)),
    ("Brunt Ice Shelf", (-712, 1392), None),
    ("Sea ice", (-822, 1352), None),
]


def font(size, bold=False):
    """Arial where it is installed, otherwise the font that ships with Pillow."""
    names = ["Arial Bold.ttf", "arialbd.ttf"] if bold else ["Arial.ttf", "arial.ttf"]
    folders = ["/System/Library/Fonts/Supplemental", "/Library/Fonts", "C:/Windows/Fonts",
               "/usr/share/fonts/truetype/msttcorefonts"]
    for folder in folders:
        for name in names:
            path = os.path.join(folder, name)
            if os.path.exists(path):
                return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def to_pixel(x_km, y_km):
    """Map coordinates (km) to a pixel position in the picture."""
    col = (x_km - XMIN) / (XMAX - XMIN) * SIZE
    row = (YMAX - y_km) / (YMAX - YMIN) * SIZE
    return col, row


def find_passes(region):
    """Sentinel-1 wide-swath HH images that cover the whole scene, oldest first."""
    images = (ee.ImageCollection("COPERNICUS/S1_GRD")
              .filterBounds(region)
              .filterDate(START, END)
              .filter(ee.Filter.eq("instrumentMode", "EW"))
              .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "HH"))
              .select("HH"))

    def add_coverage(image):
        covered = image.mask().reduceRegion(ee.Reducer.mean(), region, 2000, CRS).get("HH")
        return image.set("coverage", covered)

    images = (images.map(add_coverage)
              .filter(ee.Filter.gte("coverage", MIN_COVERAGE))
              .sort("system:time_start"))
    ids = images.aggregate_array("system:id").getInfo()
    times = images.aggregate_array("system:time_start").getInfo()
    return list(zip(ids, times))


def download_frame(image_id, region):
    """One radar image of the scene as a grayscale picture."""
    url = ee.Image(image_id).select("HH").visualize(**BACKSCATTER_DB).getThumbURL(
        {"region": region, "dimensions": f"{SIZE}x{SIZE}", "crs": CRS, "format": "png"})
    reply = requests.get(url, timeout=300)
    reply.raise_for_status()
    return Image.open(io.BytesIO(reply.content)).convert("L")


def outlined(draw, position, text, text_font, anchor="la"):
    draw.text(position, text, font=text_font, fill=255, anchor=anchor,
              stroke_width=2, stroke_fill=0)


def annotate(frame, when, first):
    """Write the date, a scale bar and the data credit on a frame."""
    draw = ImageDraw.Draw(frame)
    outlined(draw, (14, 10), f"{when.day} {when:%b %Y}", font(26, bold=True))
    outlined(draw, (15, 42), "Sentinel-1 radar", font(14))

    bar_km = 50
    bar_px = bar_km / (XMAX - XMIN) * SIZE
    left, base = 16, SIZE - 20
    draw.rectangle([left - 1, base - 3, left + bar_px + 1, base + 3], fill=0)
    draw.rectangle([left, base - 2, left + bar_px, base + 2], fill=255)
    outlined(draw, (left + bar_px / 2, base - 8), f"{bar_km} km", font(14, bold=True), anchor="ms")

    outlined(draw, (SIZE - 8, SIZE - 8), "Contains modified Copernicus Sentinel data (2021)",
             font(11), anchor="rs")

    if first:
        label_font = font(17, bold=True)
        for text, at_km, arrow_km in LABELS:
            position = to_pixel(*at_km)
            if arrow_km:
                tip = to_pixel(*arrow_km)
                start = (position[0] + draw.textlength(text, font=label_font) + 5, position[1] + 11)
                draw.line([start, tip], fill=0, width=5)
                draw.line([start, tip], fill=255, width=2)
            outlined(draw, position, text, label_font)
    return frame


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", default=os.environ.get("EE_PROJECT"),
                        help="Google Cloud project registered for Earth Engine")
    parser.add_argument("--out", default="a74_iceberg_sentinel1.gif")
    args = parser.parse_args()
    ee.Initialize(project=args.project)

    region = ee.Geometry.Rectangle(
        [XMIN * 1000, YMIN * 1000, XMAX * 1000, YMAX * 1000], CRS, False)
    passes = find_passes(region)
    print(f"{len(passes)} passes cover the scene between {START} and {END}")

    frames = []
    for number, (image_id, millis) in enumerate(passes):
        when = datetime.datetime.fromtimestamp(millis / 1000, datetime.timezone.utc)
        print(f"  {when:%Y-%m-%d %H:%M} UTC  {image_id.split('/')[-1]}")
        frames.append(annotate(download_frame(image_id, region), when, first=number == 0))

    # 32 gray levels keep the file small without a visible change in the radar picture.
    frames = [frame.quantize(32, dither=Image.Dither.NONE) for frame in frames]
    durations = [FIRST_MS] + [FRAME_MS] * (len(frames) - 2) + [LAST_MS]
    frames[0].save(args.out, save_all=True, append_images=frames[1:], duration=durations,
                   loop=0, optimize=False, disposal=1)
    print(f"saved {args.out} ({os.path.getsize(args.out) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
