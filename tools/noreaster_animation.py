"""Make the nor'easter animation shown on the Research page: storm surge and wind over Pamlico Sound.

Each frame is two hours apart, from September 22 to 27, 2026, and shows two public products:
- the storm surge (water level minus the astronomical tide) from NOAA's operational model
  STOFS-2D-Global, on its 2.5 km grid for the U.S. East Coast. The files are downloaded from
  https://noaa-gestofs-pds.s3.amazonaws.com into the folder given with --stofs;
- the wind 10 m above the surface from the ERA5 reanalysis (Copernicus Climate Change Service).
  Download hourly u10 and v10 for the same days from the Climate Data Store
  (reanalysis-era5-single-levels, NetCDF) and pass the file with --wind.
The land is a Sentinel-2 picture drawn by Google Earth Engine.

Requirements: an Earth Engine account and Cloud project, and
    pip install earthengine-api pillow requests numpy xarray netcdf4 cfgrib eccodes

Usage:
    earthengine authenticate
    python3 tools/noreaster_animation.py --project YOUR_CLOUD_PROJECT --stofs FOLDER --wind ERA5.nc

Writes public/research/pamlico-sound-water-levels.webp (the animation) and
public/research/pamlico-sound-water-levels_still.webp (the frame with the strongest wind, shown to
visitors who ask for reduced motion).
"""
import argparse
import datetime as dt
import io
import math
import os

import numpy as np
import xarray as xr
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1200, 750
EARTH_RADIUS = 6378137.0            # Web Mercator
GRIB_RADIUS = 6371229.0             # the sphere of the STOFS grid

CENTER = (-76.15, 35.45)            # longitude, latitude of the middle of the picture
WIDTH_KM = 260
START, END, STEP_HOURS = dt.datetime(2026, 9, 22), dt.datetime(2026, 9, 27), 2      # UTC
LIMIT = 0.8                         # the color scale runs from -LIMIT to +LIMIT meters
BUCKET = "https://noaa-gestofs-pds.s3.amazonaws.com"

# Blue to white to red (ColorBrewer RdBu, reversed)
PALETTE = np.array([[33, 102, 172], [67, 147, 195], [146, 197, 222], [209, 229, 240], [247, 247, 247],
                    [253, 219, 199], [244, 165, 130], [214, 96, 77], [178, 24, 43]]) / 255
ARROW_SPACING = 100                 # pixels between wind arrows
PIXELS_PER_MS = 4.5                 # arrow length for 1 m/s
KEY_SPEED = 10                      # m/s, the arrow in the key
FRAME_MS, LAST_FRAME_MS = 130, 1800
SCALE = 2                           # labels and arrows are drawn at twice the size and reduced

DARK, PLATE = (15, 23, 42, 255), (15, 23, 42, 215)
FONTS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]


def frame_bounds():
    """A 16:10 rectangle in Web Mercator, WIDTH_KM wide on the ground: west, south, east, north."""
    x = EARTH_RADIUS * math.radians(CENTER[0])
    y = EARTH_RADIUS * math.log(math.tan(math.pi / 4 + math.radians(CENTER[1]) / 2))
    half_w = WIDTH_KM * 1000 / 2 / math.cos(math.radians(CENTER[1]))
    half_h = half_w * HEIGHT / WIDTH
    return x - half_w, y - half_h, x + half_w, y + half_h


def lon_lat(bounds, columns, rows):
    """Longitude and latitude of picture positions given in pixels."""
    west, south, east, north = bounds
    x = west + np.asarray(columns) * (east - west) / WIDTH
    y = north - np.asarray(rows) * (north - south) / HEIGHT
    return np.degrees(x / EARTH_RADIUS), np.degrees(2 * np.arctan(np.exp(y / EARTH_RADIUS)) - np.pi / 2)


def bilinear(grid, row, col):
    """Values of a regular grid at fractional rows and columns."""
    r0 = np.clip(np.floor(row).astype(int), 0, grid.shape[0] - 2)
    c0 = np.clip(np.floor(col).astype(int), 0, grid.shape[1] - 2)
    fr, fc = np.clip(row - r0, 0, 1), np.clip(col - c0, 0, 1)
    top = grid[r0, c0] * (1 - fc) + grid[r0, c0 + 1] * fc
    bottom = grid[r0 + 1, c0] * (1 - fc) + grid[r0 + 1, c0 + 1] * fc
    return top * (1 - fr) + bottom * fr


def earth_engine_pictures(project, bounds):
    """Sentinel-2 natural color for the land, and where that picture shows water."""
    import ee
    import requests

    ee.Initialize(project=project)
    region = ee.Geometry.Rectangle(list(bounds), "EPSG:3857", False)
    median = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
              .filterBounds(region).filterDate("2023-10-01", "2024-04-01")
              .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 5)).median())
    pictures = [median.select(["B4", "B3", "B2"]).visualize(min=150, max=1700, gamma=1.2),
                median.normalizedDifference(["B3", "B8"]).gt(0).visualize(min=0, max=1)]
    out = []
    for picture in pictures:
        url = picture.getThumbURL({"region": region, "dimensions": f"{WIDTH}x{HEIGHT}",
                                   "crs": "EPSG:3857", "format": "png"})
        reply = requests.get(url, timeout=600)
        reply.raise_for_status()
        out.append(Image.open(io.BytesIO(reply.content)).convert("RGB"))
    return out


def mute(picture):
    """Fade the land toward light gray so the colors over the water stand out."""
    color = np.asarray(picture, "float32") / 255
    gray = color.mean(axis=2, keepdims=True)
    return 0.42 + 0.58 * (0.55 * gray + 0.45 * color)


def stofs_file(folder, when):
    """The STOFS grid valid at this hour, from the latest forecast cycle. Downloaded if missing."""
    cycle = when.replace(hour=when.hour // 6 * 6)
    lead = when.hour - cycle.hour
    remote = f"stofs_2d_glo.{cycle:%Y%m%d}/stofs_2d_glo.t{cycle:%H}z.conus.east.f{lead:03d}.grib2"
    path = os.path.join(folder, f"stofs_2d_glo.{cycle:%Y%m%d}.t{cycle:%H}z.conus.east.f{lead:03d}.grib2")
    if not os.path.exists(path):
        import requests

        reply = requests.get(f"{BUCKET}/{remote}", timeout=600)
        reply.raise_for_status()
        os.makedirs(folder, exist_ok=True)
        with open(path, "wb") as f:
            f.write(reply.content)
    return path


def read_surge(path, when):
    data = xr.open_dataset(path, engine="cfgrib",
                           backend_kwargs={"indexpath": "", "filter_by_keys": {"shortName": "etsrg"}})
    if np.datetime64(when) != data.valid_time.values:
        raise SystemExit(f"{path} is valid at {data.valid_time.values}, expected {when}")
    return data["etsrg"]


class StofsGrid:
    """Where a longitude and latitude fall on the STOFS grid (Lambert conformal, one standard parallel)."""

    def __init__(self, field):
        a = field.attrs
        if a["GRIB_gridType"] != "lambert" or a["GRIB_Latin1InDegrees"] != a["GRIB_Latin2InDegrees"]:
            raise SystemExit("The STOFS grid is not the Lambert grid this script expects.")
        self.parallel, self.meridian = a["GRIB_Latin1InDegrees"], a["GRIB_LoVInDegrees"]
        self.dx, self.dy = a["GRIB_DxInMetres"], a["GRIB_DyInMetres"]
        self.n = math.sin(math.radians(self.parallel))
        self.f = (math.cos(math.radians(self.parallel))
                  * math.tan(math.pi / 4 + math.radians(self.parallel) / 2) ** self.n / self.n)
        lat, lon = field.latitude.values, field.longitude.values
        self.x0, self.y0 = self.project(lon[0, 0], lat[0, 0])
        # Check the formula against the coordinates stored in the file.
        rows, cols = self.index(lon[::40, ::40], lat[::40, ::40])
        want_rows, want_cols = np.meshgrid(np.arange(lat.shape[0])[::40], np.arange(lat.shape[1])[::40], indexing="ij")
        error = max(np.abs(rows - want_rows).max(), np.abs(cols - want_cols).max())
        if error > 0.02:
            raise SystemExit(f"Grid positions are off by {error:.3f} cells.")

    def project(self, lon, lat):
        rho = GRIB_RADIUS * self.f / np.tan(np.pi / 4 + np.radians(lat) / 2) ** self.n
        theta = self.n * np.radians((np.asarray(lon) - self.meridian + 180) % 360 - 180)
        return rho * np.sin(theta), -rho * np.cos(theta)

    def index(self, lon, lat):
        x, y = self.project(lon, lat)
        return (y - self.y0) / self.dy, (x - self.x0) / self.dx


def fill_gaps(values, known, rounds=3):
    """Spread values into neighboring empty cells, so that water next to the coast gets a value."""
    values, known = np.where(known, values, 0).astype("float32"), known.astype("float32")
    shape = values.shape
    for _ in range(rounds):
        padded_values, padded_known = np.pad(values * known, 1), np.pad(known, 1)
        total, count = np.zeros(shape, "float32"), np.zeros(shape, "float32")
        for dr in (0, 1, 2):
            for dc in (0, 1, 2):
                total += padded_values[dr:dr + shape[0], dc:dc + shape[1]]
                count += padded_known[dr:dr + shape[0], dc:dc + shape[1]]
        new = (known == 0) & (count > 0)
        values = np.where(new, total / np.maximum(count, 1), values)
        known = np.where(new, 1, known)
    return values


def colors(values):
    position = np.clip((np.asarray(values) + LIMIT) / (2 * LIMIT), 0, 1) * (len(PALETTE) - 1)
    return np.stack([np.interp(position, np.arange(len(PALETTE)), PALETTE[:, k]) for k in range(3)], axis=-1)


class Wind:
    """ERA5 wind at 10 m, interpolated to picture positions."""

    def __init__(self, path):
        data = xr.open_dataset(path)
        self.time = "valid_time" if "valid_time" in data.coords else "time"
        self.data = data.sortby("latitude").sortby("longitude")
        self.lats, self.lons = self.data.latitude.values, self.data.longitude.values

    def at(self, when, lon, lat):
        try:
            hour = self.data.sel({self.time: np.datetime64(when)})
        except KeyError:
            raise SystemExit(f"The wind file has no data for {when}.")
        lon = np.asarray(lon) % 360 if self.lons.max() > 180 else np.asarray(lon)
        row = (np.asarray(lat) - self.lats[0]) / (self.lats[1] - self.lats[0])
        col = (lon - self.lons[0]) / (self.lons[1] - self.lons[0])
        return bilinear(hour.u10.values, row, col), bilinear(hour.v10.values, row, col)


def font(size):
    for path in FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size * SCALE)
    return ImageFont.load_default(size * SCALE)


def arrow(draw, x, y, dx, dy, fill, extra=0):
    """An arrow centered on (x, y), in overlay pixels. `extra` widens it, for the light outline."""
    length = math.hypot(dx, dy)
    width = (5 + extra) * SCALE
    if length < 6 * SCALE:
        radius = (4 + extra / 2) * SCALE
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
        return
    ux, uy = dx / length, dy / length
    head = min(17 * SCALE, 0.5 * length) + extra * SCALE
    tail = (x - dx / 2 - ux * extra * SCALE / 2, y - dy / 2 - uy * extra * SCALE / 2)
    tip = (x + dx / 2 + ux * extra * SCALE, y + dy / 2 + uy * extra * SCALE)
    neck = (tip[0] - ux * head, tip[1] - uy * head)
    half = 0.5 * head
    draw.line([tail, neck], fill=fill, width=int(width))
    draw.polygon([tip, (neck[0] - uy * half, neck[1] + ux * half), (neck[0] + uy * half, neck[1] - ux * half)], fill=fill)


def draw_overlay(when, arrows):
    """Wind arrows, the date, the color scale, the wind key and a scale bar, at SCALE times the size."""
    s = SCALE
    overlay = Image.new("RGBA", (WIDTH * s, HEIGHT * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for fill, extra in (((255, 255, 255, 235), 4), (DARK, 0)):
        for x, y, u, v in arrows:
            arrow(draw, x * s, y * s, u * PIXELS_PER_MS * s, -v * PIXELS_PER_MS * s, fill, extra)

    big, small = font(58), font(30)
    date, hour = f"{when:%b} {when.day}, {when.year}", f"{when:%H:%M} UTC"
    plate_width = max(draw.textlength(date, font=big), draw.textlength(hour, font=small)) + 52 * s
    draw.rounded_rectangle((28 * s, 28 * s, 28 * s + plate_width, 164 * s), radius=14 * s, fill=PLATE)
    draw.text((54 * s, 40 * s), date, font=big, fill=(255, 255, 255, 255))
    draw.text((54 * s, 112 * s), hour, font=small, fill=(203, 213, 225, 255))

    # Wind key, top right
    label, text = f"{KEY_SPEED} m/s wind", font(28)
    key_length = KEY_SPEED * PIXELS_PER_MS
    plate_w = 30 + key_length + 16 + draw.textlength(label, font=text) / s + 26
    left = WIDTH - 28 - plate_w
    draw.rounded_rectangle((left * s, 28 * s, (WIDTH - 28) * s, 88 * s), radius=12 * s, fill=(255, 255, 255, 225))
    arrow(draw, (left + 26 + key_length / 2) * s, 58 * s, key_length * s, 0, DARK)
    draw.text(((left + 26 + key_length + 16) * s, 41 * s), label, font=text, fill=DARK)

    # Color scale, bottom right
    bar_w, bar_h = 330, 22
    plate = (WIDTH - 28 - bar_w - 56, HEIGHT - 28 - 128, WIDTH - 28, HEIGHT - 28)
    draw.rounded_rectangle(tuple(v * s for v in plate), radius=12 * s, fill=(255, 255, 255, 225))
    bar_left, bar_top = plate[0] + 28, plate[1] + 52
    draw.text((bar_left * s, (plate[1] + 12) * s), "Storm surge (m)", font=text, fill=DARK)
    ramp = colors(np.linspace(-LIMIT, LIMIT, bar_w * s))[None, :, :].repeat(bar_h * s, axis=0)
    overlay.paste(Image.fromarray((ramp * 255).astype("uint8")), (bar_left * s, bar_top * s))
    draw.rectangle((bar_left * s, bar_top * s, (bar_left + bar_w) * s, (bar_top + bar_h) * s), outline=DARK, width=s)
    for value, name in ((-LIMIT, f"\u2212{LIMIT:g}"), (0, "0"), (LIMIT, f"+{LIMIT:g}")):
        x = bar_left + (value + LIMIT) / (2 * LIMIT) * bar_w
        draw.text((x * s - draw.textlength(name, font=text) / 2, (bar_top + bar_h + 6) * s), name, font=text, fill=DARK)

    # Scale bar, bottom left
    bar_km = 50
    bar = bar_km / WIDTH_KM * WIDTH
    name = f"{bar_km} km"
    left, base = 40, HEIGHT - 44
    draw.rounded_rectangle(((left - 14) * s, (base - 50) * s, (left + bar + 14) * s, (base + 20) * s), radius=10 * s, fill=PLATE)
    draw.text(((left + bar / 2) * s - draw.textlength(name, font=small) / 2, (base - 46) * s), name, font=small,
              fill=(255, 255, 255, 255))
    draw.rectangle((left * s, (base - 4) * s, (left + bar) * s, (base + 6) * s), fill=(255, 255, 255, 255))
    return overlay.resize((WIDTH, HEIGHT), Image.LANCZOS)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stofs", required=True, help="folder for the STOFS files (downloaded when missing)")
    parser.add_argument("--wind", required=True, help="ERA5 NetCDF file with hourly u10 and v10")
    parser.add_argument("--project", default=os.environ.get("EE_PROJECT"),
                        help="Google Cloud project registered for Earth Engine")
    parser.add_argument("--pictures", help="folder to keep the two Earth Engine pictures in, so that a later "
                        "run does not fetch them again")
    parser.add_argument("--out", default=os.path.join(here, "..", "public", "research"))
    args = parser.parse_args()

    bounds = frame_bounds()
    saved = [os.path.join(args.pictures, name) for name in ("land.png", "water.png")] if args.pictures else []
    if saved and all(os.path.exists(path) for path in saved):
        land, water = (Image.open(path).convert("RGB") for path in saved)
    else:
        land, water = earth_engine_pictures(args.project, bounds)
        if saved:
            os.makedirs(args.pictures, exist_ok=True)
            land.save(saved[0])
            water.save(saved[1])
    base = mute(land)
    is_water = np.asarray(water)[..., 0] > 127

    columns, rows = np.meshgrid(np.arange(WIDTH) + 0.5, np.arange(HEIGHT) + 0.5)
    pixel_lon, pixel_lat = lon_lat(bounds, columns, rows)
    arrow_x, arrow_y = np.meshgrid(np.arange(ARROW_SPACING / 2, WIDTH, ARROW_SPACING),
                                   np.arange(ARROW_SPACING * 0.75, HEIGHT, ARROW_SPACING))
    arrow_x, arrow_y = arrow_x.ravel(), arrow_y.ravel()
    arrow_lon, arrow_lat = lon_lat(bounds, arrow_x, arrow_y)
    wind = Wind(args.wind)

    times = []
    when = START
    while when <= END:
        times.append(when)
        when += dt.timedelta(hours=STEP_HOURS)

    grid = grid_rows = grid_cols = window = None
    frames, speeds, painted = [], [], None
    for when in times:
        surge = read_surge(stofs_file(args.stofs, when), when)
        if grid is None:
            grid = StofsGrid(surge)
            grid_rows, grid_cols = grid.index(pixel_lon, pixel_lat)
            r0, r1 = int(grid_rows.min()) - 4, int(grid_rows.max()) + 6
            c0, c1 = int(grid_cols.min()) - 4, int(grid_cols.max()) + 6
            window = (slice(r0, r1), slice(c0, c1))
            grid_rows, grid_cols = grid_rows - r0, grid_cols - c0
        cells = surge.values[window]
        known = np.isfinite(cells)
        level = bilinear(fill_gaps(cells, known), grid_rows, grid_cols)
        covered = bilinear(known.astype("float32"), grid_rows, grid_cols) > 0.45
        paint = is_water & covered
        picture = np.where(paint[..., None], colors(level), base)

        u, v = wind.at(when, arrow_lon, arrow_lat)
        speeds.append(float(np.hypot(u, v).mean()))
        image = Image.fromarray((np.clip(picture, 0, 1) * 255).astype("uint8")).convert("RGBA")
        frames.append(Image.alpha_composite(image, draw_overlay(when, list(zip(arrow_x, arrow_y, u, v)))).convert("RGB"))
        low, high = np.percentile(level[paint], [1, 99])
        print(f"{when:%Y-%m-%d %H} UTC: surge {low:+.2f} to {high:+.2f} m (1st to 99th percentile), "
              f"mean wind {speeds[-1]:.1f} m/s, strongest {np.hypot(u, v).max():.1f} m/s")
        painted = paint

    os.makedirs(args.out, exist_ok=True)
    animation = os.path.join(args.out, "pamlico-sound-water-levels.webp")
    still = os.path.join(args.out, "pamlico-sound-water-levels_still.webp")
    durations = [FRAME_MS] * (len(frames) - 1) + [LAST_FRAME_MS]
    frames[0].save(animation, save_all=True, append_images=frames[1:], duration=durations, loop=0,
                   quality=66, method=6, minimize_size=True)
    windiest = int(np.argmax(speeds))
    frames[windiest].save(still, quality=82, method=6)
    print(f"{len(frames)} frames, model water on {100 * painted.mean():.0f}% of the picture, "
          f"still frame {times[windiest]:%Y-%m-%d %H} UTC")
    for path in (animation, still):
        print(f"{os.path.basename(path)}: {os.path.getsize(path) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
