"""Simulation model of the real systems, built on bkitevsim's coroutine event loop.

One LP per resource (see docs/phase2/dev-spec.md, section 5):

    ClientLP --NETWORK_DATA--> SocketLP --CPU_WORK(read)--> CpuLP --READ_DONE--> SocketLP
    SocketLP --APP_DATA--> [ThreadPoolLP --APP_DATA-->] IoWaitLP --CPU_WORK(compute)--> CpuLP
    CpuLP --APP_ACK--> [ThreadPoolLP --APP_ACK-->] SocketLP --REPLY--> ClientLP --RESULT--> CollectorLP

ThreadPoolLP (in brackets) is only there for mechanism 2. Without the read
step on the CPU (read_on_cpu = False, verification only) SocketLP sends
APP_DATA as soon as it admits a request.

Simulated time is in milliseconds and is only moved by the DES scheduler
(advance_time / future-dated events), never by a real sleep.
"""
