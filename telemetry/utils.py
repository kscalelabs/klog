"""Utility functions for telemetry package."""

from pathlib import Path
from typing import Sequence

import yaml

_CFG_DIR = Path(__file__).parent / "configs"


def load_joint_names(robot: str) -> Sequence[str]:
    """Return the ordered list of joint names for `robot`.

    Looks for `<package>/configs/{robot}.yaml` with a top-level key `joint_names`.
    """
    cfg_file = _CFG_DIR / f"{robot}.yaml"
    if not cfg_file.is_file():
        raise FileNotFoundError(f"No config file at {cfg_file}")
    with cfg_file.open() as f:
        cfg: dict[str, object] = yaml.safe_load(f)
    names = cfg.get("joint_names")
    if not names:
        raise ValueError(f"`joint_names` missing or empty in {cfg_file}")
    return list(names)
