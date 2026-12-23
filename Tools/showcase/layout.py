"""The Showcase trail's shape, shared by the terrain generator and the scene script (plain Python, no engine).

Units are centimetres. 12 cells (6 along X, one on each side of the trail) stand on flat ground at Z 0; beyond them the
ground rises on both sides, so the forest closes the view. The trail's centre line and the cells' places are the same
formulas as in ANRShowcaseDirector (TrailY, CreateCells).
"""
import math

CELL = 1976.0                 # a cell's side: two navmesh tiles of 988 cm
COLUMNS = 6
TRAIL_HALF = 300.0            # from the trail's centre line to a cell's inner edge
SWING, WAVE = 300.0, 3000.0
HALF = 15000.0                # half the terrain's side
FLAT_X = 0.5 * COLUMNS * CELL + 700.0
FLAT_Y = SWING + TRAIL_HALF + CELL + 120.0


def trail_y(x):
    return SWING * math.sin(x / WAVE)


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def _hash(ix, iy):
    v = math.sin(ix * 127.1 + iy * 311.7) * 43758.5453
    return v - math.floor(v)


def noise(x, y):
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash(ix, iy), _hash(ix + 1, iy)
    c, d = _hash(ix, iy + 1), _hash(ix + 1, iy + 1)
    return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy


def height(x, y):
    """Ground height: 0 (and up to 3 cm below) where the cells and the trail are, hills on both sides."""
    small = -3.0 * noise(x / 90.0, y / 90.0)
    dy = max(0.0, abs(y - 0.0) - FLAT_Y)
    dx = max(0.0, abs(x) - FLAT_X)
    # The hills rise beside the trail; along the trail the ground only climbs a little, and the trail runs on.
    side = smooth(dy / 5200.0) * (1500.0 + 1300.0 * noise(x / 3600.0 + 7.0, y / 3600.0))
    ahead = smooth(dx / 7000.0) * 420.0
    rough = smooth((dy + 0.6 * dx * smooth((abs(y - trail_y(x)) - 150.0) / 500.0)) / 900.0)
    bumps = rough * (150.0 * noise(x / 640.0, y / 640.0 + 3.0) + 45.0 * noise(x / 210.0 + 9.0, y / 210.0) - 60.0)
    return small + side + ahead + bumps


def in_cell(x, y, margin=0.0):
    if abs(x) > 0.5 * COLUMNS * CELL + margin:
        return False
    column = min(COLUMNS - 1, max(0, int((x + 0.5 * COLUMNS * CELL) // CELL)))
    d = abs(y - trail_y((column - 0.5 * (COLUMNS - 1)) * CELL))
    return TRAIL_HALF - margin < d < TRAIL_HALF + CELL + margin
