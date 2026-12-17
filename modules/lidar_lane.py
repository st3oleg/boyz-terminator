"""Stima locale dei filari. Stessi criteri di static/telemetro.html, qualità minima 0."""
from math import atan, cos, degrees, floor, hypot, radians, sin, sqrt
from typing import NamedTuple


class Side(NamedTuple):
    points: list
    span: float
    x: float
    y: float
    xy: float
    yy: float


def fit_side(points, sign):
    # Arrotondamento come Math.round. Un solo voto per fascia longitudinale.
    cells = {(floor(y/.4+.5), floor(x/.1+.5)): (x, y) for x, y in points
             if .45 <= x*sign <= 2.65 and abs(y) <= 6}
    pts = sorted(cells.values(), key=lambda p: p[1])
    stride = max(1, (len(pts)+23)//24)
    best, best_score = [], 0
    for i in range(0, len(pts), stride):
        x, y = pts[i]
        for j in range(len(pts)-1, i, -stride):
            u, v = pts[j]
            if v-y < 2:
                break
            slope = (u-x)/(v-y)
            intercept = x-slope*y
            if abs(slope) > .47 or not .55 <= sign*intercept <= 2.55:
                continue
            bins = {}
            for px, py in pts:
                err = abs(px-slope*py-intercept)
                key = floor(py/.4+.5)
                if err < .15 and (key not in bins or bins[key][0] > err):
                    bins[key] = (err, px, py)
            group = list(bins.values())
            if len(group) < 3 or group[0][2] > 1 or group[-1][2] < -1:
                continue
            score = 0
            for err, _, _ in group:
                score = score+1-2*err
            if score > best_score:
                best, best_score = group, score
    if not best or best[-1][2]-best[0][2] < 2:
        return None
    x = sum(p[1] for p in best)/len(best)
    y = sum(p[2] for p in best)/len(best)
    xy = sum((px-x)*(py-y) for _, px, py in best)
    yy = sum((py-y)**2 for _, _, py in best)
    return Side(best, best[-1][2]-best[0][2], x, y, xy, yy)


def estimate_lane(scan):
    if scan.get("error"):
        return {"error": scan["error"]}
    if scan["age_ms"] is None or scan["age_ms"] > 150 or not scan["rays"]:
        return {"error": "Scansione assente o scaduta"}
    points = [(mm/1000*sin(radians(a)), mm/1000*cos(radians(a)))
              for a, mm, quality, age in scan["points"] if quality >= 0 and 0 <= age <= 150]
    left, right = fit_side(points, -1), fit_side(points, 1)
    if not left and not right:
        return {"error": "Filari insufficienti"}
    if not left or not right:
        return {"error": "Filare SX incerto" if not left else "Filare DX incerto"}
    if abs(degrees(atan(left.xy/left.yy)-atan(right.xy/right.yy))) > 7:
        return {"error": "Filari divergenti"}
    slope = (left.xy+right.xy)/(left.yy+right.yy)
    norm = hypot(1, slope)
    sx = (slope*left.y-left.x)/norm
    dx = (right.x-slope*right.y)/norm
    if not 2.2 <= sx+dx <= 3.8 or min(sx, dx) < .5:
        return {"error": "Geometria fuori intervallo"}

    def residual(side):
        total = sum(((x-side.x)-slope*(y-side.y))**2 for _, x, y in side.points)
        return sqrt(total/len(side.points))/norm

    noise = max(residual(left), residual(right))
    if noise > .11:
        return {"error": "Punti troppo dispersi"}
    good = noise < .07 and all(len(s.points) >= 5 and s.span >= 3 for s in (left, right))

    def extent(side):
        along = [(y+slope*x)/norm for _, x, y in side.points]
        return min(along), max(along)

    return dict(left=sx, right=dx, width=sx+dx, offset=(sx-dx)/2,
                spans=(extent(left), extent(right)),
                angle=-degrees(atan(slope)), quality="buono" if good else "limitato")
