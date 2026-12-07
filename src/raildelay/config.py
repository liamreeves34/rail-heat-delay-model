"""Load config.yaml and resolve every path from the repository root.

Precedence for the raw-data folder (``paths.raw_dir``):

1. the environment variable ``RAILDELAY_RAW_DIR``;
2. ``config.local.yaml`` at the repository root (untracked; copy
   ``config.local.example.yaml``);
3. ``config.yaml``.

``config.local.yaml`` may override any key of ``config.yaml`` (nested mappings are
merged key by key), for example a single entry of ``raw_files`` when one input is
stored outside ``raw_dir``. Relative paths are resolved against the repository root
(``paths``) or against ``raw_dir`` (``raw_files``); absolute paths are used as given.

File names of the raw inputs (``raw_files``), lowest to highest precedence:
``config.yaml`` (the copies the paper used); ``<raw_dir>/raw_files.yaml``, which
``data/download_data.py`` writes when it saves fresh downloads under their download
date; ``config.local.yaml``.
"""

from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path

import yaml

ENV_RAW_DIR = "RAILDELAY_RAW_DIR"
CONFIG_NAME = "config.yaml"
LOCAL_NAME = "config.local.yaml"
RAW_FILES_NAME = "raw_files.yaml"     # in raw_dir, written by data/download_data.py


def find_repo_root(start: str | Path | None = None) -> Path:
    """Return the first folder at or above ``start`` (default: the current working
    directory) that contains ``config.yaml``. Raises FileNotFoundError if none does."""
    here = Path(start or Path.cwd()).resolve()
    for p in (here, *here.parents):
        if (p / CONFIG_NAME).is_file():
            return p
    raise FileNotFoundError(f"no {CONFIG_NAME} found at or above {here}")


def _merge(base: dict, over: dict) -> dict:
    out = deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _resolve(p: str | Path, base: Path) -> Path:
    p = Path(os.path.expanduser(str(p)))
    return p if p.is_absolute() else (base / p)


def load_config(root: str | Path | None = None) -> dict:
    """Read config.yaml (plus config.local.yaml and RAILDELAY_RAW_DIR) and return the
    configuration as a dict. Adds:

    - ``root``: the repository root (Path);
    - ``paths``: each entry resolved to an absolute Path;
    - ``raw``: each ``raw_files`` entry resolved against ``paths.raw_dir``;
    - ``out``: each ``intermediate`` entry resolved against ``paths.outputs_dir``;
    - ``derived_files``: each ``derived`` entry resolved against ``paths.derived_dir``;
    - ``raw_dir_source``: which of the three sources set raw_dir;
    - ``raw_files_source``: whether ``<raw_dir>/raw_files.yaml`` renamed any input.

    The output and figure folders are created if missing. Raw files are not checked
    here; each notebook asserts that the files it reads exist.
    """
    root = find_repo_root(root)
    with open(root / CONFIG_NAME, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    src = CONFIG_NAME

    local = root / LOCAL_NAME
    over = {}
    if local.is_file():
        with open(local, encoding="utf-8") as f:
            over = yaml.safe_load(f) or {}
        if (over.get("paths") or {}).get("raw_dir"):
            src = LOCAL_NAME
        cfg = _merge(cfg, over)

    env = os.environ.get(ENV_RAW_DIR)
    if env:
        cfg.setdefault("paths", {})["raw_dir"] = env
        src = f"${ENV_RAW_DIR}"

    cfg["root"] = root
    cfg["raw_dir_source"] = src
    cfg["paths"] = {k: _resolve(v, root) for k, v in cfg["paths"].items()}
    raw_dir = cfg["paths"]["raw_dir"]

    # A raw folder filled by data/download_data.py names its fresh files by download date;
    # config.local.yaml still wins over it.
    rf = raw_dir / RAW_FILES_NAME
    cfg["raw_files_source"] = CONFIG_NAME
    if rf.is_file():
        with open(rf, encoding="utf-8") as f:
            listed = (yaml.safe_load(f) or {}).get("raw_files") or {}
        cfg["raw_files"] = {**(cfg.get("raw_files") or {}), **listed, **(over.get("raw_files") or {})}
        cfg["raw_files_source"] = f"{RAW_FILES_NAME} in raw_dir"

    cfg["raw"] = {k: _resolve(v, raw_dir) for k, v in (cfg.get("raw_files") or {}).items()}
    cfg["out"] = {k: _resolve(v, cfg["paths"]["outputs_dir"]) for k, v in (cfg.get("intermediate") or {}).items()}
    cfg["derived_files"] = {k: _resolve(v, cfg["paths"]["derived_dir"]) for k, v in (cfg.get("derived") or {}).items()}

    for k in ("outputs_dir", "figures_dir"):
        cfg["paths"][k].mkdir(parents=True, exist_ok=True)
    return cfg
