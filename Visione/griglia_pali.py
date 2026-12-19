"""Griglia dei pali nelle zone interne dei filari, in metri."""
import numpy as np


def fit_grid(samples):
    if len(samples) < 9 or len({i for i, _ in samples}) < 3:
        return None
    rows, y = np.array(samples).T
    # Stima il passo che allinea meglio le osservazioni modulo un interasse.
    steps = np.linspace(4.6, 5., 401)
    phases = np.exp(2j*np.pi*y[:,None]/steps).mean(axis=0)
    k = np.argmax(abs(phases))
    if abs(phases[k]) < .7:
        return None
    phase = np.angle(phases[k])*steps[k]/(2*np.pi)
    col = np.rint((y-phase)/steps[k])
    design = np.column_stack((np.ones(len(y)), rows, col))
    keep = np.ones(len(y), dtype=bool)
    # La pendenza trasversale consente piccoli disallineamenti tra le file.
    for _ in range(3):
        if len(set(rows[keep])) < 3 or len(set(col[keep])) < 4 or keep.sum() < 9:
            return None
        fit, _, rank, _ = np.linalg.lstsq(design[keep], y[keep], rcond=None)
        if rank < 3:
            return None
        keep = abs(y-design@fit) <= .4
    if not 4.59 <= fit[2] <= 5.01 or abs(fit[1]) > .5:
        return None
    return fit


def grid(view, layers, margin=7.):
    basis = np.array(view["basis"])
    samples, paths = [], {}
    for row in sorted({i for k,i,_ in view["layers"] if k=="filari"}):
        lines = [np.array(line) @ basis for k,i,line in view["layers"] if k=="filari" and i==row]
        tips = [np.array(p[0]) @ basis for k,i,p in layers if k=="testate" and i==row]
        if len(tips) != 2:
            continue
        low, high = sorted(p[1] for p in tips)
        low, high = low+margin, high-margin
        candidates = [np.array(p[0]) @ basis for k,i,p in layers if k=="pali" and i==row]
        inside = [p for p in candidates if low <= p[1] <= high]
        samples.extend((row,p[1]) for p in inside)
        paths[row] = lines, low, high, inside
    fit = fit_grid(samples)
    if fit is None:
        return None, []
    phase, slope, step = fit
    points = []
    for row,(lines,low,high,inside) in paths.items():
        start = phase+slope*row
        for col in range(int(np.ceil((low-start)/step)), int(np.floor((high-start)/step))+1):
            y = start+col*step
            line = next((a for a in lines if a[0,1] <= y <= a[-1,1]), None)
            if line is None:
                continue
            point = np.array([np.interp(y,line[:,1],line[:,0]),y])
            error = min((np.linalg.norm(point-p) for p in inside), default=np.inf)
            points.append((row,col,(point @ basis.T).tolist(),float(error) if error <= .4 else None))
    return float(step), points
