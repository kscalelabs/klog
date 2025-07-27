import time
import subprocess
import sys
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from pathlib import Path

def start_sync(cfg):
    src = Path(cfg["source_dir"]).expanduser().resolve()
    dst = f"rsync://{cfg['remote_user']}@{cfg['remote_host']}/{cfg['rsync_module']}"

    event_handler = RsyncEventHandler(src, dst)

    event_handler.sync()

    observer = Observer()
    observer.schedule(event_handler, src, recursive=True)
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

    def sync(self):
        src_withslash = str(self.src) + "/"

        subprocess.run([
            "rsync",
            "-av",
            "--compress",
            "--checksum",
            "--verbose",
            "--no-perms",
            "--skip-compress=mp4/mov/avi/mkv",
            "--skip-compress=jpg/jpeg/png/gif/mp4/mov/avi/flv/mkv/webm/gz/bz2",
            src_withslash,
            self.dst,
        ])

    def on_closed(self, event):
        self.sync()

    def on_created(self, event):
        self.sync()

    def on_moved(self, event):
        self.sync()
