"""Where is the library?

The one thing this package has to do that the original single-file script did not:
work out which folder of PDFs it is being pointed at. Resolution order, first hit wins:

    1. --library PATH          explicit, per invocation
    2. $PAPER_LIBRARY          explicit, per shell
    3. a .papers/ folder in the current directory or any parent
    4. default_library in ~/.config/paper/config.toml   (written by `paper init`)

(3) is the one that matters day to day: `cd` anywhere inside your library and the
command just works, the way git finds .git/.
"""

import os
import sys

MARKER = ".papers"  # the index folder; its presence is what makes a folder a library


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "paper", "config.toml")


def _read_config():
    """Minimal `key = "value"` reader — no tomllib dependency on Python 3.9/3.10."""
    path = config_path()
    if not os.path.exists(path):
        return {}
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def write_config(library):
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Written by `paper init`. Used when you are not inside a library.\n")
        f.write('default_library = "%s"\n' % library)
    return path


def _walk_up(start):
    cur = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(cur, MARKER)):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent


NO_LIBRARY = """no papers library found.

A library is any folder of PDFs with a {marker}/ index inside it. To create one:

    cd /path/to/your/pdfs
    paper init

Or point at an existing one:

    paper --library /path/to/your/pdfs search "..."
    export PAPER_LIBRARY=/path/to/your/pdfs
""".format(marker=MARKER)


def find_library(explicit=None, required=True):
    """Resolve the library root. Returns an absolute path, or None if required=False."""
    for cand in (explicit, os.environ.get("PAPER_LIBRARY")):
        if cand:
            path = os.path.abspath(os.path.expanduser(cand))
            if not os.path.isdir(path):
                sys.exit("not a folder: %s" % path)
            return path

    found = _walk_up(os.getcwd())
    if found:
        return found

    cfg = _read_config().get("default_library")
    if cfg:
        path = os.path.abspath(os.path.expanduser(cfg))
        if os.path.isdir(path):
            return path

    if required:
        sys.exit(NO_LIBRARY)
    return None


class Library:
    """Every path the tool needs, derived from the library root."""

    MAX_CHARS = 400_000  # per document; keeps the DB to roughly 100 MB per 1000 papers
    NO_TEXT = 500        # fewer characters than this and we treat the PDF as a scan

    def __init__(self, root):
        self.root = root
        self.home = os.path.join(root, MARKER)
        self.db = os.path.join(self.home, "index.db")
        self.last = os.path.join(self.home, "last-results.json")
        self.stale = os.path.join(self.home, "tfidf.stale")
        self.tfidf_flag = os.path.join(self.home, "tfidf.npz")
        self.tfidf_matrix = os.path.join(self.home, "tfidf_matrix.npz")
        self.tfidf_ids = os.path.join(self.home, "tfidf_ids.npy")
        self.tfidf_vec = os.path.join(self.home, "tfidf_vec.pkl")
        self.map_md = os.path.join(root, "_LIBRARY-MAP.md")
        self.topic_html = os.path.join(root, "_TOPIC-MAP.html")
        # fingerprint of the paths the topic map was drawn from, so a later run can
        # tell that its frozen file:// links no longer point anywhere
        self.topic_sig = os.path.join(self.home, "topic-map.sig")

    def ensure_home(self):
        os.makedirs(self.home, exist_ok=True)
        gitignore = os.path.join(self.home, ".gitignore")
        if not os.path.exists(gitignore):
            # If the library itself is ever put under git, keep the index out of it.
            with open(gitignore, "w", encoding="utf-8") as f:
                f.write("*\n")
        return self.home

    def abs(self, relpath):
        return os.path.join(self.root, relpath)

    def __repr__(self):
        return "<Library %s>" % self.root
