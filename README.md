# telemetry

Welcome to the telemetry project!

## Notes

- Robot pi has to be able to ssh into deploymentlaptop
- Times for the 2 need to be synchronized. I'm setting both their ntp servers
  (in /etc/systemd/timesyncd.conf) to time.nist.gov


## URDF Loader for rerun

Skim the instructions here https://github.com/rerun-io/rerun-loader-python-example-urdf?tab=readme-ov-file

Essentially, you need to install pipx, see here https://pipx.pypa.io/stable/installation/
```
# for macos 
brew install pipx
pipx ensurepath
```

Then
```bash
pipx install git+https://github.com/rerun-io/rerun-loader-python-example-urdf.git
pipx ensurepath
```

Sanity check by doing 
```bash
rerun ~/.kscale/robots/zbot/robot/robot.urdf
```