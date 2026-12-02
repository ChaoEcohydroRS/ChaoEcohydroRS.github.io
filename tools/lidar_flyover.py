"""Make the lidar video shown on the Research page: a slow view across a managed forest.

The points are airborne lidar returns from the USGS 3D Elevation Program (Bladen County, North
Carolina, flown in January 2020 after Hurricane Florence), public domain, read from the Entwine
Point Tile copy at https://s3-us-west-2.amazonaws.com/usgs-lidar-public/NC_HurricaneFlorence_7_2020/ .
Each point is colored by its height above the ground. Nothing here is a result of mine.

The patch was chosen from aerial photographs for its mix of stand ages. It has no connection to
any field plot.

Requirements:
    pip install numpy requests pillow "laspy[lazrs]" av

Usage:
    python3 tools/lidar_flyover.py --cache FOLDER      # downloads the points the first time
    python3 tools/lidar_flyover.py --cache FOLDER --test 0.5     # one frame only, to try settings

    python3 tools/lidar_flyover.py --cache FOLDER --encode-only  # new video from the frames already drawn

Writes public/research/forest-biomass-change.mp4 (the video) and
public/research/forest-biomass-change.webp (its first frame, shown before the video plays and to
visitors who ask for reduced motion).
"""
import argparse
import datetime as dt
import io
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont

BUCKET = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public"
DATASET = "NC_HurricaneFlorence_7_2020"
EARTH_RADIUS = 6378137.0
CENTER = (-78.58784, 34.72052)      # longitude, latitude of the middle of the patch
PATCH_M = (1000, 700)               # east-west and north-south extent, meters

WIDTH, HEIGHT = 1200, 750
SUPER = 2                           # frames are drawn at twice the size and reduced
FIELD_OF_VIEW = 40                  # degrees, horizontal
TARGET = (0.0, -100.0, 8.0)         # the camera looks at this point: meters east, north of the center, and up
ORBIT_RADIUS, CAMERA_HEIGHT = 330.0, 105.0      # meters from the target on the ground, and above the ground
SWAY, LIFT = 14.0, 18.0             # the camera circles: degrees to each side of due south, meters up and down
SECONDS, FPS = 8, 24                # one circle, which ends where it began, so the video loops
VIDEO_SIZE, QUALITY = (960, 600), 31            # size of the video and its x264 quality (lower is better and larger)
TOP_HEIGHT = 20.0                   # meters above ground at the top of the color scale; taller points take the top color
POINT_M = 0.26                      # drawn size of a point on the ground, meters
FOG_FROM, FOG_TO = 330.0, 1150.0    # points fade into the background between these distances
SHADING = 45.0                      # strength of the depth shading that separates the crowns

# Viridis, dark purple (low) to yellow (tall)
PALETTE = np.array([[68, 1, 84], [71, 45, 123], [59, 82, 139], [44, 114, 142], [33, 145, 140],
                    [40, 174, 128], [94, 201, 98], [173, 220, 48], [253, 231, 37]], "float32")
SKY_TOP, SKY_BOTTOM = np.array([12, 28, 58], "float32"), np.array([44, 86, 128], "float32")
FONTS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]


def fetch_points(dataset):
    """All lidar returns inside the patch: east, north (meters from the center), elevation, class, GPS time."""
    import laspy
    import requests

    EPT = f"{BUCKET}/{dataset}"
    session = requests.Session()
    info = session.get(f"{EPT}/ept.json", timeout=120).json()
    x0, y0, _, x1, _, _ = info["bounds"]
    side = x1 - x0
    stretch = 1 / math.cos(math.radians(CENTER[1]))        # Web Mercator meters per ground meter
    cx = EARTH_RADIUS * math.radians(CENTER[0])
    cy = EARTH_RADIUS * math.log(math.tan(math.pi / 4 + math.radians(CENTER[1]) / 2))
    west, east = cx - PATCH_M[0] / 2 * stretch, cx + PATCH_M[0] / 2 * stretch
    south, north = cy - PATCH_M[1] / 2 * stretch, cy + PATCH_M[1] / 2 * stretch

    counts = {}

    def load(key):
        counts.update(session.get(f"{EPT}/ept-hierarchy/{key}.json", timeout=120).json())

    load("0-0-0-0")
    wanted, stack = [], [(0, 0, 0, 0)]
    while stack:
        depth, i, j, k = stack.pop()
        key = f"{depth}-{i}-{j}-{k}"
        if key not in counts:
            continue
        size = side / 2 ** depth
        if x0 + i * size > east or x0 + (i + 1) * size < west or y0 + j * size > north or y0 + (j + 1) * size < south:
            continue
        if counts[key] == -1:          # the counts below this node are in a file of their own
            load(key)
        if counts[key] > 0:
            wanted.append(key)
        stack.extend((depth + 1, 2 * i + a, 2 * j + b, 2 * k + c) for a in (0, 1) for b in (0, 1) for c in (0, 1))
    print(f"{len(wanted)} point files to read")

    def read(key):
        reply = session.get(f"{EPT}/ept-data/{key}.laz", timeout=300)
        reply.raise_for_status()
        las = laspy.read(io.BytesIO(reply.content))
        x, y = np.asarray(las.x), np.asarray(las.y)
        keep = (x >= west) & (x <= east) & (y >= south) & (y <= north)
        return (((x[keep] - cx) / stretch).astype("float32"), ((y[keep] - cy) / stretch).astype("float32"),
                np.asarray(las.z)[keep].astype("float32"), np.asarray(las.classification)[keep].astype("uint8"),
                np.asarray(las.gps_time)[keep].astype("float64"))

    with ThreadPoolExecutor(16) as pool:
        parts = list(pool.map(read, wanted))
    return [np.concatenate([part[n] for part in parts]) for n in range(5)]


def fill_gaps(values, known):
    """Spread values into neighboring empty cells until every cell has one."""
    values, known = np.where(known, values, 0).astype("float32"), known.astype("float32")
    shape = values.shape
    while known.min() == 0:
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


def bilinear(grid, row, col):
    r0 = np.clip(np.floor(row).astype(int), 0, grid.shape[0] - 2)
    c0 = np.clip(np.floor(col).astype(int), 0, grid.shape[1] - 2)
    fr, fc = np.clip(row - r0, 0, 1), np.clip(col - c0, 0, 1)
    top = grid[r0, c0] * (1 - fc) + grid[r0, c0 + 1] * fc
    bottom = grid[r0 + 1, c0] * (1 - fc) + grid[r0 + 1, c0 + 1] * fc
    return top * (1 - fr) + bottom * fr


def ground_surface(x, y, z, kind, cell=2.0):
    """Ground elevation under every point, from the returns classified as ground."""
    cols, rows = ((x - x.min()) / cell).astype(int), ((y - y.min()) / cell).astype(int)
    shape = (rows.max() + 1, cols.max() + 1)
    ground = kind == 2
    total, count = np.zeros(shape, "float64"), np.zeros(shape, "float64")
    np.add.at(total, (rows[ground], cols[ground]), z[ground])
    np.add.at(count, (rows[ground], cols[ground]), 1)
    surface = fill_gaps(total / np.maximum(count, 1), count > 0)
    return bilinear(surface, (y - y.min()) / cell - 0.5, (x - x.min()) / cell - 0.5)


def point_colors(height, kind):
    position = np.clip(height / TOP_HEIGHT, 0, 1) * (len(PALETTE) - 1)
    colors = np.stack([np.interp(position, np.arange(len(PALETTE)), PALETTE[:, k]) for k in range(3)], axis=-1)
    colors = 26 + colors * 0.92      # lift the darkest colors a little, so that the ground stays visible
    colors[kind == 6] = 245          # buildings, if any, in white
    return colors.astype("float32")


def background():
    ramp = np.linspace(0, 1, HEIGHT * SUPER, dtype="float32")[:, None, None]
    return np.broadcast_to(SKY_TOP * (1 - ramp) + SKY_BOTTOM * ramp, (HEIGHT * SUPER, WIDTH * SUPER, 3)).copy()


def render(points, colors, sky, azimuth, height):
    """One frame. The camera is ORBIT_RADIUS from the target, at `azimuth` degrees from north, `height` m up."""
    w, h = WIDTH * SUPER, HEIGHT * SUPER
    focal = w / 2 / math.tan(math.radians(FIELD_OF_VIEW / 2))
    a = math.radians(azimuth)
    eye = np.array([TARGET[0] + ORBIT_RADIUS * math.sin(a), TARGET[1] + ORBIT_RADIUS * math.cos(a), height], "float32")
    forward = np.array(TARGET, "float32") - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1]).astype("float32")
    right /= np.linalg.norm(right)
    up = np.cross(right, forward).astype("float32")

    rel = points - eye
    depth = rel @ forward
    with np.errstate(divide="ignore", invalid="ignore"):
        px = w / 2 + focal * (rel @ right) / depth
        py = h / 2 - focal * (rel @ up) / depth
    seen = np.flatnonzero((depth > 30) & (px > -8) & (px < w + 8) & (py > -8) & (py < h + 8))
    seen = seen[np.argsort(-depth[seen])]                   # far to near, so that near points are drawn last
    depth, ix, iy = depth[seen], px[seen].astype(np.int64), py[seen].astype(np.int64)
    size = np.clip(np.rint(POINT_M * focal / depth), 2, 8).astype(int)

    fog = 0.85 * np.clip((depth - FOG_FROM) / (FOG_TO - FOG_FROM), 0, 1)[:, None] ** 1.3
    shown = colors[seen] * (1 - fog) + sky[np.clip(iy, 0, h - 1), np.clip(ix, 0, w - 1)] * fog

    picture, depths = sky.reshape(-1, 3).copy(), np.full(w * h, np.inf, "float32")
    for s in np.unique(size):                               # sizes grow toward the camera: far sizes first
        members = np.flatnonzero(size == s)
        offsets = np.arange(s) - s // 2
        oy, ox = (v.ravel() for v in np.meshgrid(offsets, offsets, indexing="ij"))
        yy, xx = iy[members][:, None] + oy[None, :], ix[members][:, None] + ox[None, :]
        inside = (yy >= 0) & (yy < h) & (xx >= 0) & (xx < w)
        cells = (yy * w + xx)[inside]
        which = np.broadcast_to(members[:, None], yy.shape)[inside]
        picture[cells] = shown[which]
        depths[cells] = depth[which]

    # Depth shading: a pixel is darkened where its neighbors are nearer to the camera.
    drawn = np.isfinite(depths).reshape(h, w)
    log_depth = np.where(drawn, np.log2(np.where(drawn, depths.reshape(h, w), 1)), np.float32(99))
    padded = np.pad(log_depth, 2, mode="edge")
    response = np.zeros((h, w), "float32")
    for dy, dx in ((0, 2), (4, 2), (2, 0), (2, 4)):
        response += np.maximum(0, log_depth - padded[dy:dy + h, dx:dx + w])
    shade = np.where(drawn, np.exp(-response / 4 * SHADING), 1)[..., None]
    picture = picture.reshape(h, w, 3) * shade
    small = picture.reshape(HEIGHT, SUPER, WIDTH, SUPER, 3).mean(axis=(1, 3))
    return Image.fromarray(np.clip(small, 0, 255).astype("uint8"))


def font(size):
    for path in FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def legend(taller):
    """The color scale, bottom right. `taller` says that some points are above the top of the scale."""
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    text, bar_w, bar_h = font(28), 330, 22
    plate = (WIDTH - 28 - bar_w - 56, HEIGHT - 28 - 128, WIDTH - 28, HEIGHT - 28)
    draw.rounded_rectangle(plate, radius=12, fill=(8, 14, 28, 215))
    left, top = plate[0] + 28, plate[1] + 52
    draw.text((left, plate[1] + 12), "Height above ground (m)", font=text, fill=(255, 255, 255, 255))
    position = np.linspace(0, len(PALETTE) - 1, bar_w)
    ramp = np.stack([np.interp(position, np.arange(len(PALETTE)), PALETTE[:, k]) for k in range(3)], axis=-1)
    overlay.paste(Image.fromarray(ramp[None].repeat(bar_h, axis=0).astype("uint8")), (left, top))
    for value in (0, TOP_HEIGHT / 2, TOP_HEIGHT):
        name = f"{value:g}" + ("+" if taller and value == TOP_HEIGHT else "")
        x = left + value / TOP_HEIGHT * bar_w
        draw.text((x - draw.textlength(name, font=text) / 2, top + bar_h + 6), name, font=text, fill=(255, 255, 255, 255))
    return overlay


def write_video(path, frames):
    import av

    container = av.open(path, "w", options={"movflags": "+faststart"})
    stream = container.add_stream("libx264", rate=FPS, options={"crf": str(QUALITY), "preset": "slow"})
    stream.width, stream.height, stream.pix_fmt = VIDEO_SIZE[0], VIDEO_SIZE[1], "yuv420p"
    for image in frames:
        small = image.resize(VIDEO_SIZE, Image.LANCZOS)
        for packet in stream.encode(av.VideoFrame.from_image(small)):
            container.mux(packet)
    for packet in stream.encode():
        container.mux(packet)
    container.close()


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", required=True, help="folder to keep the downloaded points in")
    parser.add_argument("--dataset", default=DATASET, help="name of the lidar project in the USGS bucket")
    parser.add_argument("--test", type=float, help="only save one frame, at this position of the circle (0 to 1)")
    parser.add_argument("--encode-only", action="store_true", help="make the video again from the frames in the cache")
    parser.add_argument("--out", default=os.path.join(here, "..", "public", "research"))
    args = parser.parse_args()

    folder = os.path.join(args.cache, "frames")
    if args.encode_only:
        encode(folder, args.out)
        return
    os.makedirs(folder, exist_ok=True)

    saved = os.path.join(args.cache, f"points_{args.dataset}.npz")
    if os.path.exists(saved):
        data = np.load(saved)
        x, y, z, kind, when = data["x"], data["y"], data["z"], data["kind"], data["when"]
    else:
        x, y, z, kind, when = fetch_points(args.dataset)
        os.makedirs(args.cache, exist_ok=True)
        np.savez(saved, x=x, y=y, z=z, kind=kind, when=when)
    if x.size == 0:
        raise SystemExit(f"{args.dataset} has no points in the patch.")
    classes, counts = np.unique(kind, return_counts=True)
    print(f"{x.size / 1e6:.2f} million points, {x.size / (PATCH_M[0] * PATCH_M[1]):.1f} per square meter, "
          f"classes {dict(zip(classes.tolist(), counts.tolist()))}")
    # GPS time in the files counts seconds from 1980-01-06, less one billion
    flown = [dt.datetime(1980, 1, 6) + dt.timedelta(seconds=float(t) + 1e9) for t in np.percentile(when, [0, 100])]
    print(f"flown between {flown[0]:%Y-%m-%d} and {flown[1]:%Y-%m-%d}")

    floor = ground_surface(x, y, z, kind)
    height = z - floor
    keep = ~np.isin(kind, (7, 18)) & (height > -1) & (height < 60)      # drop noise (classes 7 and 18) and stray returns
    x, y, z, kind, height = x[keep], y[keep], z[keep], kind[keep], height[keep]
    tall = np.percentile(height[height > 2], [50, 95, 99.9])
    print(f"relief of the ground {np.ptp(floor[keep]):.1f} m; vegetation taller than 2 m: median {tall[0]:.1f} m, "
          f"95th percentile {tall[1]:.1f} m, tallest {tall[2]:.1f} m")
    points = np.stack([x, y, z - np.median(floor)], axis=1).astype("float32")
    above = float((height > TOP_HEIGHT).mean())
    print(f"{100 * above:.1f}% of the points are above the top of the color scale ({TOP_HEIGHT:g} m)")
    colors, sky, key = point_colors(height, kind), background(), legend(above > 0.001)

    def frame(position):
        turn = 2 * math.pi * position
        azimuth, height = 180 - SWAY * math.cos(turn), CAMERA_HEIGHT + LIFT * math.sin(turn)
        return Image.alpha_composite(render(points, colors, sky, azimuth, height).convert("RGBA"), key).convert("RGB")

    if args.test is not None:
        path = os.path.join(args.cache, f"test_{args.test:.2f}.png")      # kept out of the published folder
        frame(args.test).save(path)
        print(path)
        return
    count = SECONDS * FPS
    for n in range(count):
        frame(n / count).save(os.path.join(folder, f"{n:04d}.png"), compress_level=1)
        if n % 24 == 0:
            print(f"frame {n + 1} of {count}")
    encode(folder, args.out)


def encode(folder, out):
    """The video and its first frame, from the frames kept in the cache."""
    frames = [Image.open(os.path.join(folder, name)).convert("RGB") for name in sorted(os.listdir(folder))
              if name.endswith(".png") and not name.startswith(".")]
    os.makedirs(out, exist_ok=True)
    video = os.path.join(out, "forest-biomass-change.mp4")
    still = os.path.join(out, "forest-biomass-change.webp")
    write_video(video, frames)
    frames[0].save(still, quality=80, method=6)
    print(f"{len(frames)} frames, {len(frames) / FPS:.0f} s")
    for path in (video, still):
        print(f"{os.path.basename(path)}: {os.path.getsize(path) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
