"""`paper topics` — a visual map of the whole library.

TF-IDF -> SVD -> t-SNE gives every paper a position on a 2-D plane; k-means labels
the regions with the terms most over-represented in them. A paper whose nearest
neighbours nearly all sit in a different top-level folder is flagged as a possible
misfile. The result is one self-contained HTML file in the library root.
"""

import collections
import json
import os
import re

from . import report

MIN_DOCS = 12          # below this the layout is meaningless
MAX_PAIRWISE = 6000    # the misfile check is O(n^2); skip it on huge libraries

# Terms that look highly distinctive to TF-IDF but name a decade, a journal or a
# page of front matter. Finer clusters surface boilerplate the coarse ones averaged
# away, so this list is shared by both label passes. Deliberately absent: "science"
# and "nature" — those are real topic words here.
JUNK = re.compile(
    r"jstor|wiley|onlinelibrary|elsevier|springer|sciencedirect|"
    r"doi|http|www|\.org|\.com|downloaded|licen|copyright|reserved|permission|"
    r"archive|stable|preface|chapter|volume|issue|press|publish|author|university|"
    r"della|delle|degli|sono|come|essere|questo|nella|^pdf$|^page|"
    # citation debris: "wang et", "al 2025", bare years
    r"\bet\b|\bal \d{4}\b|^al\b|\b(?:19|20)\d\d\b|"
    # DOI fragments — the tokeniser splits "10.1073" into "10" and "1073"
    r"\b\d{3,}\b|"
    # venue names and front matter
    r"\bpnas\b|\bbiorxiv\b|\bmedrxiv\b|\bisbn\b|\bsi appendix\b|\bip address\b|"
    r"\bplos\b|a1{4,}|\bindicates acceptance\b|\b95 ci\b|\bcontents\b", re.I)
JUNKY = re.compile(
    r"\b(terms|org|library|conditions|com|range|content|dell|alla|edition)\b", re.I)


def template():
    from importlib.resources import files
    return files("paperlib.templates").joinpath("map_template.html").read_text(
        encoding="utf-8")


def _script_safe(dumped):
    """Hide `</` in something already JSON-encoded, so a paper's title, folder name
    or body text cannot close the <script> block it is embedded in. `\\/` is a legal
    escape in both JSON strings and JS string literals, so nothing changes on read.
    """
    return dumped.replace("</", "<\\/")


def _js_string(s):
    """A Python string escaped for pasting *between the quotes* of a JS literal."""
    return _script_safe(json.dumps(s, ensure_ascii=False)[1:-1])


def build(lib, con, verbose=True):
    import numpy as np
    import scipy.sparse as sp
    from sklearn.cluster import KMeans
    from sklearn.decomposition import TruncatedSVD
    from sklearn.manifold import TSNE
    from sklearn.preprocessing import normalize

    from . import similar

    if not similar.fit(lib, con):
        print("nothing indexed yet — run `paper index` first")
        return 1

    rows = con.execute("SELECT id,path,folder,title,year,pages,ocr FROM docs "
                       "ORDER BY id").fetchall()
    vec, X, ids = similar.load(lib)
    n = len(ids)
    if n < MIN_DOCS:
        print("only %d paper%s indexed — the topic map needs at least %d to say "
              "anything useful." % (n, "" if n == 1 else "s", MIN_DOCS))
        return 1

    terms = np.array(vec.get_feature_names_out())
    id2 = {r["id"]: r for r in rows}
    order = [int(i) for i in ids]

    Xn = normalize(X)
    # Keep well clear of n_samples: a randomized SVD asked for nearly as many
    # components as it has documents goes numerically unstable and fits noise.
    n_comp = int(min(50, max(2, n // 2), Xn.shape[1] - 1))
    svd = TruncatedSVD(n_components=max(2, n_comp), random_state=0)
    Z = svd.fit_transform(Xn)
    if verbose:
        print("SVD explained variance:",
              round(float(svd.explained_variance_ratio_.sum()), 3))

    perp = float(min(30, max(5, (n - 1) / 3.0)))
    ts = TSNE(n_components=2, perplexity=perp, init="pca", learning_rate="auto",
              metric="cosine", random_state=0)
    P = ts.fit_transform(Z)
    span = np.ptp(P, axis=0)
    span[span == 0] = 1.0
    P = (P - P.min(0)) / span  # 0..1

    K = int(max(2, min(16, n // 25)))
    lab = KMeans(n_clusters=K, n_init=10, random_state=0).fit(Z).labels_

    # A second, finer pass. These are the labels shown once you zoom past the region
    # names — sub-topics, not paper titles: the jump from ~16 region names straight to
    # every filename skips the level you actually want, which is "which corner of this
    # region am I in". Roughly 20 papers each, scaled like K and never above n.
    K2 = int(min(max(8, min(96, n // 20)), n))
    sub_lab = KMeans(n_clusters=K2, n_init=6, random_state=0).fit(Z).labels_

    # label each cluster by the terms most over-represented in it
    Xa = np.asarray(Xn.mean(axis=0)).ravel()
    clusters = []
    for cid in range(K):
        m = lab == cid
        if not m.any():
            continue
        lift = np.asarray(Xn[m].mean(axis=0)).ravel() - Xa
        top = [t for t in terms[np.argsort(-lift)[:40]]
               if len(t) > 3 and not JUNK.search(t)]
        seen = []
        for t in top:  # drop near-duplicate phrases
            if not any(t in s or s in t for s in seen):
                seen.append(t)
        fol = collections.Counter(
            id2[order[j]]["folder"].split("/")[0]
            for j in np.where(m)[0]).most_common(1)[0][0]
        clusters.append({"id": int(cid), "n": int(m.sum()),
                         "x": round(float(P[m, 0].mean()), 4),
                         "y": round(float(P[m, 1].mean()), 4),
                         "terms": seen[:3], "folder": fol})

    odd_flags = _misfiled(Xn, order, id2) if n <= MAX_PAIRWISE else [False] * n
    if n > MAX_PAIRWISE and verbose:
        print("library over %d papers — skipping the misfile check" % MAX_PAIRWISE)

    pts = []
    for k, doc_id in enumerate(order):
        r = id2[doc_id]
        # the first lines of a paper carry its authors and venue; PDF author metadata
        # is often missing or says "user", so show that text instead
        body = (con.execute("SELECT substr(body,1,900) b FROM docs WHERE id=?",
                            (doc_id,)).fetchone()["b"] or "")
        pts.append({"x": round(float(P[k, 0]), 4), "y": round(float(P[k, 1]), 4),
                    "t": r["title"], "f": r["folder"], "y_": r["year"],
                    "p": r["path"], "c": int(lab[k]), "s": int(sub_lab[k]),
                    "o": 1 if odd_flags[k] else 0,
                    "n": int(r["pages"] or 0),
                    "a": re.sub(r"\s+", " ", body)[:230]})

    # fall back to the dominant folder when a cluster's terms are boilerplate
    for cl in clusters:
        mem = [p for p in pts if p["c"] == cl["id"]]
        sub, cnt = collections.Counter(
            "/".join(p["f"].split("/")[:2]) for p in mem).most_common(1)[0]
        tt = ", ".join(cl["terms"])
        cl["sub"] = sub
        cl["dom"] = round(cnt / len(mem) * 100)
        cl["label"] = sub if (JUNKY.search(tt) or len(cl["terms"]) < 2) else tt

    # Sub-cluster labels, ranked by lift against the GLOBAL mean. A term sharing a
    # word with the parent region's own label is dropped — otherwise a sub-label just
    # repeats the name of the area it sits inside. Fewer than two survivors means the
    # sub-cluster has nothing distinctive to say, so it stays quiet.
    words = lambda s: set(re.findall(r"\w+", s.lower()))  # noqa: E731
    parent_words = {c["id"]: words(c["label"]) for c in clusters}
    subclusters = []
    for sid in range(K2):
        m = sub_lab == sid
        if not m.any():
            continue
        parent = int(collections.Counter(lab[m].tolist()).most_common(1)[0][0])
        pw = parent_words.get(parent, set())
        lift = np.asarray(Xn[m].mean(axis=0)).ravel() - Xa
        keep = []
        for t in terms[np.argsort(-lift)[:40]]:
            if len(t) <= 3 or JUNK.search(t) or (words(t) & pw):
                continue
            if any(t in s or s in t for s in keep):   # drop near-duplicate phrases
                continue
            keep.append(t)
            if len(keep) == 2:
                break
        if len(keep) < 2:
            continue
        subclusters.append({"id": int(sid), "n": int(m.sum()),
                            "parent": parent, "label": ", ".join(keep)})

    data = {"points": pts, "clusters": clusters, "subclusters": subclusters}
    n_odd = sum(p["o"] for p in pts)
    # Both of these land inside the page's <script> block, where titles, folder
    # names and OCR'd body text are attacker-adjacent: they come from PDFs the user
    # downloaded. Escape on the way in rather than trusting the content.
    html = (template()
            .replace("__DATA__", _script_safe(
                json.dumps(data, separators=(",", ":"), ensure_ascii=False)))
            .replace("__NPTS__", str(len(pts)))
            .replace("__NODD__", str(n_odd))
            .replace("__LIBPATH__", _js_string(lib.root)))

    with open(lib.topic_html, "w", encoding="utf-8") as f:
        f.write(html)

    if verbose:
        print("wrote %s (%d KB)" % (lib.topic_html, len(html) / 1024))
        print("%d points, %d clusters, %d flagged as sitting in another area"
              % (len(pts), len(clusters), n_odd))
        for cl in clusters:
            print("  [%4d] %s" % (cl["n"], report.safe(cl["label"])))
    return 0


def _misfiled(Xn, order, id2):
    """Flag a paper whose nearest neighbours nearly all live somewhere else."""
    import numpy as np
    S = (Xn @ Xn.T).toarray()
    np.fill_diagonal(S, -1)
    top8 = np.argsort(-S, axis=1)[:, :8]
    flags = []
    for k, doc_id in enumerate(order):
        top = id2[doc_id]["folder"].split("/")[0]
        nb = [id2[order[j]]["folder"].split("/")[0]
              for j in top8[k] if S[k, j] > 0.06]
        flags.append(bool(nb) and top not in nb and len(nb) >= 5)
    return flags


def open_in_browser(path):
    import subprocess
    import sys
    if sys.platform == "darwin":
        subprocess.run(["open", path])
    elif os.name == "nt":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.run(["xdg-open", path])
