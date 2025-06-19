from __future__ import annotations
import asyncio, math, os
from pathlib import Path

import rerun as rr
import urdfpy

from telemetry.utils import download_robot_assets


# ---------------------------------------------------------------------------

def make_entity_paths(urdf: urdfpy.URDF) -> dict[str, str]:
    """Map joint-name → entity-path exactly as the URDF loader does."""
    link_paths = {urdf.links[0].name: urdf.name}  # root link
    out: dict[str, str] = {}
    for j in urdf.joints:
        parent_path = link_paths[j.parent]
        child_path = f"{parent_path}/{j.name}/{j.child}"
        out[j.name] = child_path
        link_paths[j.child] = child_path
    return out


async def animate_one_joint(robot: str = "zbot", joint: str = "right_hip_yaw"):
    # 1. Assets
    asset_dir: Path = await download_robot_assets(robot)
    urdf_file = next(asset_dir.glob("*.urdf"))

    # 2. Parse URDF (cd ⇒ relative mesh paths resolve)
    cwd = Path.cwd()
    os.chdir(asset_dir)
    urdf = urdfpy.URDF.load(urdf_file)
    os.chdir(cwd)

    # 3. Viewer + static model
    rr.init(f"{robot}-animate-{joint}", spawn=True)
    rr.log_file_from_path(urdf_file, static=True)

    # 4. Prep joint info
    paths = make_entity_paths(urdf)
    if joint not in paths:
        raise ValueError(f"Joint '{joint}' not in URDF")
    child = paths[joint]
    j = next(j for j in urdf.joints if j.name == joint)
    axis = j.axis
    lo, hi = (-math.pi, math.pi) if j.limit is None else (j.limit.lower, j.limit.upper)

    # 5. Stream 1 000 frames
    for step in range(1_000):
        rr.set_time("step", sequence=step)  # timeline='step', value=step

        angle = (math.sin(step * 0.02) + 1) / 2 * (hi - lo) + lo
        rr.log(
            child,
            rr.Transform3D(                        # new ctor, no update_fields
                rotation=rr.RotationAxisAngle(axis, angle)
            ),
        )
        await asyncio.sleep(0.01)                  # ~100 Hz

    print("✔️  Finished streaming – viewer stays open.")
    await asyncio.Event().wait()                   # keep Python alive


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--robot", default="zbot")
    p.add_argument("--joint", default="right_hip_yaw")
    args = p.parse_args()

    asyncio.run(animate_one_joint(args.robot, args.joint))
