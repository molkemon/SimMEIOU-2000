"""Limits for the processes that read other people's files, on Windows: a job object around each of them. Not a sandbox: such a process
can still read what the account can read. It cannot take all the memory, start more programs, use the clipboard or outlive the server."""
import ctypes, os

KILL_ON_CLOSE, DIE_QUIETLY, MEMORY, PROCESSES = 0x2000, 0x400, 0x100, 0x8
UI = 0xFF                       # clipboard, desktops, windows of other programs, log-off, display settings
SUSPENDED = 0x4 if os.name == 'nt' else 0       # creation flag: the process waits for Job.add, so nothing it starts can be outside


class Basic(ctypes.Structure):
    _fields_ = [('process_time', ctypes.c_int64), ('job_time', ctypes.c_int64), ('flags', ctypes.c_uint32), ('least', ctypes.c_size_t), ('most', ctypes.c_size_t),
                ('processes', ctypes.c_uint32), ('affinity', ctypes.c_size_t), ('priority', ctypes.c_uint32), ('scheduling', ctypes.c_uint32)]


class Extended(ctypes.Structure):
    _fields_ = [('basic', Basic), ('io', ctypes.c_uint64 * 6), ('process_memory', ctypes.c_size_t), ('job_memory', ctypes.c_size_t),
                ('peak_process', ctypes.c_size_t), ('peak_job', ctypes.c_size_t)]


class Job:
    """with Job(memory) as job: job.add(Popen(..., creationflags=SUSPENDED)). Everything in it ends with the block, or with the
    server. Two processes: python.exe of a virtual environment only starts the real one"""

    def __init__(self, memory, processes=2):
        self.k = ctypes.WinDLL('kernel32', use_last_error=True)
        self.k.CreateJobObjectW.restype = ctypes.c_void_p
        self.handle = ctypes.c_void_p(self.k.CreateJobObjectW(None, None))
        info = Extended()
        info.basic.flags, info.basic.processes, info.process_memory = KILL_ON_CLOSE | DIE_QUIETLY | MEMORY | PROCESSES, processes, memory
        ui = ctypes.c_uint32(UI)
        if not self.handle.value or not self.k.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            self.close()
            raise ctypes.WinError(ctypes.get_last_error())
        self.k.SetInformationJobObject(self.handle, 4, ctypes.byref(ui), ctypes.sizeof(ui))

    def add(self, popen):
        process = ctypes.c_void_p(int(popen._handle))
        try:
            if not self.k.AssignProcessToJobObject(self.handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            ctypes.WinDLL('ntdll').NtResumeProcess(process)

    def close(self):
        if self.handle.value:
            self.k.CloseHandle(self.handle)
            self.handle = ctypes.c_void_p()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
