"""Make the picture on the GeoAI tile of the homepage: four data layers of one coastal wetland.

The picture shows the same patch of the lower Roanoke River, North Carolina, where the river
enters Albemarle Sound, four times, as layers:
- on top, NISAR L-band radar (NASA-ISRO SAR Mission, Level 2 GCOV, provisional product, from the
  ASF DAAC) in false color: HH red, HV green, HH/HV blue. Flooded swamp forest is pale, because
  water under the trees reflects the radar back strongly. Download the GCOV files of one date (both
  frames if the patch spans two) from https://search.asf.alaska.edu and pass them with --gcov;
- Sentinel-1 C-band radar backscatter, VV polarization (Copernicus, drawn by Google Earth Engine);
- Sentinel-2 surface reflectance in natural color (Copernicus, drawn by Google Earth Engine);
- ground elevation from airborne lidar (USGS 3D Elevation Program, 10 m, drawn by Google Earth Engine).
The layers are data, not results.

Requirements: an Earth Engine account and Cloud project, and
    pip install earthengine-api requests numpy pillow rasterio h5py

Usage:
    earthengine authenticate
    python3 tools/geoai_layers.py --project YOUR_CLOUD_PROJECT --gcov NISAR_L2_PR_GCOV_*.h5

Writes public/research/coastal-wetland-layers.webp, 1200 x 750.
"""
import argparse
import io
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH, HEIGHT = 1200, 750
SUPER = 2                            # drawn at twice the size and reduced
EARTH_RADIUS = 6378137.0
CENTER = (-76.84, 35.885)            # longitude, latitude of the middle of the patch
PATCH_KM = 16.0
LAYER_PX = 800                       # each layer is a square of this many pixels
DATES = ("2026-06-15", "2026-08-15")  # Sentinel-1 and Sentinel-2 around the NISAR date (2026-07-12)
PAPER = (244, 238, 226)
INK = (34, 48, 43)
MUTED = (86, 96, 90)
LABELS = ["NISAR L-band radar", "Sentinel-1 C-band radar", "Sentinel-2 optical", "Lidar elevation"]
FONTS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]


def patch_bounds():
    """A square in Web Mercator, PATCH_KM on a side on the ground: west, south, east, north."""
    x = EARTH_RADIUS * math.radians(CENTER[0])
    y = EARTH_RADIUS * math.log(math.tan(math.pi / 4 + math.radians(CENTER[1]) / 2))
    half = PATCH_KM * 1000 / 2 / math.cos(math.radians(CENTER[1]))
    return x - half, y - half, x + half, y + half


def earth_engine_layers(project, bounds):
    """Sentinel-1, Sentinel-2 and lidar elevation layers as RGB squares."""
    import ee
    import requests

    ee.Initialize(project=project)
    region = ee.Geometry.Rectangle(list(bounds), "EPSG:3857", False)
    radar = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(region).filterDate(*DATES)
             .filter(ee.Filter.eq("instrumentMode", "IW"))
             .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
             .select("VV").median().visualize(min=-20, max=-2))
    optical = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region).filterDate(*DATES)
               .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
               .median().select(["B4", "B3", "B2"]).visualize(min=100, max=1300, gamma=1.25))
    elevation = ee.ImageCollection("USGS/3DEP/10m_collection").filterBounds(region).mosaic().select("elevation")
    relief = ee.Terrain.hillshade(elevation.multiply(4).setDefaultProjection("EPSG:3857", None, 10)).visualize(min=40, max=190)
    # Flat ground has a hillshade of about 180, so it keeps nearly its full color.
    tint = elevation.visualize(min=0, max=9, palette=["4a8db0", "7fbcb0", "c9e0a8", "f0e4b6", "d8ab72"])
    lidar = tint.multiply(relief).divide(255).uint8()

    out = []
    for picture in (radar, optical, lidar):
        url = picture.getThumbURL({"region": region, "dimensions": f"{LAYER_PX}x{LAYER_PX}",
                                   "crs": "EPSG:3857", "format": "png"})
        reply = requests.get(url, timeout=600)
        reply.raise_for_status()
        out.append(Image.open(io.BytesIO(reply.content)).convert("RGBA"))
    return out


def nisar_layer(paths, bounds):
    """NISAR GCOV HH and HV from one date, on the same square grid, as a false-color RGBA square."""
    import h5py
    import rasterio
    from rasterio.transform import from_bounds, from_origin
    from rasterio.warp import Resampling, reproject, transform_bounds

    west, south, east, north = transform_bounds("EPSG:3857", "EPSG:32618", *bounds)
    margin = 500
    x0, y0 = math.floor((west - margin) / 10) * 10, math.ceil((north + margin) / 10) * 10
    cols, rows = int((east + margin - x0) / 10), int((y0 - (south - margin)) / 10)
    power = {key: np.full((rows, cols), np.nan, "float32") for key in ("HHHH", "HVHV")}
    for path in paths:
        with h5py.File(path, "r") as f:
            grids = f["science/LSAR/GCOV/grids/frequencyA"]
            if int(grids["projection"][()]) != 32618:
                raise SystemExit(f"{path} is not on UTM zone 18N.")
            x, y = grids["xCoordinates"][()], grids["yCoordinates"][()]
            c0, c1 = np.searchsorted(x, [x0, x0 + cols * 10])
            r0, r1 = np.searchsorted(-y, [-y0, -(y0 - rows * 10)])
            if c1 <= c0 or r1 <= r0:
                continue
            # Cell centers of this file inside the patch, as rows and columns of the patch grid
            pr = np.round((y0 - y[r0:r1]) / 10 - 0.5).astype(int)
            pc = np.round((x[c0:c1] - x0) / 10 - 0.5).astype(int)
            for key in power:
                part = grids[key][r0:r1, c0:c1].astype("float32")
                part[~(part > 0)] = np.nan
                target = power[key][pr[0]:pr[0] + part.shape[0], pc[0]:pc[0] + part.shape[1]]
                fill = np.isnan(target) & np.isfinite(part[:target.shape[0], :target.shape[1]])
                target[fill] = part[:target.shape[0], :target.shape[1]][fill]
    layers = []
    for key in ("HHHH", "HVHV"):
        out = np.full((LAYER_PX, LAYER_PX), np.nan, "float32")
        reproject(power[key], out, src_transform=from_origin(x0, y0, 10, 10), src_crs="EPSG:32618",
                  dst_transform=from_bounds(*bounds, LAYER_PX, LAYER_PX), dst_crs="EPSG:3857",
                  src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.average)
        layers.append(10 * np.log10(out))
    hh, hv = layers
    print(f"NISAR covers {100 * np.isfinite(hh).mean():.1f}% of the patch, median HH {np.nanmedian(hh):.1f} dB, "
          f"HV {np.nanmedian(hv):.1f} dB")
    rgb = np.stack([np.clip((hh + 18) / 18, 0, 1), np.clip((hv + 24) / 16, 0, 1), np.clip((hh - hv) / 12, 0, 1)], axis=-1)
    alpha = np.where(np.isfinite(hh), 255, 0)[..., None]
    return Image.fromarray(np.concatenate([np.nan_to_num(rgb) * 255, alpha], axis=-1).astype("uint8"), "RGBA")


def diamond(layer, center, width):
    """The square layer drawn as a flat diamond (north toward the upper right), with its four corners."""
    s = SUPER
    w, h = width * s, width * s / 2
    cx, cy = center[0] * s, center[1] * s
    top, right, bottom, left = (cx, cy - h / 2), (cx + w / 2, cy), (cx, cy + h / 2), (cx - w / 2, cy)
    n = layer.width
    # Affine map from picture positions back to layer pixels: top -> (0, 0), right -> (n, 0), left -> (0, n)
    a = np.array([[top[0], top[1], 1], [right[0], right[1], 1], [left[0], left[1], 1]], "float64")
    u = np.linalg.solve(a, [0, n, 0])
    v = np.linalg.solve(a, [0, 0, n])
    size = (WIDTH * s, HEIGHT * s)
    flat = layer.transform(size, Image.AFFINE, (*u, *v), resample=Image.BICUBIC)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon([top, right, bottom, left], fill=255)
    flat.putalpha(mask)
    return flat, (top, right, bottom, left)


def font(size):
    for path in FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size * SUPER)
    return ImageFont.load_default(size * SUPER)


def compose(layers):
    """Stack the layers, the first on top, with shadows, guide lines and labels."""
    s = SUPER
    canvas = Image.new("RGBA", (WIDTH * s, HEIGHT * s), PAPER + (255,))
    layer_width, gap = 520, 140
    first = 40 + layer_width / 4                         # center of the top layer
    centers = [(330, first + k * gap) for k in range(len(layers))]
    corners = []
    # Bottom layer first, so that each layer covers the back of the one below it.
    for layer, center in reversed(list(zip(layers, centers))):
        flat, quad = diamond(layer, center, layer_width)
        shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).polygon([(x, y + 14 * s) for x, y in quad], fill=(34, 48, 43, 70))
        canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(12 * s)))
        canvas = Image.alpha_composite(canvas, flat)
        ImageDraw.Draw(canvas).polygon(quad, outline=(255, 255, 255, 230), width=2 * s)
        corners.append(quad)
    corners.reverse()

    draw = ImageDraw.Draw(canvas)
    # Dashed guides down the left and right corners show that the layers are the same place.
    for side in (1, 3):
        for upper, lower in zip(corners, corners[1:]):
            (x, y0), (_, y1) = upper[side], lower[side]
            for y in np.arange(y0 + 6 * s, y1 - 4 * s, 14 * s):
                draw.line([(x, y), (x, min(y + 7 * s, y1))], fill=MUTED + (150,), width=2 * s)
    text = font(40)
    for label, quad in zip(LABELS, corners):
        x, y = quad[1]
        start = (x + 22 * s, y)
        end = (x + 70 * s, y)
        draw.line([start, end], fill=MUTED + (255,), width=2 * s)
        draw.ellipse((start[0] - 5 * s, y - 5 * s, start[0] + 5 * s, y + 5 * s), fill=MUTED + (255,))
        draw.text((end[0] + 14 * s, y), label, font=text, fill=INK + (255,), anchor="lm")
    return canvas.resize((WIDTH, HEIGHT), Image.LANCZOS).convert("RGB")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gcov", nargs="+", required=True, help="NISAR L2 GCOV files of one date")
    parser.add_argument("--project", default=os.environ.get("EE_PROJECT"),
                        help="Google Cloud project registered for Earth Engine")
    parser.add_argument("--layers", help="folder to keep the Earth Engine layers in, so that a later run "
                        "does not fetch them again")
    parser.add_argument("--out", default=os.path.join(here, "..", "public", "research"))
    args = parser.parse_args()

    bounds = patch_bounds()
    names = ["radar.png", "optical.png", "lidar.png"]
    saved = [os.path.join(args.layers, name) for name in names] if args.layers else []
    if saved and all(os.path.exists(path) for path in saved):
        radar, optical, lidar = (Image.open(path).convert("RGBA") for path in saved)
    else:
        radar, optical, lidar = earth_engine_layers(args.project, bounds)
        if saved:
            os.makedirs(args.layers, exist_ok=True)
            for picture, path in zip((radar, optical, lidar), saved):
                picture.save(path)
    nisar = nisar_layer(args.gcov, bounds)
    plain = Image.new("RGBA", nisar.size, (20, 24, 30, 255))
    picture = compose([Image.alpha_composite(plain, nisar), radar, optical, lidar])
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "coastal-wetland-layers.webp")
    picture.save(path, quality=84, method=6)
    print(f"{os.path.basename(path)}: {os.path.getsize(path) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
