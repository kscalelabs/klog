import subprocess
from pathlib import Path
import shutil
import sys
import logging
import inspect
import colorlogging

logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

def systemd_service(service_name: str, description: str | None = None):
    """
    Decorator to create a systemd service for a function.
    """
    def decorator(func):
        return SystemdService(func, service_name, description)
    return decorator

class SystemdService:
    def __init__(self, func: callable, service_name: str, description: str | None = None):
        sig = inspect.signature(func)
        if any(param.kind in (param.POSITIONAL_OR_KEYWORD,
                              param.POSITIONAL_ONLY,
                              param.KEYWORD_ONLY) for param in sig.parameters.values()):
            raise TypeError(f"Function {func.__name__} must not accept any arguments.")

        self.func = func
        self.service_name = service_name
        self.description = description or service_name
        self.commands = {
                "start": self.start,
                "restart": self.restart,
                "stop": self.stop,
                "status": self.status,
                "enable": self.enable,
                "disable": self.disable,
                "install": self.install_service,
                "uninstall": self.uninstall_service,
                "journal": self.journal,
            }

    def __call__(self, *args, **kwargs):
        if len(sys.argv) > 1:
            if sys.argv[1] in self.commands:
                return self.commands[sys.argv[1]]()
            else:
                return self.func(*args, **kwargs)

        return self.func(*args, **kwargs)

    def start(self):
        proc = subprocess.run(["systemctl", "--user", "start", self.service_name])

    def restart(self):
        proc = subprocess.run(["systemctl", "--user", "restart", self.service_name])

    def stop(self):
        proc = subprocess.run(["systemctl", "--user", "stop", self.service_name])

    def status(self):
        proc = subprocess.run(["systemctl", "--user", "status", self.service_name])
        #print(proc.stdout)
        #print(proc.stderr)

    def enable(self):
        proc = subprocess.run(["systemctl", "--user", "enable", self.service_name])

    def disable(self):
        proc = subprocess.run(["systemctl", "--user", "disable", self.service_name])

    def journal(self):
        proc = subprocess.run(["journalctl", "--user", "-fxeu", self.service_name])

    def install_service(self):
        exec_path = shutil.which(self.service_name)

        if exec_path is None:
            logger.error(f"{self.service_name} command not found. Please ensure it is installed and in your PATH.")
            return
        else:
            exec_path = Path(exec_path).resolve()
            env_path = exec_path.parent

        # create a systemd unit
        user_systemd = Path.home() / ".config/systemd/user"
        user_systemd.mkdir(parents=True, exist_ok=True)

        unit_file = user_systemd / f"{self.service_name}.service"
        unit_file.write_text(f"""
    [Unit]
    Description={self.description}
    After=network.target

    [Service]
    Environment=PATH={env_path}:$PATH
    ExecStart={exec_path}
    Restart=always

    [Install]
    WantedBy=default.target
    """)

        subprocess.run(["systemctl", "--user", "daemon-reload"])

    def uninstall_service(self):
        user_systemd = Path.home() / ".config/systemd/user"
        unit_file = user_systemd / f"{self.service_name}.service"

        if unit_file.exists():
            unit_file.unlink()
            subprocess.run(["systemctl", "--user", "daemon-reload"])
            logger.info(f"Uninstalled service {self.service_name}.")
        else:
            logger.warning(f"Service {self.service_name} is not installed.")
