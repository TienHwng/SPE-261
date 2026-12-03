"""Component tests of the real-system code that do not need a running server."""
from __future__ import annotations

import unittest

from evaluation.experiments.workload import Request
from real_system import protocol
from real_system.load_generator import build_row


class TestProtocol(unittest.TestCase):
    def test_request_round_trip(self):
        self.assertEqual(protocol.parse_request(protocol.format_request(42, 12345)), ("42", 12345))

    def test_ok_response_offsets_are_from_the_read(self):
        line = protocol.format_ok("7", t_recv_ns=1_000_000, io_start_ns=1_002_000, io_done_ns=101_002_000,
                                  cpu_start_ns=101_500_000, cpu_end_ns=121_500_000, reply_ns=121_600_000)
        req_id, status, offsets = protocol.parse_response(line)
        self.assertEqual((req_id, status), ("7", "OK"))
        self.assertEqual(offsets, [2, 100_002, 100_500, 120_500, 120_600])

    def test_reject(self):
        self.assertEqual(protocol.parse_response(protocol.format_reject("3")), ("3", "REJ", []))


class TestRebuildServerTimes(unittest.TestCase):
    def test_server_times_on_client_clock(self):
        request = Request(req_id=1, send_at_s=0.0, cpu_ms=20.0)
        # Client waited 122 ms; the server spent 120.6 ms from read to reply.
        row = build_row(request, "OK", t_send_ms=1000.0, t_recv_client_ms=1122.0,
                        offsets_us=[2, 100_002, 100_500, 120_500, 120_600])
        self.assertAlmostEqual(row["net_overhead"], 1.4)
        self.assertAlmostEqual(row["t_recv_server"], 1001.05)  # all but 0.35 ms of the overhead on the way in
        self.assertAlmostEqual(row["t_io_done"], 1101.052)
        self.assertAlmostEqual(row["t_reply"], 1121.65)

    def test_impossible_clock_is_flagged(self):
        request = Request(req_id=1, send_at_s=0.0, cpu_ms=20.0)
        row = build_row(request, "OK", t_send_ms=1000.0, t_recv_client_ms=1050.0,
                        offsets_us=[0, 100_000, 100_000, 120_000, 120_000])
        self.assertEqual(row["status"], "ERR_CLOCK")


if __name__ == "__main__":
    unittest.main()
