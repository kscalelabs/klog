# Assorted Notes on This Shit

- Robot pi has to be able to ssh into deploymentlaptop
- Times for the 2 need to be synchronized. I'm setting both their ntp servers
  (in /etc/systemd/timesyncd.conf) to time.nist.gov
- deploymentlaptop has to have obs running, and have source_record setup to
  record the relevant scenes with the correct filenames
- Need to check if it works with different timezones
