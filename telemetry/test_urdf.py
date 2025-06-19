# telemetry/test_urdf.py
"""
Load a URDF from the K-Scale cache, show it in Rerun, and animate one joint.

Usage
-----
python -m telemetry.test_urdf              # default robot “zbot”, joint “right_hip_yaw”
python -m telemetry.test_urdf --joint left_shoulder_pitch
python -m telemetry.test_urdf --robot  otherbot   --joint some_joint
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import math
import os
from pathlib import Path
from typing import Dict, List

import rerun as rr
import urdfpy

from telemetry.utils import download_robot_assets


# -----------------------------------------------------------------------------


@contextlib.contextmanager
def _within(directory: Path):
    """Temporarily ``chdir`` into *directory* – fixes urdfpy’s relative mesh paths."""
    cwd = Path.cwd()
    os.chdir(directory)
    try:
        yield
    finally:
        os.chdir(cwd)


def _entity_path_for_joint(
    urdf_file: Path,
    urdf: urdfpy.URDF,
    joint_name: str,
) -> str:
    """
    Return the Rerun entity path for the *link* that should receive the dynamic
    transform corresponding to *joint_name*.

    The path format mimics what the URDF loader plugin produces:
        /<urdf filename>/<root link>/<…>/<child link of the joint>
    """
    # Map “child-link-name → parent-joint”
    parent_of_link: Dict[str, urdfpy.Joint] = {j.child: j for j in urdf.joints}

    # Start at the child link of the joint we want to animate
    target_joint = urdf.joint_map[joint_name]
    link_chain: List[str] = [target_joint.child]  # child link name first

    current_link_name = target_joint.parent
    while current_link_name in parent_of_link:
        link_chain.append(current_link_name)
        current_link_name = parent_of_link[current_link_name].parent

    link_chain.append(current_link_name)  # you’ll end on the base link
    link_chain.reverse()                  # base → … → child

    return "/" + "/".join([urdf_file.name, *link_chain])


async def animate_one_joint(robot: str, joint_name: str) -> None:
    # ---------------------------------------------------------------------
    # 1.  Download URDF+meshes (cached) and load with urdfpy  -------------
    # ---------------------------------------------------------------------
    assets_dir: Path = await download_robot_assets(robot)
    urdf_file: Path = next(assets_dir.glob("*.urdf"))

    with _within(urdf_file.parent):
        urdf = urdfpy.URDF.load(urdf_file.name)

    entity_path = _entity_path_for_joint(urdf_file, urdf, joint_name)
    print("Animating joint:", joint_name)
    print("Entity path    :", entity_path)

    # Axis of rotation (XYZ) comes from the joint definition
    axis_xyz = urdf.joint_map[joint_name].axis
    axis_vec = [axis_xyz[0], axis_xyz[1], axis_xyz[2]]

    # ---------------------------------------------------------------------
    # 2.  Kick off Rerun viewer & log the static robot                      -
    # ---------------------------------------------------------------------
    rr.init(f"{robot}-urdf-demo", spawn=True)
    rr.log_file_from_path(urdf_file, static=True)      # logs URDF & meshes

    # ---------------------------------------------------------------------
    # 3.  Animate – send a rotation each frame                              -
    # ---------------------------------------------------------------------
    FPS = 30
    TOTAL_STEPS = 600          # 20 s at 30 fps
    for step in range(TOTAL_STEPS):
        rr.set_time_sequence("frame", step)

        # Simple sine-wave motion between the joint limits
        low, high = urdf.joint_map[joint_name].limit.lower, urdf.joint_map[joint_name].limit.upper
        angle = 0.5 * (low + high) + 0.5 * (high - low) * math.sin(step * 0.05)

        rr.log(
            entity_path,
            rr.Transform3D(rotation=rr.RotationAxisAngle(axis_vec, angle)),   # ⟳
        )

        await asyncio.sleep(1.0 / FPS)

    print("✅  Finished – the viewer stays open.  Close it to exit.")


# -----------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robot", default="zbot", help="K-Scale robot class (default: zbot)")
    parser.add_argument("--joint", default="right_hip_yaw", help="Name of the joint to animate")
    args = parser.parse_args()

    asyncio.run(animate_one_joint(args.robot, args.joint))


if __name__ == "__main__":
    main()
