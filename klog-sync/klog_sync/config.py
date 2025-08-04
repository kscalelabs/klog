import yaml
from pathlib import Path
import shutil
import sys
import logging
import colorlogging

logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

def load_config():
    config_path = Path.home() / ".config/klog-sync.yaml"

    if not config_path.exists():
        print(f"configuration file not found at {config_path}.")
        sys.exit(1)

    with open(config_path, 'r') as f:
        user_config = yaml.safe_load(f)

    # default values, None means required
    total_gb = shutil.disk_usage("/").total / 1.0e9 # disk size
    config = {"max_dir_size": total_gb, # GB
              "min_remaining_disk_space": 1, # GB
              "mqtt_port": 1883,
              "mqtt_host": None,
              "source_dir": None,
              "remote_host": None,
              "remote_user": None,
              "rsync_module": None,
             }

    for key, value in user_config.items():
        config[key] = value
    for key, value in config.items():
        if value is None:
            print(f"Missing required configuration key: {key}")
            sys.exit(1)

    config["source_dir"] = Path(config["source_dir"]).expanduser().resolve()
    if not config["source_dir"].is_dir():
        print(f"Source directory does not exist: {config['source_dir']}. Creating it ...", end ='')
        config["source_dir"].mkdir(parents=True, exist_ok=True)
        print(" done.")
        sys.exit(1)

    return config
