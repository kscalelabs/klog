import subprocess
import sys
import importlib.resources as pkg_resources
import klog_cam.scripts

def main():
    if len(sys.argv) < 2:
        print(f"usage: {sys.argv[0]} <command>")
        print("Available commands: start, stop, setup, preview")
        sys.exit(1)

    command = sys.argv[1]
    if command == "start":
        if len(sys.argv) != 3:
            print("usage: klog_cam start <run_id>")
            sys.exit(1)
        with pkg_resources.path(klog_cam.scripts, "klog_cam_start") as script:
            try:
                subprocess.run([script, sys.argv[2]], check=True)
            except Exception:
                pass
    elif command == "stop":
        with pkg_resources.path(klog_cam.scripts, "klog_cam_stop") as script:
            try:
                subprocess.run([script], check=True)
            except Exception:
                pass
    elif command == "setup":
        with pkg_resources.path(klog_cam.scripts, "klog_cam_setup") as script:
            try:
                subprocess.run([script], check=True)
            except Exception:
               pass
    elif command == "adjust":
        with pkg_resources.path(klog_cam.scripts, "klog_cam_adjust") as script:
            try:
                subprocess.run([script], check=True)
            except Exception:
               pass
    elif command == "preview":
        if len(sys.argv) != 3:
            print("usage: klog_cam preview <target_ip>")
            sys.exit(1)
        with pkg_resources.path(klog_cam.scripts, "klog_cam_preview") as script:
            try:
                subprocess.run([script, sys.argv[2]], check=True)
            except Exception:
                pass
    else:
        print(f"Unknown command: {command}")
        print("Available commands: start, stop, setup, preview")
        sys.exit(1)

if __name__ == "__main__":
    main()

