import yaml
from pathlib import Path
import sys

def load_config():
    config_path = Path.home() / ".config/klog-sync.yaml"

    if not config_path.exists():
        print(f"configuration file not found at {config_path}.")
        sys.exit(1)

    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)

    required_keys = ["source_dir", "remote_host", "remote_user", "rsync_module"]
    for key in required_keys:
        if key not in config:
            print(f"Missing required configuration key: {key}")
            sys.exit(1)

    if not Path(config["source_dir"]).expanduser().resolve().is_dir():
        print(f"Source directory does not exist: {config['source_dir']}")
        sys.exit(1)

    return config
