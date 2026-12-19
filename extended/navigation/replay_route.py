"""Render the logged Gazebo chassis poses as a measured, top-down MP4 replay."""
from bisect import bisect_left
import json
import math
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

DARK = '#132f40'
TEAL = '#00736d'
MUTED = '#546b7a'
ORANGE = '#c57413'
FPS = 25
SCALE = 304


def pixel(x, y):
    return 214 + x * SCALE, 543 - y * SCALE


def font(size, bold=False):
    file = 'Arial Bold.ttf' if bold else 'Arial.ttf'
    return ImageFont.truetype('/System/Library/Fonts/Supplemental/' + file, size)


def render(folder):
    result = json.loads((folder / 'result.json').read_text())
    data = json.loads((folder / 'trajectory.json').read_text())
    actual = data['actual']
    times = [p[3] for p in actual]
    duration = result['elapsed_sim_s']
    start = times[-1] - duration
    goal = data['goal']
    points = [pixel(*p[:2]) for p in actual]
    canvas = Image.new('RGB', (1280, 720), '#f3f7f8')
    d = ImageDraw.Draw(canvas)
    heading, label, small, number = font(34, True), font(19, True), font(17), font(36, True)
    d.text((48, 28), 'Scout   /   Autonomous navigation', font=heading, fill=DARK)
    d.text((49, 75), 'Gazebo Harmonic ground truth    •    ROS 2 Jazzy    /    Nav2',
           font=small, fill=MUTED)
    d.rounded_rectangle((44, 118, 894, 669), radius=15, fill='white')
    for i in range(-1, 5):
        x, _ = pixel(i / 2, 0)
        d.line((x, 119, x, 668), fill='#e0e8ec')
    for i in range(3):
        _, y = pixel(0, i / 2)
        d.line((45, y, 893, y), fill='#e0e8ec')
    d.rectangle((pixel(1.95, 1.39), pixel(2.05, -.405)), fill='#93a5b0')
    d.text((788, 574), 'Wall', font=small, anchor='rt', fill=MUTED)
    if 'box' in result:
        x, y, w, h = result['box']
        d.rectangle((pixel(x - w / 2, y + h / 2), pixel(x + w / 2, y - h / 2)),
                    fill='#a33e25')
        d.text(pixel(x, y - .14), 'Barrier', font=small, anchor='mt', fill='#a33e25')
    path = [pixel(*p) for p in data['first_plan']]
    for a, b in zip(path[::2], path[1::2]):
        d.line((a, b), width=4, fill=ORANGE)
    for x, y, name in [(0, 0, 'A   Start'), (*goal[:2], 'B   Goal')]:
        u, v = pixel(x, y)
        d.ellipse((u - 12, v - 12, u + 12, v + 12), outline=DARK, width=3)
        d.text((u, v + 103), name, font=label, fill=DARK, anchor='mt')
    d.line((636, 632, 788, 632), fill=DARK, width=3)
    d.text((712, 623), '0.5 m', font=small, anchor='mb', fill=MUTED)
    d.text((938, 40), 'MEASURED REPLAY', font=label, fill=TEAL)
    for y, color, title in [(530, ORANGE, 'Initial NavFn plan'), (570, TEAL, 'Chassis track')]:
        d.line((942, y, 980, y), fill=color, width=5)
        d.text((995, y), title, font=small, fill=DARK, anchor='lm')
    d.text((940, 644), 'Top view   /   simulated time', font=small, fill=MUTED)
    ffmpeg = Path(sys.executable).parent / 'ffmpeg'
    cmd = [str(ffmpeg), '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', '1280x720', '-r', str(FPS), '-i', '-', '-an', '-c:v', 'libx264',
           '-preset', 'veryfast', '-crf', '17', '-threads', '2', '-pix_fmt', 'yuv420p',
           '-movflags', '+faststart', str(folder / 'replay.mp4')]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for i in range(math.ceil((duration + 1.5) * FPS)):
            elapsed = min(duration, i / FPS)
            index = min(bisect_left(times, start + elapsed), len(actual) - 1)
            x, y, yaw, _ = actual[index]
            frame = canvas.copy()
            draw = ImageDraw.Draw(frame)
            draw.line(points[:index + 1], fill=TEAL, width=6, joint='curve')
            c, s = math.cos(yaw), math.sin(yaw)

            def local(dx, dy):
                return pixel(x + c * dx - s * dy, y + s * dx + c * dy)

            def rectangle(x0, y0, x1, y1, color):
                draw.polygon([local(x0, y0), local(x1, y0), local(x1, y1), local(x0, y1)],
                             fill=color)

            # SDF chassis center sits 6 cm behind the wheel axle.
            rectangle(-.27, -.15, .15, .15, '#165783')
            for side in [-.18, .18]:
                rectangle(-.10, side - .025, .10, side + .025, DARK)
            draw.polygon([local(-.065, .066), local(.091, 0), local(-.065, -.066),
                          local(-.026, 0)], fill='white')
            status = 'Navigating'
            if elapsed >= duration:
                status = 'Goal reached' if result['mode'] == 'arrive' else 'Goal canceled'
            elif elapsed > duration - 1.5:
                status = 'Checking stop'
            draw.text((938, 145), status, font=heading, fill=TEAL)
            for pos, key, value in [
                    (228, 'Distance to B', f'{math.dist((x, y), goal[:2]):.3f} m'),
                    (323, 'Heading', f'{math.degrees(yaw) + 0.0:.1f}°'),
                    (418, 'Elapsed', f'{elapsed:.1f} s')]:
                draw.text((940, pos), key, font=small, fill=MUTED)
                draw.text((938, pos + 24), value, font=number, fill=DARK)
            draw.line((50, 692, 1228, 692), width=5, fill='#d4dfe4')
            draw.line((50, 692, 50 + 1178 * elapsed / duration, 692), width=5, fill=TEAL)
            writer.stdin.write(frame.tobytes())
        writer.stdin.close()
        if writer.wait():
            raise RuntimeError('Video encoding failed')


if __name__ == '__main__':
    render(Path(sys.argv[1]))
