"""A dinosaur loaded into Google Earth Engine as if it were a satellite image.

A satellite image is a grid of numbers plus the coordinates that say where the grid sits on
the Earth. Earth Engine does not care what the numbers show. Here the grid is a drawing of a
dinosaur, 46 cells wide and 26 cells tall, with each cell 4 km across. Every frame of the
animation is one "acquisition": the same grid placed 28 km farther east. Earth Engine draws
each frame over a real satellite picture, as it would draw any image in a satellite time series.

The idea comes from a dinosaur animation shared in the Earth Engine community. This version,
its drawing and its code were written for teaching.

Requirements: an Earth Engine account and Cloud project, and
    pip install earthengine-api pillow requests

Usage:
    earthengine authenticate
    python3 dinosaur_as_satellite_image.py --project YOUR_CLOUD_PROJECT

Background image: NASA MODIS surface reflectance (MCD43A4), October 2024.
"""
import argparse
import io
import os

import ee
import requests
from PIL import Image

CRS = "EPSG:32617"                 # UTM zone 17 North, coordinates in meters
REGION = [150_000, 3_700_000, 1_050_000, 4_100_000]   # North Carolina and its neighbors
CELL = 4_000                       # size of one dinosaur cell on the ground, in meters
STEP = 28_000                      # distance walked between two frames, in meters
FRAMES = 40
START_X, TOP_Y = -44_000, 3_990_000   # upper-left corner of the grid in the first frame

# The two drawings of the walk. Each character is one cell of the grid.
POSES = [[
    "......................................XXXX....",
    ".....................................X####X...",
    "...................................XX######X..",
    "..................................X######o##X.",
    ".................................X#########X..",
    "...............................XX########XX...",
    "..............................X######XXXX.....",
    "................XXXXXXXX...XXX######X.........",
    "...........XXXXX########XXX########X..........",
    "..........X#######################X...........",
    "........XX#######################X............",
    ".......X########################X.............",
    "......X########################X..............",
    ".....X#########################X..............",
    "....X#########################X...............",
    "...X#########################X................",
    "..X#########################X.................",
    ".X#####XXX#################X..................",
    "X###XXX..X###X+++XXXXXX####X..................",
    "X##X....X####XX+++X...X+###X..................",
    ".XX.....X###X.X+++X...X+###X..................",
    "........X###X.X+++X..X+++###X.................",
    ".......X####X..X+++X.X+++###XX................",
    ".......X####X..X++++X++++#####X...............",
    "........XXXX....XXXX.XXXXXXXXX................",
    "..............................................",
], [
    "......................................XXXX....",
    ".....................................X####X...",
    "...................................XX######X..",
    "..................................X######o##X.",
    ".................................X#########X..",
    "...............................XX########XX...",
    "..............................X######XXXX.....",
    "................XXXXXXXX...XXX######X.........",
    "...........XXXXX########XXX########X..........",
    "..........X#######################X...........",
    "........XX#######################X............",
    ".......X########################X.............",
    "......X########################X..............",
    ".....X#########################X..............",
    "....X#########################X...............",
    "...X#########################X................",
    "..X#########################X.................",
    ".X#####XXXX###############++X.................",
    "X###XXX....X###XXXXXX####X+++X................",
    "X##X......X+####X...X###XX+++X................",
    ".XX.......X++###X...X###X.X++X................",
    "..........X++###X..X###X..X+++X...............",
    ".........X+++####X.X###X..X+++XX..............",
    ".........X++++####X####X...X++++X.............",
    "..........XXXXXXXX.XXXX.....XXXX..............",
    "..............................................",
]]

# Cell values and their colors: 0 is empty, then outline, body, far-side legs and eye.
VALUE = {".": 0, "X": 1, "#": 2, "+": 3, "o": 4}
PALETTE = ["141414", "f07828", "aa5019", "ffffff"]


def grid_to_image(rows, left_x, top_y):
    """Place a grid of numbers on the map with its upper-left corner at (left_x, top_y)."""
    numbers = [[VALUE[character] for character in row] for row in rows]
    height, width = len(numbers), len(numbers[0])
    grid = ee.Image(ee.Array(numbers))

    # The same six numbers a GeoTIFF stores: cell size and the position of the corner.
    placement = ee.Projection(CRS, [CELL, 0, left_x, 0, -CELL, top_y])
    cell = ee.Image.pixelCoordinates(placement).floor().toInt()
    column, row = cell.select("x"), cell.select("y")

    inside = column.gte(0).And(column.lt(width)).And(row.gte(0)).And(row.lt(height))
    value = grid.arrayGet(ee.Image.cat([row.clamp(0, height - 1), column.clamp(0, width - 1)]))
    return value.updateMask(inside.And(value.gt(0)))


def background():
    """A real satellite picture of the same area, with the state outline on top."""
    modis = (ee.ImageCollection("MODIS/061/MCD43A4")
             .filterDate("2024-10-01", "2024-11-01")
             .select(["Nadir_Reflectance_Band1", "Nadir_Reflectance_Band4", "Nadir_Reflectance_Band3"])
             .median()
             .visualize(min=0, max=2600, gamma=1.5))
    ocean = ee.Image.constant([12, 30, 58]).toByte().rename(["vis-red", "vis-green", "vis-blue"])
    state = ee.FeatureCollection("TIGER/2018/States").filter(ee.Filter.eq("NAME", "North Carolina"))
    outline = ee.Image().byte().paint(state, 1, 2).visualize(palette=["ffffff"], opacity=0.8)
    return ocean.blend(modis).blend(outline)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", default=os.environ.get("EE_PROJECT"),
                        help="Google Cloud project registered for Earth Engine")
    parser.add_argument("--out", default="dinosaur_as_satellite_image.gif")
    args = parser.parse_args()
    ee.Initialize(project=args.project)

    scene = background()
    frames = []
    for number in range(FRAMES):
        pose = POSES[(number // 2) % 2]
        dinosaur = grid_to_image(pose, START_X + number * STEP, TOP_Y)
        frames.append(scene.blend(dinosaur.visualize(min=1, max=4, palette=PALETTE)))

    # Earth Engine can return the whole collection as one GIF with
    # ee.ImageCollection.fromImages(frames).getVideoThumbURL(...). Downloading the frames one
    # by one keeps the background identical in every frame, so the saved GIF only has to
    # store the part that moves and is about a tenth of the size.
    region = ee.Geometry.Rectangle(REGION, CRS, False)
    pictures = []
    for number, frame in enumerate(frames):
        url = frame.getThumbURL({"region": region, "dimensions": 720, "crs": CRS, "format": "png"})
        reply = requests.get(url, timeout=300)
        reply.raise_for_status()
        pictures.append(Image.open(io.BytesIO(reply.content)).convert("RGB"))
        print(f"  frame {number + 1} of {FRAMES}")

    colors = pictures[FRAMES // 2].quantize(128, dither=Image.Dither.NONE)
    pictures = [picture.quantize(palette=colors, dither=Image.Dither.NONE) for picture in pictures]
    pictures[0].save(args.out, save_all=True, append_images=pictures[1:], duration=100, loop=0)
    print(f"saved {args.out} ({os.path.getsize(args.out) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
