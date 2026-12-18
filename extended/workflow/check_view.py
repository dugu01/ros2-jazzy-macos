"""Check for both Scout's blue chassis and the cyan lidar returns in RViz."""
from pathlib import Path
import sys

from matplotlib.image import imread


def verify(path):
    image = imread(path)
    red, green, blue = (image[:, :, i] for i in range(3))
    body = (red < 0.16) & (blue > 0.45) & (green < 0.5 * blue)
    wall = (red < 0.45) & (green > 0.7) & (blue > 0.6) & (green > blue)
    if body.sum() < 100 or wall.sum() < 100:
        raise RuntimeError(f'Missing Scout or scan in RViz: {body.sum()} blue, {wall.sum()} cyan')
    # A cyan marker on the robot alone is insufficient. Expect a long wall.
    ys, xs = wall.nonzero()
    if max((xs.max() - xs.min()) / red.shape[1], (ys.max() - ys.min()) / red.shape[0]) < 0.25:
        raise RuntimeError('The wall does not span the expected portion of the view')
    print(f'Scout view passed with {body.sum()} blue and {wall.sum()} cyan pixels')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
