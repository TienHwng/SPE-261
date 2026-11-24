"""Simulation model of the real systems, built on bkitevsim's coroutine event loop.

One LP per resource (see docs/phase2/dev-spec.md, section 5):

    ClientLP --NETWORK_DATA--> SocketLP --CPU_WORK(read)--> CpuLP --APP_DATA--> [ThreadPoolLP] --> IoWaitLP
                                                                ^                                     |
                                                                +--------- CPU_WORK(compute) ---------+
    CpuLP --APP_ACK--> [ThreadPoolLP] --> SocketLP --REPLY--> ClientLP --RESULT--> CollectorLP

ThreadPoolLP (in brackets) is only there for mechanism 2.

Simulated time is in milliseconds and is only moved by the DES scheduler
(advance_time / future-dated events), never by a real sleep.
"""
