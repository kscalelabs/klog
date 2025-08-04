from threading import Lock
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from datetime import datetime as dt

class GlobalState:
    _instance = None
    _lock = Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init()
        return cls._instance

    def _init(self):
        self._data = {
            "robot": {"online": False, "status": "offline"},
            "cameras": {},
            "deployment": None,
            "processing": [],
            "syncing": []
        }
        self._data_lock = Lock()

    def get(self, key):
        with self._data_lock:
            return deepcopy(self._data.get(key))

    def set(self, key, value):
        with self._data_lock:
            self._data[key] = deepcopy(value)

    def update_subkey(self, key, subkey, value):
        with self._data_lock:
            if key not in self._data or not isinstance(self._data[key], dict):
                self._data[key] = {}
            self._data[key][subkey] = value

    def get_full_state(self):
        with self._data_lock:
            return deepcopy(self._data)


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

    def register_device(self, dev_id: DevId, dev_type: KlogDeviceType, description: Optional[str] = None):
        self.devices[dev_id] = KlogDevice(
                dev_id=dev_id,
                description=description,
                dev_type=dev_type,
                online=True,
                )
        print(f"[REGISTER] Registered device {RegisterRequest.name} of type {RegisterRequest.device_type.value}.")

    def update_status(self, name, status, disconnect_type=None):
        if name in self.devices:
            self.devices[name].status = status
            self.devices[name].last_update = time.time()
            print(f"[STATUS] {name} is now {status}.")
        else:
            print(f"[WARN] Status update for unknown device {name}")

    def update_collection_state(self, name, state, run_id, failure_type=None):
        d = self.devices.get(name)
        if d:
            d.collection_state = state
            d.run_id = run_id
            d.failure_type = failure_type
            d.last_update = time.time()
        else:
            print(f"[WARN] Collection state update for unknown device {name}")

    def update_sync_state(self, name, state, run_id, failure_type=None):
        d = self.devices.get(name)
        if d:
            d.sync_state = state
            d.run_id = run_id
            d.failure_type = failure_type
            d.last_update = time.time()
        else:
            print(f"[WARN] Sync state update for unknown device {name}")

    def start_run(self, run_id):
        self.run_active = True
        print(f"[RUN] Started run {run_id}")

    def stop_run(self):
        print(f"[RUN] Stopping run {self.current_run_id}")
        self.current_run_id = None
        self.run_active = False

    def all_ready(self):
        if not self.run_active:
            return False
        return all(
            d.collection_state == "collecting" and d.run_id == self.current_run_id
            for d in self.devices.values()
            if d.status == "online"
        )

