import time
import sys
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from pathlib import Path
from .make_rerun import make_rerun
import logging
import colorlogging
from collections import defaultdict
from .systemd_utils import systemd_service

# Set up logger for this module
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
colorlogging.configure()

LOG_DIR = Path("/mnt/klog1")

@systemd_service("klog-server", "Klog Server Directory Watcher")
def watch_dir():
    event_handler = EventHandler(LOG_DIR)

    observer = Observer()
    observer.schedule(event_handler, str(LOG_DIR), recursive=True)
    observer.start()

    print(f"Watching {LOG_DIR} for changes...")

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

class EventHandler(FileSystemEventHandler):
    last_processed = defaultdict(lambda: 0.0)
    cooldown = 0.5  # seconds

    def __init__(self, dir: Path):
        super().__init__()
        self.dir: Path = dir

    def poll(self, event):
        src = Path(event.src_path)

        if src.resolve() == LOG_DIR.resolve():
            return

        run_id = src.resolve().relative_to(LOG_DIR.resolve()).parts[0]
        run_dir = LOG_DIR / run_id

        if time.time() - self.last_processed[run_id] < self.cooldown * 2:
            logger.info(f"Skipping processing for {run_id} as it was processed recently.")
            return
        
        time.sleep(1)

        try:
            if (run_dir / 'kinfer_log.ndjson').exists():
                logger.info(f"Detected kinfer_log.ndjson in {run_dir}, running make_rerun.")
                make_rerun(run_dir, 'kbot')
                self.last_processed[run_id] = time.time()

            else:
                logger.info(f"No kinfer_log.ndjson found in {run_dir}, skipping make_rerun.")

        except PermissionError:
            logger.error(f"Permission denied while accessing {run_dir}.")
            return

    def on_created(self, event):
        logger.debug(f"File created: {event.src_path}")
        self.poll(event)

    def on_closed(self, event):
        logger.debug(f"File closed: {event.src_path}")
        self.poll(event)

    def on_moved(self, event):
        logger.debug(f"File moved: {event.src_path} to {event.dest_path}")
        self.poll(event)
