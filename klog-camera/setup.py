# mypy: disable-error-code="import-untyped"
#!/usr/bin/env python
"""Setup script for the project."""

import re
import os

from setuptools import find_packages, setup
from setuptools.command.install import install

# with open("README.md", "r", encoding="utf-8") as f:
#     long_description: str = f.read()
long_description: str = "placeholder"


# with open("telemetry/requirements.txt", "r", encoding="utf-8") as f:
#     requirements: list[str] = f.read().splitlines()

requirements: list[str] = [
        "watchdog"
]

requirements_dev = [
    "mypy",
    "pytest",
    "ruff",
]

# with open("telemetry/__init__.py", "r", encoding="utf-8") as fh:
#     version_re = re.search(r"^__version__ = \"([^\"]*)\"", fh.read(), re.MULTILINE)
# assert version_re is not None, "Could not find version in telemetry/__init__.py"
# version: str = version_re.group(1)

version: str = "0.0.1"  # Placeholder version

system_dependencies = [
    "fzf",
    "ffmpeg",
    "yq",
    "rsync",
    "lsof",
]

class CustomInstallCommand(install):
    def run(self):
        # Custom install logic here
        print("Running custom install steps...")
        # Example: Check for a system dependency
        for dep in system_dependencies:
            if os.system(f"which {dep}") != 0:
                print(f"Error: {dep} is required.")
                raise Exception(f"Missing system dependency: {dep}")
        install.run(self)

setup(
    name="klog-camera",
    version=version,
    description="Telemetry for kscale robots",
    author="AJ Williams",
    url="https://github.com/kscalelabs/telemetry",
    long_description=long_description,
    long_description_content_type="text/markdown",
    python_requires=">=3.11",
    install_requires=requirements,
    extras_require={"dev": requirements_dev},
    packages=find_packages(),
)
