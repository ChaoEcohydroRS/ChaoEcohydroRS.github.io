"""Make the pictures shown on the Research page from public satellite and aerial imagery.

Each picture is a view of a study area, drawn by Google Earth Engine. They illustrate where a
project works. They are not results.

Requirements: an Earth Engine account and Cloud project, and
    pip install earthengine-api pillow requests

Usage:
    earthengine authenticate
    python3 tools/research_images.py --project YOUR_CLOUD_PROJECT            # all pictures
    python3 tools/research_images.py --project YOUR_CLOUD_PROJECT --only ghost-forests

Pictures are written to public/research/ as WebP, 1200 x 750 pixels.
"""
import argparse
import io
import math
import os

import ee
import requests
from PIL import Image

WIDTH, HEIGHT = 1200, 750
EARTH_RADIUS = 6378137.0


def frame(lon, lat, width_km):
    """A 16:10 rectangle in Web Mercator centered on (lon, lat) and width_km wide on the ground."""
    x = EARTH_RADIUS * math.radians(lon)
    y = EARTH_RADIUS * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    half_w = width_km * 1000 / 2 / math.cos(math.radians(lat))
    half_h = half_w * HEIGHT / WIDTH
    return ee.Geometry.Rectangle([x - half_w, y - half_h, x + half_w, y + half_h], "EPSG:3857", False)


def sentinel2(region, start, end, bands, low, high, gamma=1.2, cloud=10, clearest=False):
    """Sentinel-2 surface reflectance: the median of low-cloud images, or the single clearest image."""
    images = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
              .filterBounds(region).filterDate(start, end)
              .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", cloud)))
    if clearest:
        day = ee.Date(images.sort("CLOUDY_PIXEL_PERCENTAGE").first().get("system:time_start"))
        images = images.filterDate(day.advance(-12, "hour"), day.advance(12, "hour"))
        image = images.mosaic()
    else:
        image = images.median()
    return image.select(bands).visualize(min=low, max=high, gamma=gamma)


def landsat(region, years, months, low, high, gamma=1.2):
    """Landsat 8 and 9 surface reflectance in natural color: the median of cloud-free observations."""
    def clear_reflectance(image):
        quality = image.select("QA_PIXEL")
        clear = (quality.bitwiseAnd(1 << 1).eq(0)          # dilated cloud
                 .And(quality.bitwiseAnd(1 << 3).eq(0))    # cloud
                 .And(quality.bitwiseAnd(1 << 4).eq(0)))   # cloud shadow
        return image.select(["SR_B4", "SR_B3", "SR_B2"]).multiply(0.0000275).add(-0.2).updateMask(clear)

    images = (ee.ImageCollection("LANDSAT/LC08/C02/T1_L2").merge(ee.ImageCollection("LANDSAT/LC09/C02/T1_L2"))
              .filterBounds(region)
              .filter(ee.Filter.calendarRange(years[0], years[1], "year"))
              .filter(ee.Filter.calendarRange(months[0], months[1], "month"))
              .map(clear_reflectance))
    return images.median().visualize(min=low, max=high, gamma=gamma)


def naip(region, start, end):
    """USDA NAIP aerial photography in natural color."""
    return (ee.ImageCollection("USDA/NAIP/DOQQ").filterBounds(region).filterDate(start, end)
            .mosaic().select(["R", "G", "B"]).visualize(min=20, max=215, gamma=1.1))


def florence_flood(region):
    """Sentinel-1 radar before and after Hurricane Florence. Newly flooded land shows in red."""
    radar = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(region)
             .filter(ee.Filter.eq("instrumentMode", "IW"))
             .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV"))
    before = radar.filterDate("2018-08-01", "2018-09-10").median()
    after = radar.filterDate("2018-09-14", "2018-09-26").min()
    return ee.Image.cat([before, after, after]).visualize(min=-20, max=-4)


SCENES = {
    # Carolina bays and managed pine forest in Bladen County, North Carolina
    "forest-biomass-change": lambda: (
        lambda r: (r, sentinel2(r, "2024-05-01", "2024-10-01", ["B4", "B3", "B2"], 150, 1900)))(frame(-78.57, 34.68, 46)),
    # Pamlico Sound and the Outer Banks
    "pamlico-sound-water-levels": lambda: (
        lambda r: (r, sentinel2(r, "2023-10-01", "2024-04-01", ["B4", "B3", "B2"], 150, 1700, cloud=5)))(frame(-76.20, 35.25, 190)),
    # Lower Roanoke River floodplain in winter, near-infrared composite (flooded forest is dark)
    "forested-wetlands-nisar": lambda: (
        lambda r: (r, sentinel2(r, "2024-01-01", "2024-03-20", ["B8", "B4", "B3"], 200, 3200)))(frame(-76.93, 35.93, 44)),
    # Carolina Beach, North Carolina
    "high-tide-flooding": lambda: (
        lambda r: (r, naip(r, "2022-01-01", "2023-01-01")))(frame(-77.892, 34.042, 3.2)),
    # Sediment over the shoals at Cape Lookout
    "coastal-water-clarity": lambda: (
        lambda r: (r, sentinel2(r, "2023-01-01", "2024-12-31", ["B4", "B3", "B2"], 150, 1500, cloud=3, clearest=True)))(frame(-76.52, 34.60, 40)),
    # Northeast Cape Fear River after Hurricane Florence
    "florence-flood-mapping": lambda: (
        lambda r: (r, florence_flood(r)))(frame(-77.85, 34.50, 60)),
    # Forest, marsh and open water at the shore of the Alligator River National Wildlife Refuge
    "ghost-forests": lambda: (
        lambda r: (r, naip(r, "2022-01-01", "2023-01-01")))(frame(-75.745, 35.775, 2.4)),
    # Pine plantations and bottomland forest in the Green Swamp, southeastern North Carolina
    "canopy-height": lambda: (
        lambda r: (r, naip(r, "2022-01-01", "2023-01-01")))(frame(-78.33, 34.13, 9)),
    # Peace-Athabasca Delta, Alberta, in summer
    "peace-athabasca-delta": lambda: (
        lambda r: (r, landsat(r, (2021, 2024), (7, 8), 0.01, 0.17)))(frame(-111.55, 58.62, 110)),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", default=os.environ.get("EE_PROJECT"),
                        help="Google Cloud project registered for Earth Engine")
    parser.add_argument("--only", nargs="*", help="names of the pictures to make (default: all)")
    parser.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "public", "research"))
    args = parser.parse_args()
    ee.Initialize(project=args.project)
    os.makedirs(args.out, exist_ok=True)

    for name in args.only or SCENES:
        region, picture = SCENES[name]()
        url = picture.getThumbURL({"region": region, "dimensions": f"{WIDTH}x{HEIGHT}",
                                   "crs": "EPSG:3857", "format": "png"})
        reply = requests.get(url, timeout=600)
        reply.raise_for_status()
        path = os.path.join(args.out, name + ".webp")
        Image.open(io.BytesIO(reply.content)).convert("RGB").save(path, quality=82, method=6)
        print(f"{name}: {os.path.getsize(path) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
