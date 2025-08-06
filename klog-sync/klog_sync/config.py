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

    required_keys = ["source_dir", "remote_host", "remote_user", "rsync_module", "mqtt_host"]
    missing_keys = [k for k in required_keys if k not in user_config]
    if missing_keys:
        print(f"Error: Missing required config keys: {', '.join(missing_keys)}")
        sys.exit(1)

    user_config["source_dir"] = Path(user_config["source_dir"]).expanduser().resolve()
    if not user_config["source_dir"].is_dir():
        print(f"Source directory does not exist: {user_config['source_dir']}. Creating it ...", end ='')
        try:
            user_config["source_dir"].mkdir(parents=True, exist_ok=True)
        except Exception as e:
            print(f" FAILED!\n{e}")
            sys.exit(1)

    total_gb = shutil.disk_usage(user_config["source_dir"]).total / 1.0e9 # disk size
    defaults = {"max_dir_size": total_gb, # GB
                "min_remaining_disk_space": 1, # GB
                "mqtt_port": 1883,
               }

    all_known_keys = required_keys + list(defaults.keys())
    unknown_keys = [k for k in user_config if k not in all_known_keys]
    if unknown_keys:
        print(f"Warning: Unrecognized config keys: {', '.join(unknown_keys)}")
    
    config = {**defaults, **user_config}


    return config
