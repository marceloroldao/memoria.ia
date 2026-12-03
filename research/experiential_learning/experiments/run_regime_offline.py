"""Run the frozen benchmark under a Linux libseccomp socket filter."""

import ctypes
import json
import resource
import runpy
import socket
import sys
import time

SECCOMP_ALLOW = 0x7FFF0000
SECCOMP_KILL_PROCESS = 0x80000000


def main(module="research.experiential_learning.experiments.regime_recovery"):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    seccomp = ctypes.CDLL("libseccomp.so.2")
    context_type = ctypes.c_void_p
    seccomp.seccomp_init.argtypes = [ctypes.c_uint32]
    seccomp.seccomp_init.restype = context_type
    seccomp.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    seccomp.seccomp_rule_add.argtypes = [context_type, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    seccomp.seccomp_load.argtypes = [context_type]
    seccomp.seccomp_release.argtypes = [context_type]

    context = seccomp.seccomp_init(SECCOMP_ALLOW)
    if not context:
        raise RuntimeError("could not initialize seccomp")
    blocked = ("socket", "socketpair", "connect", "accept", "accept4", "bind", "listen",
               "sendto", "sendmsg", "sendmmsg", "recvfrom", "recvmsg", "recvmmsg",
               "io_uring_setup")
    try:
        for name in blocked:
            number = seccomp.seccomp_syscall_resolve_name(name.encode())
            if number < 0 or seccomp.seccomp_rule_add(context, SECCOMP_KILL_PROCESS, number, 0):
                raise RuntimeError(f"could not configure seccomp for {name}")
        if seccomp.seccomp_load(context):
            raise RuntimeError("could not load seccomp")
    finally:
        seccomp.seccomp_release(context)

    if sys.argv[1:] == ["--probe"]:
        socket.socket()
        raise RuntimeError("network filter failed to reject a socket")

    start = time.monotonic()
    runpy.run_module(module, run_name="__main__")
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(json.dumps({"cpu_seconds": usage.ru_utime + usage.ru_stime,
                      "wall_seconds": time.monotonic() - start,
                      "peak_rss_kib": usage.ru_maxrss, "seccomp_blocked_syscalls": blocked}))



if __name__ == "__main__":
    main()
