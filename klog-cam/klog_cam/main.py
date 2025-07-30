import subprocess
import sys

def main():
    # parse command, should be one of: 'start', 'stop', 'setup'.
    if len(sys.argv) < 2:
        print(f"usage: {sys.argv[0]} <command>")
        print("Available commands: start, stop, setup")
        sys.exit(1)

    command = sys.argv[1]
    if command == "start":
        if len(sys.argv) != 3:
            print("usage: klog_cam start <video_file>")
            sys.exit(1)
        subprocess.run(["klog_cam_start_video", sys.argv[2]])
    elif command == "stop":
        subprocess.run(["klog_cam_stop_video"])
    elif command == "setup":
        subprocess.run(["klog_cam_setup_video"])
    elif command == "preview":
        if len(sys.argv) != 3:
            print("usage: klog_cam preview <target_ip>")
            sys.exit(1)
        subprocess.run(["klog_cam_preview_video", sys.argv[2]])
    else:
        print(f"Unknown command: {command}")
        print("Available commands: start, stop, setup")
        sys.exit(1)



if __name__ == "__main__":
    main()

