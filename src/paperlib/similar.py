"""`paper like` — TF-IDF nearest neighbours.

Cosine similarity over TF-IDF of title + abstract + the first 20k characters. It finds
papers that share vocabulary, not citations: good for "what else is in this
neighbourhood", useless for "what cites this".

The matrix is fitted over the whole library, so unlike the FTS index it cannot be
updated incrementally. It is marked stale when papers change and refits on the next
`like` (a few seconds, once) rather than slowing down every `search`.
"""

import collections
import json
import os
import pickle

TFIDF_RECIPE = 2     # bump when the text fed to the vectoriser changes
REPEAT_MIN = 4       # a line this frequent in one paper is page furniture
REPEAT_MINLEN = 12   # ...if long enough that the repetition is not chance


def declutter(body):
    """Drop lines that repeat within one document — page furniture, not content.

    A preprint watermark or a journal running head appears on every page, so it lands
    in the vector many times over. TF-IDF then *rewards* it: boilerplate confined to
    one publisher's subset of the library scores as highly distinctive rather than as
    noise, and `paper like` starts answering "what else did I download from here".

    Repetition within a single document is the giveaway, so this needs no per-publisher
    pattern list — it catches Wiley, JSTOR and Elsevier furniture the same way.
    """
    lines = [ln.strip() for ln in body.split("\n")]
    seen = collections.Counter(ln for ln in lines if len(ln) >= REPEAT_MINLEN)
    return "\n".join(ln for ln in lines
                     if not (len(ln) >= REPEAT_MINLEN and seen[ln] >= REPEAT_MIN))


def _sklearn_version():
    import sklearn
    return sklearn.__version__


def _stamp_path(lib):
    return os.path.join(lib.home, "tfidf_meta.json")


def _stamp_matches(lib):
    """A pickle written by a different scikit-learn may unpickle to something subtly
    wrong. Refit instead of trusting it — and likewise when the recipe changed, or a
    cache built from the old text would be reused and the change would appear to have
    had no effect."""
    try:
        with open(_stamp_path(lib), encoding="utf-8") as f:
            stamp = json.load(f)
        return (stamp.get("sklearn") == _sklearn_version()
                and stamp.get("recipe") == TFIDF_RECIPE)
    except (OSError, ValueError):
        return False


def _vectorizer(n_docs):
    from sklearn.feature_extraction.text import TfidfVectorizer
    # min_df=2 drops one-off tokens, but on a small library that can empty the
    # vocabulary entirely, so relax it there.
    return TfidfVectorizer(stop_words="english", max_features=60000,
                           ngram_range=(1, 2), min_df=2 if n_docs >= 25 else 1,
                           sublinear_tf=True)


def fit(lib, con, rebuild=False):
    """Cache a TF-IDF matrix. Cheap: a couple of seconds for ~1000 documents."""
    import numpy as np
    import scipy.sparse as sp

    fresh = (os.path.exists(lib.tfidf_flag)
             and not os.path.exists(lib.stale)
             and _stamp_matches(lib))
    if fresh and not rebuild:
        return True

    rows = con.execute("SELECT id,title,abstract,substr(body,1,20000) b "
                       "FROM docs ORDER BY id").fetchall()
    if not rows:
        return False

    # declutter() shapes the vectors only — the FTS index still holds every word, so
    # `paper search "biorxiv"` keeps finding these papers. Search is meant to be literal.
    texts = ["%s %s %s %s" % (r["title"], r["title"], r["abstract"],
                              declutter(r["b"])) for r in rows]
    try:
        vec = _vectorizer(len(rows))
        X = vec.fit_transform(texts)
    except ValueError:  # empty vocabulary after pruning
        vec = _vectorizer(0)
        X = vec.fit_transform(texts)

    sp.save_npz(lib.tfidf_matrix, X)
    np.save(lib.tfidf_ids, np.array([r["id"] for r in rows]))
    with open(lib.tfidf_vec, "wb") as f:
        pickle.dump(vec, f)
    with open(_stamp_path(lib), "w", encoding="utf-8") as f:
        json.dump({"sklearn": _sklearn_version(), "recipe": TFIDF_RECIPE,
                   "docs": len(rows)}, f)
    open(lib.tfidf_flag, "w").close()
    if os.path.exists(lib.stale):
        os.remove(lib.stale)
    return True


def load(lib):
    import numpy as np
    import scipy.sparse as sp
    with open(lib.tfidf_vec, "rb") as f:
        vec = pickle.load(f)
    return vec, sp.load_npz(lib.tfidf_matrix), np.load(lib.tfidf_ids)


def neighbours(lib, con, row, text, n):
    """Rows most similar to `row` (a doc) or to `text` (free description)."""
    import numpy as np

    if not fit(lib, con):
        return []
    vec, X, ids = load(lib)

    if row is not None:
        where = np.where(ids == row["id"])[0]
        if not len(where):  # indexed since the last fit
            fit(lib, con, rebuild=True)
            vec, X, ids = load(lib)
            where = np.where(ids == row["id"])[0]
            if not len(where):
                return []
        q = X[int(where[0])]
    else:
        q = vec.transform([text])

    sims = (X @ q.T).toarray().ravel()
    out = []
    for j in np.argsort(-sims):
        if row is not None and ids[j] == row["id"]:
            continue
        if sims[j] <= 0.01:
            break
        r = dict(con.execute("SELECT * FROM docs WHERE id=?",
                             (int(ids[j]),)).fetchone())
        r["score"] = float(sims[j])
        r["snip"] = "similarity %.2f" % sims[j]
        r["asnip"] = ""
        out.append(r)
        if len(out) >= n:
            break
    return out
