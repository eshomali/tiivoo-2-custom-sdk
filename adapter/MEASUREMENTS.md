# Rechecking the Key board measurements

The [switch map](CONTACTS.md) is a prediction. The calculation below tests its **geometry** independently of the pictured speaker. It needs no hardware. The [source record](WIRING.md#how-to-identify-the-right-evidence) identifies the exact PDF.

## Fast orientation check

Open [page 2 of the internal photos](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf#page=2). Keep the printed page upright. On the lower view, find the group of six round solder positions on the right between the two slots. For each column, divide the distance from the upper joint to the middle joint by the distance from upper to lower. The fractions are approximately 0.42 and 0.45. Compare with 2.8 / 6.5 ≈ 0.43 for the reference switches. Because the rear view is upside down, the **shorter gap lies toward the feet** when viewed from the front.

## Checking actual size

The rear-facing board rests at an angle. Measuring it directly against the flat ruler distorts the spacing. Instead, align it to the front-facing board with a projective transform, then map the front view to the ruler. Two separate fits keep the candidate switch dimensions out of the calibration.

Coordinates below are approximate manual picks on a page rendered 9,000 pixels tall at its original aspect ratio, measured right and down from the top left. The front coordinates use a local origin of (2574, 1944) and the rear coordinates (2754, 5148). Each source photograph is only 1,039 × 779 pixels. The larger rendering makes the coordinates easier to compare, with no additional source detail.

The first ten pairs are corresponding holes and edge notches, followed by four points on the perimeter. The origin for the ruler is estimated where the axes meet, allowing for the bevel. The first six scale points follow 10 mm steps to the right, then four more follow 10 mm steps upward. The following optional Python calculation uses NumPy in a separate analysis environment. Studio has no dependency on it.

```python
import numpy as np


def project(src, dst, positions):
    rows, values = [], []
    for (x, y), (u, v) in zip(src, dst, strict=True):
        rows += [[x, y, 1, 0, 0, 0, -x * u, -y * u], [0, 0, 0, x, y, 1, -x * v, -y * v]]
        values += [u, v]
    weights = np.linalg.lstsq(rows, values, rcond=None)[0]
    matrix = np.append(weights, 1).reshape(3, 3)
    points = np.c_[positions, np.ones(len(positions))] @ matrix.T
    return points[:, :2] / points[:, 2:]


# Corresponding positions in each local view, rear first.
matches = [
    ((1153, 494), (1124, 325)),
    ((758, 108), (831, 597)),
    ((777, 457), (815, 351)),
    ((294, 745), (405, 182)),
    ((979, 705), (949, 197)),
    ((731, 182), (798, 541)),
    ((191, 525), (307, 317)),
    ((1214, 365), (1187, 402)),
    ((367, 98), (478, 615)),
    ((94, 446), (225, 377)),
    ((61, 704), (207, 207)),
    ((1250, 644), (1176, 233)),
    ((160, 109), (298, 616)),
    ((1090, 60), (1128, 634)),
]
rear, front = zip(*matches, strict=True)
scale = [
    [160, 641],
    [357, 642],
    [552, 643],
    [746, 644],
    [937, 645],
    [1127, 646],
    [172, 480],
    [184, 333],
    [196, 197],
    [208, 72],
]
mm = [[x, 0] for x in range(0, 51, 10)] + [[0, y] for y in range(10, 41, 10)]
# Rear photo as printed. First inner, then outer. Top to bottom in each.
joints = [[890, 203], [890, 261], [895, 340], [1107, 185], [1111, 248], [1117, 325]]
p = project(scale, mm, project(rear, front, joints))
for label, pairs in [
    ("Across", [(0, 3), (1, 4), (2, 5)]),
    ("Short", [(0, 1), (3, 4)]),
    ("Long", [(1, 2), (4, 5)]),
]:
    print(label, [float(round(np.linalg.norm(p[i] - p[j]), 1)) for i, j in pairs])
# Back switch body edges and center of the two visible feet, from front.
b = project(scale, mm, [[592, 440], [674, 440], [603, 511], [659, 511]])
print("Back", [float(round(np.linalg.norm(b[i] - b[i + 1]), 1)) for i in (0, 2)])


# Check whether a single picked point controls the orientation.
def omit(points, i):
    return points[:i] + points[i + 1 :]


for i in range(len(matches)):
    q = project(omit(rear, i), omit(front, i), joints)
    for j in range(len(scale)):
        r = project(omit(scale, j), omit(mm, j), q)
        for k in (0, 3):
            short, long = np.linalg.norm(np.diff(r[k : k + 3], axis=0), axis=1)
            assert short < long, (i, j, k)
print("Orientation checks", len(matches) * len(scale))
```

Expected estimates in millimeters

```text
Across [10.3, 10.5, 10.5]
Short [2.7, 2.9]
Long [3.7, 3.6]
Back [4.5, 3.0]
Orientation checks 140
```

Omitting each combination of one board landmark and one ruler point left the shorter interval on the same side in both columns for all 140 fits. All fits depend on the same two photographs and six joint positions. The board and ruler sit at slightly different heights. The estimated landmarks, perspective, solder shape and source resolution limit precision. These figures cannot select between closely related switches, validate electrical connections or define a manufacturing footprint.
