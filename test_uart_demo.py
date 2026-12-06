"""Run: python -m unittest -v test_uart_demo.py"""
import random
import unittest

from uart_demo import (A, B, Ring, Parser, BrokenReadRing, packet,
                       capacity_case, wrap_case, recovery_case, burst_case)


def require_equal(actual, expected):
    # Explicit exception remains active under python -O.
    if actual != expected:
        raise AssertionError(f"actual={actual!r}; expected={expected!r}")


def capacity_contract(broken=False):
    require_equal(capacity_case(broken), (20, 20, 12, A[:20]))


def wrap_contract(ring_type=Ring):
    for offset in (0, 63, 33):  # No wrap, sync-header wrap, checksum at index 0.
        require_equal(wrap_case(offset, ring_type), (A + B, [A, B], 0, 0, 0))


def recovery_contract(broken=False):
    p = recovery_case(broken)
    require_equal((p.packets, p.bad_checksums, p.discarded, bytes(p.pending)),
                  ([B], 1, 20, b""))


class HostTests(unittest.TestCase):
    def test_capacity_32_20_12(self):
        capacity_contract()

    def test_wrap_preserves_bytes_packets_and_counters(self):
        wrap_contract()

    def test_truncation_recovers_next_packet(self):
        recovery_contract()

    def test_same_packets_with_two_consumer_schedules(self):
        self.assertEqual(burst_case(True), ([A, B, A], 0))
        self.assertEqual(burst_case(False), ([A, B], 32))

    def test_partial_insertion_then_parser_recovery(self):
        free, copied, dropped, prefix = capacity_case()
        self.assertEqual((free, copied, dropped), (20, 20, 12))
        p = Parser()
        p.feed(prefix)
        p.feed(B)
        self.assertEqual((p.packets, p.bad_checksums, p.discarded, p.pending),
                         ([B], 1, 20, b""))

    def test_literal_packet_fixtures(self):
        self.assertEqual(packet(1, b"\x11" * 28), A)
        self.assertEqual(packet(2, b"\x22" * 28), B)
        self.assertEqual((len(A), len(B)), (32, 32))

    def test_isolated_packet(self):
        p = Parser()
        p.feed(A)
        self.assertEqual((p.packets, p.bad_checksums, p.discarded), ([A], 0, 0))

    def test_back_to_back_and_all_two_chunk_splits(self):
        for split in range(65):
            with self.subTest(split=split):
                p = Parser()
                p.feed((A + B)[:split])
                p.feed((A + B)[split:])
                self.assertEqual((p.packets, p.bad_checksums, p.discarded, p.pending),
                                 ([A, B], 0, 0, b""))

    def test_byte_at_a_time(self):
        p = Parser()
        for byte in A + B:
            p.feed(bytes([byte]))
        self.assertEqual((p.packets, p.bad_checksums, p.discarded), ([A, B], 0, 0))

    def test_full_empty_and_zero_length(self):
        r = Ring(4)
        self.assertEqual(r.get(5), b"")
        self.assertEqual(r.put(b"abcd"), 4)
        self.assertEqual(r.put(b"x"), 0)
        self.assertEqual(r.put(b""), 0)
        self.assertEqual(r.get(0), b"")
        self.assertEqual(r.get(8), b"abcd")
        self.assertEqual(r.free, 4)

    def test_ring_against_independent_fifo_model(self):
        rng = random.Random(20261206)
        for capacity in (1, 7, 64):
            ring, fifo = Ring(capacity), bytearray()
            for step in range(1000):
                if rng.randrange(2):
                    data = bytes(rng.randrange(256) for _ in range(rng.randrange(80)))
                    expected = min(len(data), capacity - len(fifo))
                    self.assertEqual(ring.put(data), expected, (capacity, step))
                    fifo.extend(data[:expected])
                else:
                    size = rng.randrange(80)
                    self.assertEqual(ring.get(size), bytes(fifo[:size]), (capacity, step))
                    del fifo[:size]
                self.assertEqual(ring.free, capacity - len(fifo))
            self.assertEqual(ring.get(capacity), bytes(fifo))

    def test_tests_detect_ignored_return_value(self):
        with self.assertRaises(AssertionError):
            capacity_contract(broken=True)

    def test_tests_detect_wrap_bug(self):
        expected = (A + B, [A, B], 0, 0, 0)
        self.assertEqual(wrap_case(0, BrokenReadRing), expected)  # Control passes.
        for offset in (63, 33):
            with self.subTest(offset=offset):
                result = wrap_case(offset, BrokenReadRing)
                self.assertEqual(result[2], 0)  # No capacity drops.
                with self.assertRaises(AssertionError):
                    require_equal(result, expected)

    def test_tests_detect_bad_resynchronization(self):
        with self.assertRaises(AssertionError):
            recovery_contract(broken=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
