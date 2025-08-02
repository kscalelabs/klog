from threading import Lock
from copy import deepcopy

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
