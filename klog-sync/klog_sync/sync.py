import time
import subprocess
import shutil
import sys
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from pathlib import Path
import logging
import colorlogging
import os
from .systemd_utils import systemd_service
from .config import load_config

logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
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

    event_handler = RsyncEventHandler(src, dst, cfg["max_dir_size"], cfg["min_remaining_disk_space"])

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
    def __init__(self, src: Path, dst: str,
                 max_dir_size: float | None = None,
                 min_remaining_disk_space: float | None = None):
        super().__init__()
        self.src: Path = src
        self.dst: str = dst
        self.max_dir_size: float | None = max_dir_size
        self.min_remaining_disk_space: float | None = min_remaining_disk_space

    def sync(self, src_path: Path) -> bool:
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

        if proc.returncode == 0:
            logger.info("Rsync completed successfully.")
            return True

        else:
            logger.error("Rsync failed with exit code %s", proc.returncode)
            return False

    def on_closed(self, event):
        self.sync(Path(event.src_path))
        if self.sync(self.src):
            logger.debug("Full directory sync sucessful. Enforcing size limits.")
            self.enforce_size_limits()

    def on_moved(self, event):
        self.sync(Path(event.src_path))
        if self.sync(self.src):
            logger.debug("Full directory sync sucessful. Enforcing size limits.")
            self.enforce_size_limits()

    def enforce_size_limits(self):
        if self.max_dir_size is not None:
            while get_size(self.src) > self.max_dir_size:
                logger.warning("Source directory size exceeds maximum limit (%s GB).", self.max_dir_size)
                if not delete_oldest(self.src):
                    break
                time.sleep(2)

        if self.min_remaining_disk_space is not None:
            while free_space() < self.min_remaining_disk_space:
                logger.warning("Free disk space is below minimum limit (%s GB).", self.min_remaining_disk_space)
                if free_space() + get_size(self.src) < self.min_remaining_disk_space:
                    logger.error("Not enough disk space will be freed by deletion of %s. Not trying.", self.src)
                    break
                if not delete_oldest(self.src):
                    break

def get_size(root_directory: Path) -> float:
    size_bytes: int = sum(f.stat().st_size for f in root_directory.glob("**/*") if f.is_file())
    size_GB: float = size_bytes / float(8**10)  # Convert bytes to GB
    logger.debug("Size of directory %s: %.2f GB", root_directory, size_GB)
    return size_GB


def free_space() -> float:
    free_space = shutil.disk_usage("/").free / float(8**10)  # Get free space in GB
    logger.debug("Free space on disk: %.2f GB", free_space)
    return free_space

def delete_oldest(root_directory: Path) -> bool:
    candidates = sorted(root_directory.glob("*/"), key=lambda d: d.stat().st_mtime)
    if len(candidates) <= 1:
        logger.error("No old directories to delete in %s", root_directory)
        return False
    logger.warning("Deleting oldest item in %s: %s", root_directory, candidates[0])
    shutil.rmtree(candidates[0], ignore_errors=True)
    return True

if __name__ == "__main__":
    main()  
