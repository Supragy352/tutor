"""Reference solution for the NumPy from scratch course."""
import sys

import numpy as np


def fmt(x):
    s = f"{float(x):.4f}"
    return "0.0000" if s == "-0.0000" else s


def fmts(xs):
    return " ".join(fmt(x) for x in xs)


def fmt_shape(shape):
    if not shape:
        return "scalar"
    return "x".join(str(d) for d in shape)


def print_array(arr):
    if arr.ndim == 0:
        print(fmt(arr.item()))
    elif arr.size == 0:
        print("empty")
    elif arr.ndim == 1:
        print(fmts(arr))
    elif arr.ndim == 2:
        for row in arr:
            print(fmts(row))
    else:
        raise ValueError(f"unsupported ndim: {arr.ndim}")


def split_blocks(text):
    blocks = []
    cur = []
    for line in text.splitlines():
        if line.strip() == "---":
            blocks.append("\n".join(cur))
            cur = []
        elif line.strip():
            cur.append(line)
    if cur or not blocks:
        blocks.append("\n".join(cur))
    return blocks


def parse_vec(text):
    toks = text.split()
    return np.array([float(t) for t in toks], dtype=np.float64)


def parse_matrix(text):
    rows = [[float(t) for t in line.split()] for line in text.splitlines() if line.strip()]
    return np.array(rows, dtype=np.float64)


# ---------- stage 1: arrays, dtypes, and memory layout ----------

DTYPES = {
    "int32": np.int32,
    "int64": np.int64,
    "float32": np.float32,
    "float64": np.float64,
}


def cmd_inspect(args):
    dt = DTYPES[args[0]]
    toks = sys.stdin.read().split()
    if np.issubdtype(dt, np.integer):
        arr = np.array([int(t) for t in toks], dtype=dt)
    else:
        arr = np.array([float(t) for t in toks], dtype=dt)
    print(f"dtype={arr.dtype} size={arr.size} itemsize={arr.itemsize} nbytes={arr.nbytes}")
    if arr.size == 0:
        print("empty")
    elif np.issubdtype(dt, np.integer):
        print(" ".join(str(int(x)) for x in arr))
    else:
        print(fmts(arr))


# ---------- stage 2: array builders, shape, and ndim ----------

def cmd_create(args):
    kind = args[0]
    if kind == "zeros":
        arr = np.zeros((int(args[1]), int(args[2])), dtype=np.float64)
    elif kind == "ones":
        arr = np.ones((int(args[1]), int(args[2])), dtype=np.float64)
    elif kind == "full":
        arr = np.full((int(args[1]), int(args[2])), float(args[3]), dtype=np.float64)
    elif kind == "arange":
        arr = np.arange(float(args[1]), float(args[2]), float(args[3]), dtype=np.float64)
    elif kind == "linspace":
        arr = np.linspace(float(args[1]), float(args[2]), int(args[3]), dtype=np.float64)
    elif kind == "eye":
        arr = np.eye(int(args[1]), dtype=np.float64)
    else:
        raise ValueError(f"unknown create kind: {kind}")
    print(f"ndim={arr.ndim} shape={fmt_shape(arr.shape)} size={arr.size}")
    print_array(arr)


# ---------- stage 3: 1D and 2D indexing and slicing ----------

def parse_index_spec(spec):
    if ":" not in spec:
        return int(spec)
    parts = [int(p) if p != "" else None for p in spec.split(":")]
    return slice(*parts)


def cmd_slice(args):
    mat = parse_matrix(sys.stdin.read())
    res = mat[parse_index_spec(args[0]), parse_index_spec(args[1])]
    print(f"ndim={res.ndim} shape={fmt_shape(res.shape)}")
    print_array(res)


# ---------- stage 4: fancy indexing and gathering ----------

def cmd_gather(args):
    mode = args[0]
    blocks = split_blocks(sys.stdin.read())
    mat = parse_matrix(blocks[0])
    if mode == "rows":
        idx = np.array([int(t) for t in blocks[1].split()], dtype=np.int64)
        print_array(mat[idx])
    elif mode == "cols":
        idx = np.array([int(t) for t in blocks[1].split()], dtype=np.int64)
        print_array(mat[:, idx])
    elif mode == "pairs":
        lines = [line for line in blocks[1].splitlines() if line.strip()]
        rows = np.array([int(t) for t in lines[0].split()], dtype=np.int64)
        cols = np.array([int(t) for t in lines[1].split()], dtype=np.int64)
        print(fmts(mat[rows, cols]))
    else:
        raise ValueError(f"unknown gather mode: {mode}")


# ---------- stage 5: boolean masks and conditional filtering ----------

def cmd_mask(args):
    lo, hi = float(args[0]), float(args[1])
    mat = parse_matrix(sys.stdin.read())
    m = (mat >= lo) & (mat <= hi)
    count = int(m.sum())
    any_s = "true" if np.any(m) else "false"
    all_s = "true" if np.all(m) else "false"
    print(f"count={count} any={any_s} all={all_s}")
    print(fmts(mat[m]) if count > 0 else "empty")
    out = mat.copy()
    out[~m] = 0.0
    print_array(out)


# ---------- stage 6: vectorised arithmetic and ufuncs ----------

def cmd_ufunc(args):
    op = args[0]
    mat = parse_matrix(sys.stdin.read())
    if op == "relu":
        res = np.maximum(mat, 0.0)
    elif op == "sigmoid":
        res = 1.0 / (1.0 + np.exp(-mat))
    elif op == "tanh":
        res = np.tanh(mat)
    elif op == "clip":
        res = np.clip(mat, float(args[1]), float(args[2]))
    elif op == "poly":
        c0, c1, c2 = float(args[1]), float(args[2]), float(args[3])
        res = c0 + c1 * mat + c2 * (mat ** 2)
    else:
        raise ValueError(f"unknown ufunc op: {op}")
    print_array(res)


# ---------- stage 7: broadcasting rules ----------

def cmd_broadcast(args):
    op = args[0]
    blocks = split_blocks(sys.stdin.read())
    if op == "add-row":
        a = parse_matrix(blocks[0])
        v = parse_vec(blocks[1])
        print_array(a + v)
    elif op == "scale-col":
        a = parse_matrix(blocks[0])
        v = parse_vec(blocks[1])
        print_array(a * v[:, None])
    elif op == "outer-diff":
        a = parse_vec(blocks[0])
        b = parse_vec(blocks[1])
        print_array(a[:, None] - b[None, :])
    elif op == "grid-eval":
        x = parse_vec(blocks[0])
        y = parse_vec(blocks[1])
        print_array(x[:, None] ** 2 + y[None, :] ** 2)
    else:
        raise ValueError(f"unknown broadcast op: {op}")


# ---------- stage 8: reductions and the axis parameter ----------

REDUCE_OPS = {
    "sum": np.sum,
    "mean": np.mean,
    "std": np.std,
    "min": np.min,
    "max": np.max,
}


def cmd_reduce(args):
    op = REDUCE_OPS[args[0]]
    axis = None if args[1] == "all" else int(args[1])
    mat = parse_matrix(sys.stdin.read())
    res = op(mat, axis=axis)
    if axis is None:
        print(fmt(res))
    else:
        print(fmts(res))


# ---------- stage 9: keepdims, normalization, softmax, and pairwise distances ----------

def cmd_normalize(args):
    mode = args[0]
    raw = sys.stdin.read()
    if mode == "zscore":
        x = parse_matrix(raw)
        mu = x.mean(axis=0, keepdims=True)
        sd = x.std(axis=0, keepdims=True)
        out = np.zeros_like(x)
        nonzero = sd[0] > 0.0
        out[:, nonzero] = (x[:, nonzero] - mu[:, nonzero]) / sd[:, nonzero]
        print_array(out)
    elif mode == "minmax":
        x = parse_matrix(raw)
        lo = x.min(axis=0, keepdims=True)
        hi = x.max(axis=0, keepdims=True)
        span = hi - lo
        out = np.zeros_like(x)
        nonzero = span[0] > 0.0
        out[:, nonzero] = (x[:, nonzero] - lo[:, nonzero]) / span[:, nonzero]
        print_array(out)
    elif mode == "softmax":
        x = parse_matrix(raw)
        shifted = x - x.max(axis=1, keepdims=True)
        ex = np.exp(shifted)
        print_array(ex / ex.sum(axis=1, keepdims=True))
    elif mode == "pairwise-dist":
        blocks = split_blocks(raw)
        x = parse_matrix(blocks[0])
        y = parse_matrix(blocks[1])
        d = np.sqrt(((x[:, None, :] - y[None, :, :]) ** 2).sum(axis=2))
        print_array(d)
    else:
        raise ValueError(f"unknown normalize mode: {mode}")


# ---------- stage 10: reshaping, flattening, and transposing ----------

def cmd_shape(args):
    op = args[0]
    raw = sys.stdin.read()
    if op == "reshape":
        r, c = int(args[1]), int(args[2])
        res = parse_vec(raw).reshape(r, c)
        print(f"shape={fmt_shape(res.shape)}")
        print_array(res)
    elif op == "transpose":
        res = parse_matrix(raw).T
        print(f"shape={fmt_shape(res.shape)}")
        print_array(res)
    elif op == "flatten":
        res = parse_matrix(raw).ravel()
        print(f"shape={fmt_shape(res.shape)}")
        print_array(res)
    elif op == "swap":
        b, r, c = int(args[1]), int(args[2]), int(args[3])
        res = parse_vec(raw).reshape(b, r, c).swapaxes(1, 2)
        print(f"shape={fmt_shape(res.shape)}")
        for i, mat in enumerate(res):
            if i > 0:
                print("---")
            print_array(mat)
    else:
        raise ValueError(f"unknown shape op: {op}")


# ---------- stage 11: stacking, concatenating, and splitting ----------

def cmd_combine(args):
    op = args[0]
    raw = sys.stdin.read()
    if op == "vstack":
        mats = [parse_matrix(b) for b in split_blocks(raw)]
        res = np.vstack(mats)
        print(f"shape={fmt_shape(res.shape)}")
        print_array(res)
    elif op == "hstack":
        mats = [parse_matrix(b) for b in split_blocks(raw)]
        res = np.hstack(mats)
        print(f"shape={fmt_shape(res.shape)}")
        print_array(res)
    elif op == "add-bias":
        x = parse_matrix(raw)
        res = np.hstack([np.ones((x.shape[0], 1), dtype=np.float64), x])
        print(f"shape={fmt_shape(res.shape)}")
        print_array(res)
    elif op == "split":
        k = int(args[1])
        v = parse_vec(raw)
        for chunk in np.array_split(v, k):
            print(fmts(chunk) if chunk.size else "empty")
    else:
        raise ValueError(f"unknown combine op: {op}")


# ---------- stage 12: sorting, argsort, argmax, and ranking ----------

def cmd_order(args):
    op = args[0]
    raw = sys.stdin.read()
    if op == "argmax":
        axis = int(args[1])
        idx = np.argmax(parse_matrix(raw), axis=axis)
        print(" ".join(str(int(i)) for i in idx))
    elif op == "sort-by":
        col = int(args[1])
        mat = parse_matrix(raw)
        idx = np.argsort(mat[:, col], kind="stable")
        print_array(mat[idx])
    elif op == "topk":
        k = int(args[1])
        v = parse_vec(raw)
        idx = np.argsort(-v, kind="stable")[:k]
        print(" ".join(str(int(i)) for i in idx))
    elif op == "rank":
        v = parse_vec(raw)
        order = np.argsort(v, kind="stable")
        ranks = np.empty(v.size, dtype=np.int64)
        ranks[order] = np.arange(v.size)
        print(" ".join(str(int(r)) for r in ranks))
    else:
        raise ValueError(f"unknown order op: {op}")


# ---------- stage 13: conditional selection with where and select ----------

def cmd_select(args):
    op = args[0]
    raw = sys.stdin.read()
    if op == "leaky-relu":
        alpha = float(args[1])
        mat = parse_matrix(raw)
        print_array(np.where(mat >= 0.0, mat, alpha * mat))
    elif op == "huber":
        delta = float(args[1])
        d = parse_vec(raw)
        ad = np.abs(d)
        res = np.where(ad <= delta, 0.5 * (d ** 2), delta * (ad - 0.5 * delta))
        print(fmts(res))
    elif op == "bucket":
        t1, t2 = float(args[1]), float(args[2])
        x = parse_vec(raw)
        out = np.select([x < t1, x > t2], [-1, 1], default=0)
        print(" ".join(str(int(v)) for v in out))
    elif op == "nonzero":
        mat = parse_matrix(raw)
        rs, cs = np.nonzero(mat)
        if rs.size == 0:
            print("none")
        else:
            for r, c in zip(rs, cs):
                print(f"{int(r)} {int(c)}")
    else:
        raise ValueError(f"unknown select op: {op}")


# ---------- stage 14: dot products, matrix multiplication, and affine layers ----------

def cmd_matmul(args):
    op = args[0]
    blocks = split_blocks(sys.stdin.read())
    if op == "dot":
        a = parse_vec(blocks[0])
        b = parse_vec(blocks[1])
        print(fmt(np.dot(a, b)))
    elif op == "mm":
        a = parse_matrix(blocks[0])
        b = parse_matrix(blocks[1])
        c = a @ b
        print(f"shape={fmt_shape(c.shape)}")
        print_array(c)
    elif op == "affine":
        x = parse_matrix(blocks[0])
        w = parse_matrix(blocks[1])
        b = parse_vec(blocks[2])
        print_array(x @ w.T + b)
    elif op == "quad":
        a = parse_matrix(blocks[0])
        x = parse_matrix(blocks[1])
        print(fmts(((x @ a) * x).sum(axis=1)))
    else:
        raise ValueError(f"unknown matmul op: {op}")


# ---------- stage 15: norms, cosine similarity, and linear systems ----------

def cmd_linalg(args):
    op = args[0]
    raw = sys.stdin.read()
    if op == "norms":
        x = parse_matrix(raw)
        print(fmt(np.linalg.norm(x)))
        print(fmts(np.linalg.norm(x, axis=1)))
        print(fmts(np.linalg.norm(x, ord=1, axis=0)))
    elif op == "cosine":
        blocks = split_blocks(raw)
        a = parse_matrix(blocks[0])
        b = parse_matrix(blocks[1])
        an = a / np.linalg.norm(a, axis=1, keepdims=True)
        bn = b / np.linalg.norm(b, axis=1, keepdims=True)
        print_array(an @ bn.T)
    elif op == "solve":
        blocks = split_blocks(raw)
        a = parse_matrix(blocks[0])
        b = parse_vec(blocks[1])
        print(f"det={fmt(np.linalg.det(a))}")
        print(fmts(np.linalg.solve(a, b)))
    else:
        raise ValueError(f"unknown linalg op: {op}")


# ---------- stage 16: ordinary least squares regression ----------

def cmd_lstsq(_args):
    data = parse_matrix(sys.stdin.read())
    x, y = data[:, :-1], data[:, -1]
    a = np.hstack([np.ones((x.shape[0], 1), dtype=np.float64), x])
    w, *_ = np.linalg.lstsq(a, y, rcond=None)
    pred = a @ w
    ss_res = float(np.sum((y - pred) ** 2))
    mse = ss_res / y.size
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - ss_res / ss_tot
    print(f"weights={fmts(w)}")
    print(f"mse={fmt(mse)} r2={fmt(r2)}")


# ---------- stage 17: seeded randomness with default_rng ----------

def cmd_rng(args):
    mode = args[0]
    rng = np.random.default_rng(int(args[1]))
    if mode == "uniform":
        n, lo, hi = int(args[2]), float(args[3]), float(args[4])
        print(fmts(rng.uniform(lo, hi, size=n)))
    elif mode == "normal":
        n, mu, sd = int(args[2]), float(args[3]), float(args[4])
        print(fmts(rng.normal(mu, sd, size=n)))
    elif mode == "integers":
        n, lo, hi = int(args[2]), int(args[3]), int(args[4])
        print(" ".join(str(int(v)) for v in rng.integers(lo, hi, size=n)))
    elif mode == "shuffle":
        n = int(args[2])
        print(" ".join(str(int(v)) for v in rng.permutation(n)))
    elif mode == "sample":
        n, k = int(args[2]), int(args[3])
        print(" ".join(str(int(v)) for v in rng.choice(n, size=k, replace=False)))
    else:
        raise ValueError(f"unknown rng mode: {mode}")


# ---------- stage 18: sliding windows, cumulative sums, and 1D convolution ----------

def cmd_sliding(args):
    op = args[0]
    raw = sys.stdin.read()
    if op == "cumsum":
        print(fmts(np.cumsum(parse_vec(raw))))
    elif op == "sma":
        w = int(args[1])
        win = np.lib.stride_tricks.sliding_window_view(parse_vec(raw), w)
        print(fmts(win.mean(axis=1)))
    elif op == "rolling-max":
        w = int(args[1])
        win = np.lib.stride_tricks.sliding_window_view(parse_vec(raw), w)
        print(fmts(win.max(axis=1)))
    elif op == "conv":
        lines = [line for line in raw.splitlines() if line.strip()]
        x = parse_vec(lines[0])
        k = parse_vec(lines[1])
        print(fmts(np.convolve(x, k, mode="valid")))
    else:
        raise ValueError(f"unknown sliding op: {op}")


# ---------- stage 19: mini-batch gradient descent for linear regression ----------

def cmd_linreg(args):
    lr = float(args[0])
    epochs = int(args[1])
    batch_size = int(args[2])
    seed = int(args[3])
    data = parse_matrix(sys.stdin.read())
    x, y = data[:, :-1], data[:, -1]
    n, d = x.shape
    w = np.zeros(d, dtype=np.float64)
    b = 0.0
    rng = np.random.default_rng(seed)
    for _ in range(epochs):
        perm = rng.permutation(n)
        for start in range(0, n, batch_size):
            idx = perm[start:start + batch_size]
            xb, yb = x[idx], y[idx]
            m = xb.shape[0]
            err = xb @ w + b - yb
            w = w - lr * (2.0 / m) * (xb.T @ err)
            b = b - lr * (2.0 / m) * float(err.sum())
    loss = float(np.mean((x @ w + b - y) ** 2))
    print(f"weights={fmts(w)} bias={fmt(b)}")
    print(f"loss={fmt(loss)}")


# ---------- stage 20: capstone — vectorised k-means clustering ----------

def cmd_kmeans(args):
    k = int(args[0])
    max_iters = int(args[1])
    seed = int(args[2])
    x = parse_matrix(sys.stdin.read())
    rng = np.random.default_rng(seed)
    centroids = x[rng.choice(x.shape[0], size=k, replace=False)].copy()
    labels = None
    iters = 0
    for step in range(1, max_iters + 1):
        d2 = ((x[:, None, :] - centroids[None, :, :]) ** 2).sum(axis=2)
        new_labels = d2.argmin(axis=1)
        iters = step
        if labels is not None and np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for c in range(k):
            mask = labels == c
            if np.any(mask):
                centroids[c] = x[mask].mean(axis=0)
    d2 = ((x[:, None, :] - centroids[None, :, :]) ** 2).sum(axis=2)
    labels = d2.argmin(axis=1)
    inertia = float(((x - centroids[labels]) ** 2).sum())
    print(f"iters={iters} inertia={fmt(inertia)}")
    print("labels=" + " ".join(str(int(v)) for v in labels))
    print_array(centroids)


COMMANDS = {
    "inspect": cmd_inspect,
    "create": cmd_create,
    "slice": cmd_slice,
    "gather": cmd_gather,
    "mask": cmd_mask,
    "ufunc": cmd_ufunc,
    "broadcast": cmd_broadcast,
    "reduce": cmd_reduce,
    "normalize": cmd_normalize,
    "shape": cmd_shape,
    "combine": cmd_combine,
    "order": cmd_order,
    "select": cmd_select,
    "matmul": cmd_matmul,
    "linalg": cmd_linalg,
    "lstsq": cmd_lstsq,
    "rng": cmd_rng,
    "sliding": cmd_sliding,
    "linreg": cmd_linreg,
    "kmeans": cmd_kmeans,
}


if __name__ == "__main__":
    COMMANDS[sys.argv[1]](sys.argv[2:])
