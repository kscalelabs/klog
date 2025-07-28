#!/usr/bin/env bash

cam_host="syndicate@deploymentlaptop"
robot_host="dpsh@kbotv2-no11"
klog_host="dpsh@klog"

cam_path="$cam_host:"
robot_path="$robot_host:"
klog_path="$klog_host:"

rsync -a -L --delete --info=progress2 klog-camera "$cam_path"
rsync -a -L --delete --info=progress2 klog-server "$klog_path"
rsync -a -L --delete --info=progress2 klog-robot "$robot_path"
rsync -a -L --delete --info=progress2 klog-sync "$robot_path"
rsync -a -L --delete --info=progress2 klog-sync "$cam_path"
