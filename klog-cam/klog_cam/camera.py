import subprocess
import logging
import colorlogging
import klog_cam.scripts
import importlib.resources as pkg_resources
import sys

__all__ = [
    "start_recording",
    "stop_recording",
    "setup_camera",
    "adjust_camera",
    "preview_camera",
]

# Set up logger for this module
logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)


def start_recording(run_id: str):
    with pkg_resources.path(klog_cam.scripts, "klog_cam_start") as script:
        try:
            subprocess.run([script, run_id], check=True)
            logger.debug(f"Started recording.")
        except Exception as e:
            logger.error(f"Failed to start recording: {e}")
            sys.exit(1)


def stop_recording():
    with pkg_resources.path(klog_cam.scripts, "klog_cam_stop") as script:
        try:
            subprocess.run([script], check=True)
        except Exception:
            pass


def setup_camera():
    with pkg_resources.path(klog_cam.scripts, "klog_cam_setup") as script:
        try:
            subprocess.run([script], check=True)
        except Exception:
            pass


def adjust_camera(target_ip: str):
    with (
        pkg_resources.path(klog_cam.scripts, "klog_cam_adjust") as adjust,
        pkg_resources.path(klog_cam.scripts, "klog_cam_preview") as preview,
    ):
        preview_proc = subprocess.Popen([preview, target_ip])

        subprocess.run([adjust, target_ip], check=True)

        preview_proc.terminate()
        preview_proc.wait()


def preview_camera(target_ip: str):
    with pkg_resources.path(klog_cam.scripts, "klog_cam_preview") as script:
        try:
            subprocess.run([script, target_ip, target_ip], check=True)
        except Exception:
            pass
