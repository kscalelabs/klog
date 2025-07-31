import time
import subprocess
import sys
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from pathlib import Path
import logging
import colorlogging
import os
from .systemd_utils import systemd_service
from .config import load_config

logger = logging.getLogger("klog-sync")
colorlogging.configure(
        remove_existing_handlers=True,
        hide_if_not_interactive=False,
        level=logging.DEBUG,
        )

@systemd_service("klog-sync", description="Klog sync daemon")
def main():
    cfg = load_config()

    src = Path(cfg["source_dir"]).expanduser().resolve()
    dst = f"rsync://{cfg['remote_user']}@{cfg['remote_host']}/{cfg['rsync_module']}"

    os.chdir(src)

    event_handler = RsyncEventHandler(src, dst)

    observer = Observer()
    observer.schedule(event_handler, src.as_posix(), recursive=True)
    observer.start()
    print(f"Watching {src} for changes...")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        observer.join()
        sys.exit(0)
    finally:
        observer.stop()
        observer.join()

class RsyncEventHandler(FileSystemEventHandler):
    def __init__(self, src: Path, dst: str):
        super().__init__()
        self.src: Path = src
        self.dst: str = dst

    def sync(self, src_path: Path):
        logger.debug("Syncing %s to %s", self.src, self.dst)

        src_str: str = str(src_path.relative_to(self.src))

        proc = subprocess.run([
            "rsync",
            "-av",
            "--compress",
            "--verbose",
            "--stats",
            "--progress",
            "--debug=all",
            "--relative",
            "--no-perms",
            "--chmod=Du=rwx,Dg=rwx,Do=rx,Fu=rw,Fg=rw,Fo=r",
            "--skip-compress=jpg/jpeg/png/gif/mp4/mov/avi/flv/mkv/webm/gz/bz2",
            src_str,
            self.dst,
        ])

        logger.info("Done syncing. Exit code was %s", proc.returncode)

    def on_closed(self, event):
        self.sync(Path(event.src_path))
        self.sync(self.src)

    def on_moved(self, event):
        self.sync(Path(event.src_path))
        self.sync(self.src)

if __name__ == "__main__":
    main()  
