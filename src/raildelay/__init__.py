"""raildelay: support code for the rail-heat-delay-model notebooks.

Paper: "Where the Rules Apply: The Cost of Heat Slow Orders on U.S. Freight Rail"
(submitted to IEEE INNOVARail 2027).

- ``config``: load config.yaml and resolve paths;
- ``model``: the generalized delay formulation, Eqs. (1)-(6);
- ``speeds``: county base-speed conventions rebuilt from Form 71 (paper §VI);
- ``checks``: fail-loudly helpers (FIPS format, counted row drops).
"""

from .config import find_repo_root, load_config

__all__ = ["find_repo_root", "load_config"]
