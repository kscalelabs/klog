import time
import subprocess
import shutil
from pathlib import Path
import logging
import colorlogging
import json

logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

RunId = str

class SyncManager():
    def __init__(self):
        pass

    def new(self, log_dir: Path, dst: str,
                 max_dir_size: float,
                 min_remaining_disk_space: float):
        # Setup params
        self.log_dir: Path = Path(log_dir)
        self.dst: str = dst
        self.max_dir_size: float = max_dir_size
        self.min_remaining_disk_space: float = min_remaining_disk_space
        self.sync_queue: dict[RunId, dict] = {}
        self.syncing = True
        self.rsync_proc = None
        
        self.scan_sync_statuses()
        self.sync()

    def sync(self):
        while self.syncing:
            run_id = next(iter(self.sync_queue), None)

            if run_id and self.ready_to_sync(run_id):
                self.sync_run(run_id)
            else:
                time.sleep(1)

    def ready_to_sync(self, run_id: RunId) -> bool:
        run_dir: Path = self.log_dir / run_id

        latest_mtime = 0.0
        for p in run_dir.rglob("*"):
            try:
                mtime = p.stat().st_mtime
                if mtime > latest_mtime:
                    latest_mtime = mtime
            except FileNotFoundError:
                continue

        if time.time() - latest_mtime > 10:
            logger.debug("Run %s is ready to sync", run_id)
            return True

        else:
            logger.debug("Run %s is not ready to sync yet", run_id)
            return False

    def pause(self):
        if self.rsync_proc:
            self.rsync_proc.terminate()
        self.syncing = False

    def queue(self, run_id: RunId) -> None:
        if run_id not in self.sync_queue:
            self.sync_queue[run_id] = {"status": "not_synced"}
        else:
            logger.warning("Run %s is already queued for sync", run_id)

    def scan_sync_statuses(self) -> None:
        logger.debug("Updating sync status for %s", self.log_dir)
        self.sync_status = {}
        for run_dir in self.log_dir.iterdir():
            if run_dir.is_dir():
                run_id: RunId = run_dir.name
                if (run_dir / ".sync_status").exists():
                    run_sync_status = json.loads((run_dir / ".sync_status").read_text())
                    if run_sync_status.get("status") != "completed":
                        self.sync_queue[run_id] = run_sync_status
                else:
                    run_sync_status = {"status": "not_synced"}
                    self.sync_status[run_id] = run_sync_status

    def sync_run(self, run_id: RunId) -> bool:
        src_dir: Path = self.log_dir / run_id
        src_str: str = str(src_dir.resolve())

        logger.debug("Syncing %s to %s", src_dir, self.dst)

        try:
            self.rsync_proc = subprocess.Popen([
                "rsync",
                "-av",
                "--compress",
                "--verbose",
                "--stats",
                "--progress",
                "--debug=all",
                "--no-perms",
                "--chmod=Du=rwx,Dg=rwx,Do=rx,Fu=rw,Fg=rw,Fo=r",
                "--skip-compress=jpg/jpeg/png/gif/mp4/mov/avi/flv/mkv/webm/gz/bz2",
                "--exclude=.sync_status",
                src_str,
                self.dst,
            ])
            return_code = self.rsync_proc.wait()
        finally:
            self.rsync_proc = None

        if return_code == 0:
            logger.info("Sucessfully synced run %s", run_id)
            del self.sync_queue[run_id]
            (src_dir / ".sync_status").write_text(json.dumps({"status": "completed", "last_attempt": time.time()}))
            return True
        elif not self.syncing:
            logger.warning("Sync paused")
            return False
        else:
            logger.error("Rsync failed with exit code %s", return_code)
            return False

    def enforce_size_limits(self):
        while get_size(self.log_dir) > self.max_dir_size:
            logger.warning("Source directory size exceeds maximum limit (%s GB).", self.max_dir_size)
            if not self.delete_oldest():
                break

        while free_space() < self.min_remaining_disk_space:
            logger.warning("Free disk space is below minimum limit (%s GB).", self.min_remaining_disk_space)
            if free_space() + get_size(self.log_dir) < self.min_remaining_disk_space:
                logger.error("Not enough disk space will be freed by deletion of %s. Not trying.", self.log_dir)
                break
            if not self.delete_oldest():
                logger.error("Failed to delete oldest item.")
                break

    def delete_oldest(self) -> bool:
        run_dirs = sorted(self.log_dir.glob("*/"), key=lambda d: d.stat().st_ctime)
        candidates = [d for d in run_dirs if d.name not in self.sync_queue]

        if len(candidates) <= 1:
            logger.error("No old directories to delete in %s", self.log_dir)
            return False

        logger.warning("Deleting oldest item in %s: %s", self.log_dir, candidates[0])
        shutil.rmtree(candidates[0])
        return True

def get_size(root_directory: Path) -> float:
    size_bytes: int = sum(f.stat().st_size for f in root_directory.glob("**/*") if f.is_file())
    size_GB: float = size_bytes / 1.0e9  # Convert bytes to GB
    logger.debug("Size of directory %s: %.2f GB", root_directory, size_GB)
    return size_GB

def free_space() -> float:
    free_space: float = shutil.disk_usage("/").free / 1.0e9  # Get free space in GB
    logger.debug("Free space on disk: %.2f GB", free_space)
    return free_space
