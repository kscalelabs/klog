from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Callable
from datetime import datetime as dt
import time
import logging
import colorlogging

# Set up logger for this module
logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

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
class Run:
    run_id: RunId
    state: RunState
    robot: RobotId
    start_time: dt
    log_devices: list[DevId]
    all_collecting: bool = False
    all_synced: bool = False

@dataclass
class GlobalState:
    runs: dict[RunId, Run] = field(default_factory=dict)
    devices: dict[DevId, KlogDevice] = field(default_factory=dict)
    _send_all_ready_callback: Optional[Callable[[RunId], None]] = None
    _postprocess_callback: Optional[Callable[[RunId], None]] = None

    def set_callbacks(self, send_all_ready_cb: Callable[[RunId], None], postprocess_cb: Callable[[RunId], None]):
        self._send_all_ready_callback = send_all_ready_cb
        self._postprocess_callback = postprocess_cb

    def register_device(self, dev_id: DevId, dev_type_str: str, description: Optional[str] = None):
        dev_type: KlogDeviceType = KlogDeviceType(dev_type_str)
        self.devices[dev_id] = KlogDevice(
                dev_id=dev_id,
                description=description,
                dev_type=dev_type,
                online=True,
                )
        logger.info(f"[REGISTER] Registered device {dev_id} of type {dev_type.value}.")

    def update_status(self, name, status, disconnect_type=None):
        if name in self.devices:
            d = self.devices[name]
            d.online = (status == "online")
            d.disconnect_type = disconnect_type
            d.last_update = time.time()
            if disconnect_type and disconnect_type != "normal":
                logger.warning(f"[STATUS] Device {name} disconnected unexpectedly: {disconnect_type}")
            else:
                logger.debug(f"[STATUS] Status of {name} changed to {status}.")
        else:
            logger.debug(f"[STATUS] Status update for unknown device {name}")

    def update_collection_state(self, name, state, run_id, failure_type=None):
        d = self.devices.get(name)
        if d:
            d.collection_state = CollectionState(state)
            d.collection_run = run_id
            d.collection_failure_type = failure_type
            d.last_update = time.time()
            logger.debug(f"[COLLECTION] {name} collection state updated to {state}.")
            if run_id in self.runs:
                run = self.runs[run_id]
                participating_devices = [self.devices[dev_id] for dev_id in run.log_devices if dev_id in self.devices]
                run.all_collecting = all(d.collection_state == CollectionState.collecting for d in participating_devices)
                if run.all_collecting:
                    logger.info(f"[COLLECTION] All devices are collecting data for run {run_id}.")
                    if self._send_all_ready_callback:
                        self._send_all_ready_callback(run_id)
            else:
                logger.warning(f"[COLLECTION] Collection state update for unknown run id {run_id} for device {name}.")
        else:
            logger.warning(f"[WARN] Collection state update for unregistered device {name}")

    def update_sync_state(self, name, state, run_id, failure_type=None):
        d = self.devices.get(name)
        if d:
            d.sync_state = SyncState(state)
            d.sync_run = run_id
            d.sync_failure_type = failure_type
            d.last_update = time.time()
            logger.debug(f"[SYNC] {name} sync state updated to {state}.")
            if run_id in self.runs:
                run = self.runs[run_id]
                participating_devices = [self.devices[dev_id] for dev_id in run.log_devices if dev_id in self.devices]
                run.all_synced = all(d.sync_state == SyncState.done for d in participating_devices)
                if run.all_synced:
                    logger.info(f"[SYNC] All devices have synced data for run {run_id}.")
                    # TODO implement plugin logic, postprocess per-device as you go
                    run.state = RunState.processing
                    if self._postprocess_callback:
                        self._postprocess_callback(run_id)
                    run.state = RunState.done
        else:
            logger.debug(f"[WARN] Sync state update for unknown device {name}")

    def start_run(self, run_id: RunId, robot: RobotId):
        online_devices = [dev_name for dev_name, dev in self.devices.items() if dev.online]
        self.runs[run_id] = Run(
            run_id=run_id,
            state=RunState.running,
            robot=robot,
            start_time=dt.now(),
            log_devices=online_devices
        )
        logger.info(f"[RUN] Started run {run_id}")

    def stop_run(self, run_id: RunId, robot: RobotId):
        logger.info(f"[RUN] Stopping run {run_id}")
        if run_id in self.runs:
            self.runs[run_id].state = RunState.syncing
        else:
            logger.info(f"[WARN] Stop run for unknown run id {run_id}")
