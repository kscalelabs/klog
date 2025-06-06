import rerun as rr
import json
from pathlib import Path
import sys
import subprocess
import os
from glob import glob
from datetime import datetime
from pytz import utc, timezone
pacific = timezone('America/Los_Angeles')

joint_names = ["right_shoulder_pitch_03",
               "right_shoulder_roll_03",
               "right_shoulder_yaw_02",
               "right_elbow_02",
               "right_wrist_00",
               "left_shoulder_pitch_03",
               "left_shoulder_roll_03",
               "left_shoulder_yaw_02",
               "left_elbow_02",
               "left_wrist_00",
               "right_hip_pitch_04",
               "right_hip_roll_03",
               "right_hip_yaw_03",
               "right_knee_04",
               "right_ankle_02",
               "left_hip_pitch_04",
               "left_hip_roll_03",
               "left_hip_yaw_03",
               "left_knee_04",
               "left_ankle_02"]

def main():
    print("Processing script running.")
    try:
        data_dir = Path(os.environ['KBOT_LOG_PATH']).expanduser()
    except KeyError:
        data_dir = Path("~/kbot-logs").expanduser()
        print(f"Environment variable KBOT_LOG_PATH unset. Using default {data_dir}")

    try:
        run_id = sys.argv[1].strip()
    except IndexError:
        print("Please specify a run_id")
        exit(1)

    run_dir = data_dir / run_id
    print(f"Storing files in directory: {run_dir}")

    log_path = run_dir / (run_id + ".ndjson")
    if log_path.is_file():
        print(f"Found log file: {log_path}")
    else:
        print(f"No such file or directory: {log_path}. Exiting.")
        exit(1)

    # Convert videos
    mkv_paths = [run_dir / name for name in run_dir.glob("*.mkv")]

    for vid in mkv_paths:
        print(f"Converting video: {vid}")
        convert_video(vid)

    vid_paths = [run_dir / name for name in run_dir.glob("*.mp4")]

    rrd_path = Path(str(log_path).replace(".ndjson", ".rrd"))

    ## Rerun things
    print(f"Initializing rerun. Will save file to {rrd_path}.")
    rr.init(run_id)
    rr.save(rrd_path)

    # TODO parallelize logging file data and converting video
    # Log data from kinfer log file
    print("Logging data into rerun")
    log_file_data(log_path)

    # Log video data
    if vid_paths:
        print("Logging video into rerun")
        log_video_data(run_id, vid_paths)
    else:
        print("No correctly-formatted video found.")

    # Compact file
    print("Compacting rerun file.")
    subprocess.run(["rerun", "rrd", "compact", "--output", rrd_path,
        rrd_path])

    print("Finished compacting. Rerun file is ready.")

def convert_video(vid_path):
    host = "omega-1"
    user = "aj"
    vid_name = vid_path.name
    new_path = Path(str(vid_path).replace("mkv", "mp4"))
    new_name = new_path.name

    remote_dir = subprocess.run(["ssh", f"{user}@{host}",
        "mktemp --tmpdir -d kbot-vids.XXXXXXX"],
            capture_output=True, text=True).stdout.strip()

    print(f"Converting {vid_path} to {new_path}.")
    print(f"Converting on {host} in directory {remote_dir}.")

    subprocess.run(["scp", vid_path, f"{user}@{host}:{remote_dir}"])

    ffmpeg_cmds = f"""
    rm /tmp/kbot-progress
    cd {remote_dir}
    nohup pv -p -e -r -f -w 60 {vid_name} 2> >(tee /tmp/kbot-progress >&2) | \\
    ffmpeg -i pipe:0 \\
        -loglevel error \\
        -vcodec av1 \\
        -crf 50 \\
        -cpu-used 3 \\
        -row-mt 1 \\
        -usage realtime \\
        {new_name} 2>&1 | tee /tmp/kbot-progress
    """
    subprocess.run(["ssh", f"{user}@{host}", ffmpeg_cmds]) # TODO pull out username

    subprocess.run(["scp", f"{user}@{host}:{remote_dir}/{new_name}", new_path])

    subprocess.run(["ssh", f"{user}@{host}", "rm -r {remote_dir}"])

    if new_path.is_file():
        print(f"Sucessfully converted {vid_name} to {new_name}.")
        os.remove(vid_path)
    else:
        print("Failed to convert video.")

def get_timestamps(vid_path):
    with open(vid_path.parent / vid_path.name.replace('mp4', 'txt')) as f:
        next(f)
        datetimes = [
        datetime.fromtimestamp(int(line.strip()) /
            1e6, tz=utc).astimezone(pacific)
        for line in f if line.strip()
        ]
    return datetimes

def log_video_data(run_id, vid_paths):
    for vid in vid_paths:
        real_timestamps = get_timestamps(vid)

        print(f"Adding video: {vid}")
        cam_name = vid.name.replace(f"{run_id}_", "")[0:-4]
        vid_asset = rr.AssetVideo(path=vid)
        rr.log(cam_name, vid_asset, static=True)

        vid_timestamps_ns = vid_asset.read_frame_timestamps_nanos() # TODO check how this works

        rr.send_columns(
            cam_name,
            indexes=[rr.TimeColumn("time", timestamp=real_timestamps)],
            columns=rr.VideoFrameReference.columns_nanos(vid_timestamps_ns),
        )


def log_file_data(log_path):
    # Data from log file
    data_lines = []
    with open(log_path, "r") as f:
        for line in f:
            data_lines.append(json.loads(line))

    for data in data_lines:
        time = data["t_us"] / 1e6
        rr.set_time("time", timestamp=time)

        if data["joint_angles"] is not None:
            for i, val in enumerate(data["joint_angles"]):
                rr.log(f"joint/angles/{joint_names[i]}", rr.Scalars(val))
        if data["joint_vels"] is not None:
            for i, val in enumerate(data["joint_vels"]):
                rr.log(f"joint/vels/{joint_names[i]}", rr.Scalars(val))
        if data["command"] is not None:
            for i, val in enumerate(data["command"]):
                rr.log(f"control/command/{i}", rr.Scalars(val))
        if data["output"] is not None:
            for i, val in enumerate(data["output"]):
                rr.log(f"control/output/{joint_names[i]}", rr.Scalars(val))

        if data["projected_g"] is not None:
            rr.log("sensors/projected_g_comps", rr.Scalars(data["projected_g"]))
        if data["projected_g"] is not None:
            rr.log("sensors/projected_g", rr.Arrows3D(vectors=data["projected_g"]))
        if data["accel"] is not None:
            rr.log("sensors/accel_comps", rr.Scalars(data["accel"]))
        if data["accel"] is not None:
            rr.log("sensors/accel", rr.Arrows3D(vectors=data["accel"]))
        if data["gyro"] is not None:
            rr.log("sensors/gyro_comps", rr.Scalars(data["gyro"]))
        if data["gyro"] is not None:
            rr.log("sensors/gyro", rr.Arrows3D(vectors=data["gyro"]))

main()
