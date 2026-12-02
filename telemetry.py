"""Device-wide macOS counters for the live monitor. No root, model or subprocess required."""

import ctypes as ct
import sys
import threading
import time


def _function(library, name, result, *args):
    fn = getattr(library, name)
    fn.argtypes = args
    fn.restype = result
    return fn


class _Host:
    def __init__(self):
        lib = ct.CDLL("/usr/lib/libSystem.B.dylib")
        self.task = ct.c_uint.in_dll(lib, "mach_task_self_").value
        self.release = _function(lib, "mach_port_deallocate", ct.c_int, ct.c_uint, ct.c_uint)
        self.stats = _function(lib, "host_statistics", ct.c_int, ct.c_uint, ct.c_int,
                               ct.POINTER(ct.c_uint32), ct.POINTER(ct.c_uint))
        self.port = _function(lib, "mach_host_self", ct.c_uint)()
        sysctl = _function(lib, "sysctlbyname", ct.c_int, ct.c_char_p, ct.c_void_p,
                           ct.POINTER(ct.c_size_t), ct.c_void_p, ct.c_size_t)
        size = ct.c_uint64()
        length = ct.c_size_t(ct.sizeof(size))
        self.memory = size.value if sysctl(b"hw.memsize", ct.byref(size), ct.byref(length), None, 0) == 0 else None
        self.previous = None

    def cpu_percent(self):
        # HOST_CPU_LOAD_INFO (3) returns cumulative user, system, idle and nice ticks.
        ticks = (ct.c_uint32 * 4)()
        count = ct.c_uint(4)
        if self.stats(self.port, 3, ticks, ct.byref(count)) != 0 or count.value != 4:
            self.previous = None
            return None
        old, self.previous = self.previous, tuple(ticks)
        if old is None:
            return None
        delta = [(a - b) % (1 << 32) for a, b in zip(ticks, old)]
        total = sum(delta)
        return round(100 * (total - delta[2]) / total, 1) if total else None

    def close(self):
        self.release(self.task, self.port)


class _Accelerator:
    def __init__(self):
        ptr = ct.c_void_p
        io = ct.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
        cf = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        self.match = _function(io, "IOServiceMatching", ptr, ct.c_char_p)
        self.get_service = _function(io, "IOServiceGetMatchingService", ct.c_uint, ct.c_uint, ptr)
        self.get_property = _function(io, "IORegistryEntryCreateCFProperty", ptr, ct.c_uint, ptr, ptr, ct.c_uint)
        self.release_service = _function(io, "IOObjectRelease", ct.c_int, ct.c_uint)
        self.release = _function(cf, "CFRelease", None, ptr)
        self.type_id = _function(cf, "CFGetTypeID", ct.c_ulong, ptr)
        self.dictionary_type = _function(cf, "CFDictionaryGetTypeID", ct.c_ulong)()
        self.number_type = _function(cf, "CFNumberGetTypeID", ct.c_ulong)()
        self.lookup = _function(cf, "CFDictionaryGetValue", ptr, ptr, ptr)
        self.number_value = _function(cf, "CFNumberGetValue", ct.c_bool, ptr, ct.c_long, ptr)
        string = _function(cf, "CFStringCreateWithCString", ptr, ptr, ct.c_char_p, ct.c_uint32)
        self.keys = [string(None, key, 0x08000100) for key in
                     (b"PerformanceStatistics", b"Device Utilization %", b"In use system memory")]

    def read(self):
        # Match the class family (e.g. AGXAcceleratorG17G on M5), not a machine-specific device name.
        matching = self.match(b"IOAccelerator")
        service = self.get_service(0, matching) if matching else 0
        if not service:
            return None, None
        try:
            stats = self.get_property(service, self.keys[0], None, 0)
        finally:
            self.release_service(service)
        if not stats:
            return None, None
        try:
            if self.type_id(stats) != self.dictionary_type:
                return None, None
            values = []
            for key in self.keys[1:]:
                ref = self.lookup(stats, key)
                value = ct.c_int64()
                valid = ref and self.type_id(ref) == self.number_type and self.number_value(ref, 4, ct.byref(value))
                values.append(value.value if valid and value.value >= 0 else None)
            percent, memory = values
            return percent if percent is not None and percent <= 100 else None, memory
        finally:
            self.release(stats)

    def close(self):
        for key in self.keys:
            self.release(key)


class SystemSampler:
    """One instance per service; sample from a background thread, then close on shutdown."""
    def __init__(self):
        self._lock = threading.Lock()
        self._host = self._gpu = None
        if sys.platform == "darwin":
            try:
                self._host = _Host()
            except (OSError, AttributeError, ValueError):
                pass
            try:
                self._gpu = _Accelerator()
            except (OSError, AttributeError, ValueError):
                pass

    def sample(self):
        with self._lock:
            gpu, memory = self._gpu.read() if self._gpu else (None, None)
            return {"timestamp": time.time(),
                    "cpu_percent": self._host.cpu_percent() if self._host else None,
                    "gpu_percent": gpu, "gpu_in_use_bytes": memory,
                    "total_memory_bytes": self._host.memory if self._host else None,
                    "gpu_percent_label": "GPU device utilization",
                    "gpu_memory_label": "GPU in-use unified memory (device-wide)"}

    def close(self):
        with self._lock:
            for target in (self._host, self._gpu):
                if target:
                    target.close()
            self._host = self._gpu = None
