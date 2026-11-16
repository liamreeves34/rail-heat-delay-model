"""raildelay: support code for the rail-heat-delay-model notebooks.

Paper: "Where the Rules Apply: The Cost of Heat Slow Orders on U.S. Freight Rail"
(submitted to IEEE INNOVARail 2027).
"""
from .config import find_repo_root, load_config

__all__ = ["find_repo_root", "load_config"]
