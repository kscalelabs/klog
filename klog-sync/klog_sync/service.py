import subprocess
from pathlib import Path
import shutil

from .sync import start_sync
from .config import load_config

# TODO clean these up & handle errors
def start():
    subprocess.run(["systemctl", "--user", "restart", "klog-sync.service"])

def restart():
    subprocess.run(["systemctl", "--user", "restart", "klog-sync.service"])

def stop():
    subprocess.run(["systemctl", "--user", "stop", "klog-sync.service"])

def sync_service():
    cfg = load_config()
    start_sync(cfg)

def install_service():
    exec_path = shutil.which("klog-sync")

    if exec_path is None:
        print("Error: klog-sync command not found. Please ensure it is installed and in your PATH.")
        return
    else:
        exec_path = Path(exec_path).resolve()

    # 2. Write the systemd unit
    user_systemd = Path.home() / ".config/systemd/user"
    user_systemd.mkdir(parents=True, exist_ok=True)

    unit_file = user_systemd / "klog-sync.service"
    unit_file.write_text(f"""
[Unit]
Description=Klog Data Syncing (Data Source)
After=network.target

[Service]
ExecStart={exec_path}
Restart=always

[Install]
WantedBy=default.target
""")

    subprocess.run(["systemctl", "--user", "daemon-reload"])
    # subprocess.run(["systemctl", "--user", "enable", "--now", "klog-sync.service"])
