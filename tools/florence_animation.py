"""Make the Hurricane Florence flood animation shown on the Research page.

The flood maps are published results: Wang et al. (2022), Water Resources Research,
https://doi.org/10.1029/2021WR030606. The maps are at https://doi.org/10.6084/m9.figshare.16910878
under CC BY 4.0. Download InundationExtent_Hurricane_Florence_UAVSAR_V2.0.zip from there and unzip it.

Each frame is one UAVSAR flight over the Northeast Cape Fear River (flight line 35303, September 18
to 23, 2018). Dark blue is water and flooded land on that flight. Light blue was flooded on an earlier
flight and is no longer. The background is a Sentinel-2 picture from before the storm, drawn by
Google Earth Engine.

Requirements: an Earth Engine account and Cloud project, and
    pip install earthengine-api pillow requests numpy rasterio

Usage:
    earthengine authenticate
    python3 tools/florence_animation.py --project YOUR_CLOUD_PROJECT --data PATH_TO_UNZIPPED_MAPS

Writes public/research/florence-flood-mapping.webp (the animation) and
public/research/florence-flood-mapping_still.webp (the last frame, shown to visitors who ask for
reduced motion).
"""
import argparse
import glob
import io
import math
import os

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import from_bounds
from rasterio.warp import reproject
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1200, 750
EARTH_RADIUS = 6378137.0

LINE = "35303"                      # UAVSAR flight line along the Northeast Cape Fear River
CENTER = (-77.855, 34.752)          # longitude, latitude of the middle of the picture
WIDTH_KM = 26
FLIGHT_DAYS = {"18065": 18, "18066": 19, "18067": 20, "18068": 22, "18069": 23}  # September 2018

FLOODED = np.array([16, 76, 196]) / 255        # dark blue: flooded on this flight
EARLIER = np.array([168, 214, 255]) / 255      # light blue: flooded on an earlier flight
FRAME_MS, LAST_FRAME_MS = 1300, 2800

FONTS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]


def mercator(lon, lat):
    return (EARTH_RADIUS * math.radians(lon),
            EARTH_RADIUS * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def frame_bounds():
    """A 16:10 rectangle in Web Mercator, WIDTH_KM wide on the ground: west, south, east, north."""
    x, y = mercator(*CENTER)
    half_w = WIDTH_KM * 1000 / 2 / math.cos(math.radians(CENTER[1]))
    half_h = half_w * HEIGHT / WIDTH
    return x - half_w, y - half_h, x + half_w, y + half_h


def fetch_background(project, bounds):
    """Sentinel-2 natural color from the months before the storm."""
    import ee
    import requests

    ee.Initialize(project=project)
    region = ee.Geometry.Rectangle(list(bounds), "EPSG:3857", False)
    picture = (ee.ImageCollection("COPERNICUS/S2_HARMONIZED")
               .filterBounds(region).filterDate("2018-03-01", "2018-09-01")
               .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 10))
               .median().select(["B4", "B3", "B2"]).visualize(min=350, max=2300, gamma=1.35))
    url = picture.getThumbURL({"region": region, "dimensions": f"{WIDTH}x{HEIGHT}",
                               "crs": "EPSG:3857", "format": "png"})
    reply = requests.get(url, timeout=600)
    reply.raise_for_status()
    return Image.open(io.BytesIO(reply.content)).convert("RGB")


def mute(picture):
    """Fade the background toward light gray so the flood colors stand out."""
    color = np.asarray(picture, "float32") / 255
    gray = color.mean(axis=2, keepdims=True)
    return 0.42 + 0.58 * (0.55 * gray + 0.45 * color)


def convex_hull(points):
    """Andrew's monotone chain."""
    points = sorted(set(points))

    def half(sequence):
        chain = []
        for p in sequence:
            while len(chain) >= 2 and ((chain[-1][0] - chain[-2][0]) * (p[1] - chain[-2][1])
                                       - (chain[-1][1] - chain[-2][1]) * (p[0] - chain[-2][0])) <= 0:
                chain.pop()
            chain.append(p)
        return chain

    return half(points)[:-1] + half(reversed(points))[:-1]


def imaged_area(src, transform):
    """Where this flight has data. The files mark land outside the radar swath as 0, like dry land, so
    the swath is taken as the convex hull of the cells mapped as flooded."""
    step = 16
    shape = (src.height // step, src.width // step)
    coarse = src.read(1, out_shape=shape, resampling=Resampling.average, out_dtype="float32") > 0
    coarse_transform = src.transform * src.transform.scale(src.width / shape[1], src.height / shape[0])
    corners = []
    for row in np.flatnonzero(coarse.any(axis=1)):
        columns = np.flatnonzero(coarse[row])
        for column in (columns[0], columns[-1] + 1):
            lon, lat = coarse_transform * (float(column), row + 0.5)
            corners.append(mercator(lon, lat))
    hull = convex_hull(corners)
    polygon = {"type": "Polygon", "coordinates": [hull + hull[:1]]}
    return rasterize([(polygon, 1)], out_shape=(HEIGHT, WIDTH), transform=transform, fill=0, dtype="uint8")


def read_flights(folder, bounds):
    """The flooded fraction of every picture cell on each flight, and the area imaged on all of them."""
    transform = from_bounds(*bounds, WIDTH, HEIGHT)
    paths = sorted(glob.glob(os.path.join(folder, "**", f"UA_*_{LINE}_*_OW_FV.tif"), recursive=True))
    if not paths:
        raise SystemExit(f"No flood maps for flight line {LINE} under {folder}")
    days, fractions, imaged = [], [], np.ones((HEIGHT, WIDTH), bool)
    for path in paths:
        days.append(FLIGHT_DAYS[os.path.basename(path).split("_")[3]])
        with rasterio.open(path) as src:
            fraction = np.zeros((HEIGHT, WIDTH), "float32")
            reproject(rasterio.band(src, 1), fraction, dst_transform=transform, dst_crs="EPSG:3857",
                      resampling=Resampling.average)
            fractions.append(np.clip(fraction, 0, 1))
            imaged &= imaged_area(src, transform).astype(bool)
    return days, fractions, imaged


def font(size):
    for path in FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def draw_labels(picture, day, number, count):
    """The date at top left and a scale bar at bottom left."""
    overlay = Image.new("RGBA", picture.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    date, flight = f"Sep {day}, 2018", f"UAVSAR flight {number} of {count}"
    big, small = font(58), font(30)
    plate_width = max(draw.textlength(date, font=big), draw.textlength(flight, font=small)) + 52
    draw.rounded_rectangle((28, 28, 28 + plate_width, 164), radius=14, fill=(15, 23, 42, 215))
    draw.text((54, 40), date, font=big, fill=(255, 255, 255, 255))
    draw.text((54, 112), flight, font=small, fill=(203, 213, 225, 255))

    bar_km = 5
    bar = bar_km / WIDTH_KM * WIDTH
    label = f"{bar_km} km"
    left, base = 40, HEIGHT - 44
    draw.rounded_rectangle((left - 14, base - 50, left + bar + 14, base + 20), radius=10, fill=(15, 23, 42, 200))
    draw.text((left + (bar - draw.textlength(label, font=small)) / 2, base - 46), label, font=small,
              fill=(255, 255, 255, 255))
    draw.rectangle((left, base - 4, left + bar, base + 6), fill=(255, 255, 255, 255))
    return Image.alpha_composite(picture.convert("RGBA"), overlay).convert("RGB")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", required=True, help="folder with the unzipped flood maps (GeoTIFF)")
    parser.add_argument("--project", default=os.environ.get("EE_PROJECT"),
                        help="Google Cloud project registered for Earth Engine")
    parser.add_argument("--background", help="a 1200 x 750 picture of the same frame to use as the "
                        "background. If the file does not exist, it is fetched from Earth Engine and saved there.")
    parser.add_argument("--out", default=os.path.join(here, "..", "public", "research"))
    args = parser.parse_args()

    bounds = frame_bounds()
    if args.background and os.path.exists(args.background):
        background = Image.open(args.background).convert("RGB").resize((WIDTH, HEIGHT))
    else:
        background = fetch_background(args.project, bounds)
        if args.background:
            background.save(args.background)
    base = mute(background)

    days, fractions, imaged = read_flights(args.data, bounds)
    base = np.where(imaged[..., None], base, base * 0.5)   # land outside the radar swath is darker
    frames, high_water = [], np.zeros((HEIGHT, WIDTH), "float32")
    for number, (day, now) in enumerate(zip(days, fractions), start=1):
        now = now * imaged
        earlier = np.clip(high_water - now, 0, 1)[..., None] * 0.72
        picture = base * (1 - earlier) + EARLIER * earlier
        current = now[..., None] * 0.93
        picture = picture * (1 - current) + FLOODED * current
        high_water = np.maximum(high_water, now)
        image = Image.fromarray((np.clip(picture, 0, 1) * 255).astype("uint8"))
        frames.append(draw_labels(image, day, number, len(days)))
        print(f"Sep {day}: {100 * now[imaged].mean():.1f}% of the imaged area mapped as water or flooded")

    os.makedirs(args.out, exist_ok=True)
    animation = os.path.join(args.out, "florence-flood-mapping.webp")
    still = os.path.join(args.out, "florence-flood-mapping_still.webp")
    durations = [FRAME_MS] * (len(frames) - 1) + [LAST_FRAME_MS]
    frames[0].save(animation, save_all=True, append_images=frames[1:], duration=durations, loop=0,
                   quality=80, method=6)
    frames[-1].save(still, quality=82, method=6)
    print(f"imaged on every flight: {100 * imaged.mean():.1f}% of the picture")
    for path in (animation, still):
        print(f"{os.path.basename(path)}: {os.path.getsize(path) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
