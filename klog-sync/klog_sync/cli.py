import argparse
import sys
import subprocess

from .sync import start_sync
from .service import install_service, restart, stop
from .config import load_config

def main():
    parser = argparse.ArgumentParser(description="Sync klog data to a remote server using rsync.")

    subparsers = parser.add_subparsers(dest='command', required=False)

    subparsers.add_parser('start', help='Run the sync process immediately.')
    subparsers.add_parser('stop', help='Run the sync process immediately.')
    subparsers.add_parser('install', help='Install the klog-sync systemd service.')

    args = parser.parse_args()

    if args.command is None:
        cfg = load_config()
        start_sync(cfg)

    elif args.command == 'install':
        install_service()
        sys.exit(0)

    elif args.command == 'stop':
        stop()

    elif args.command == 'start':
        restart()
