from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from datetime import datetime as dt
import time


RunId = str
RobotId = str
DevId = str

class CollectionState(Enum):
    starting = "starting"
    collecting = "collecting"
    done = "done"
    failed = "failed"

class SyncState(Enum):
    syncing = "syncing"
    paused = "paused"
    done = "done"
    failed = "failed"

class KlogDeviceType(Enum):
    kbot = "klog-kbot"
    cam = "klog-cam"
    unknown = "unknown"

@dataclass
class KlogDevice:
    dev_id: DevId
    dev_type: KlogDeviceType
    online: bool
    last_update: float = field(default_factory=time.time)

    # should always be set after first collection
    collection_state: Optional[CollectionState] = None
    sync_state: Optional[SyncState] = None

    description: Optional[str] = None
    disconnect_type: Optional[str] = None
    collection_run: Optional[RunId] = None
    collection_failure_type: Optional[str] = None
    sync_run: Optional[RunId] = None
    sync_failure_type: Optional[str] = None

class RunState(Enum):
    running = "running"
    syncing = "syncing"
    processing = "processing"
    done = "done"

@dataclass
class RegisterRequest:
    name: DevId
    device_type: KlogDeviceType
    description: Optional[str] = None

@dataclass
class Run:
    run_id: RunId
    state: RunState
    robot: RobotId
    start_time: dt
    log_devices: list[KlogDevice]

@dataclass
class GlobalState:
    runs: dict[RunId, Run] = field(default_factory=dict)
    devices: dict[DevId, KlogDevice] = field(default_factory=dict)
    current_run_id: Optional[RunId] = None

    def register_device(self, dev_id: DevId, dev_type: KlogDeviceType, description: Optional[str] = None):
        self.devices[dev_id] = KlogDevice(
                dev_id=dev_id,
                description=description,
                dev_type=dev_type,
                online=True,
                )
        print(f"[REGISTER] Registered device {dev_id} of type {dev_type.value}.")

    def update_status(self, name, status, disconnect_type=None):
        if name in self.devices:
            d = self.devices[name]
            d.online = (status == "online")
            d.disconnect_type = disconnect_type
            d.last_update = time.time()
            print(f"[STATUS] {name} is now {status}.")
        else:
            print(f"[WARN] Status update for unknown device {name}")

    def update_collection_state(self, name, state, run_id, failure_type=None):
        d = self.devices.get(name)
        if d:
            d.collection_state = CollectionState(state)
            d.collection_run = run_id
            d.collection_failure_type = failure_type
            d.last_update = time.time()
        else:
            print(f"[WARN] Collection state update for unknown device {name}")

    def update_sync_state(self, name, state, run_id, failure_type=None):
        d = self.devices.get(name)
        if d:
            d.sync_state = SyncState(state)
            d.sync_run = run_id
            d.sync_failure_type = failure_type
            d.last_update = time.time()
        else:
            print(f"[WARN] Sync state update for unknown device {name}")

    def start_run(self, run_id: RunId, robot: RobotId):
        if run_id in self.runs:
            print(f"[WARN] Run {run_id} already started.")
            return

        online_devices = [dev for dev in self.devices.values() if dev.online]
        self.runs[run_id] = Run(
            run_id=run_id,
            state=RunState.running,
            robot=robot,
            start_time=dt.now(),
            log_devices=online_devices
        )
        self.current_run_id = run_id
        print(f"[RUN] Started run {run_id}")

    def stop_run(self, run_id: RunId, robot: RobotId):
        print(f"[RUN] Stopping run {run_id}")
        if run_id in self.runs:
            self.runs[run_id].state = RunState.syncing
            if self.current_run_id == run_id:
                self.current_run_id = None
        else:
            print(f"[WARN] Stop run for unknown run id {run_id}")

    def all_ready(self):
        if not self.current_run_id:
            return False
        
        current_run = self.runs.get(self.current_run_id)
        if not current_run:
            return False

        return all(
            d.collection_state == CollectionState.collecting and d.collection_run == self.current_run_id
            for d in current_run.log_devices
        )

