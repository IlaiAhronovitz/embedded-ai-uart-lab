"""Synthetic UART receive-path model; Python 3.10+, standard library only.

This is not Zephyr and models no hardware timing or concurrency.
Ring contract: put copies the prefix that fits and returns its length.
Caller policy: discard the unaccepted suffix and count those bytes.
Packet: A5 5A | sequence (1 byte) | payload (28 bytes) | sum(seq+payload)%256.
Parser: scan for sync; on checksum failure discard ONE byte and scan again.
The toy checksum is for this demonstration, not a production protocol.
"""


class Ring:
    def __init__(self, capacity=64):
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.buf = bytearray(capacity)
        self.read = self.write = self.used = 0

    @property
    def free(self):
        return len(self.buf) - self.used

    def put(self, data):
        n = min(len(data), self.free)
        for byte in data[:n]:
            self.buf[self.write] = byte
            self.write = (self.write + 1) % len(self.buf)
        self.used += n
        return n

    def get(self, count):
        if count < 0:
            raise ValueError("count must be nonnegative")
        out = bytearray()
        for _ in range(min(count, self.used)):
            out.append(self.buf[self.read])
            self.read = (self.read + 1) % len(self.buf)
        self.used -= len(out)
        return bytes(out)


class Receiver:
    def __init__(self, ring, ignore_short_write=False):
        self.ring = ring
        self.dropped = 0
        self.ignore_short_write = ignore_short_write  # Deliberate mutant switch.

    def receive(self, data):
        copied = self.ring.put(data)
        if not self.ignore_short_write:
            self.dropped += len(data) - copied
        return copied


def packet(sequence, payload):
    if len(payload) != 28:
        raise ValueError("payload must be 28 bytes")
    body = bytes([sequence]) + payload
    return b"\xa5\x5a" + body + bytes([sum(body) & 255])


class Parser:
    def __init__(self, skip_whole_bad_packet=False):
        self.pending = bytearray()
        self.packets = []
        self.bad_checksums = self.discarded = 0
        self.skip_whole_bad_packet = skip_whole_bad_packet  # Deliberate mutant.

    def feed(self, data):
        self.pending.extend(data)
        while len(self.pending) >= 2:
            if self.pending[:2] != b"\xa5\x5a":
                del self.pending[0]
                self.discarded += 1
                continue
            if len(self.pending) < 32:
                return
            candidate = self.pending[:32]
            if sum(candidate[2:31]) & 255 != candidate[31]:
                self.bad_checksums += 1
                skip = 32 if self.skip_whole_bad_packet else 1
                del self.pending[:skip]
                self.discarded += skip
                continue
            self.packets.append(bytes(candidate))
            del self.pending[:32]


class BrokenReadRing(Ring):
    """Deliberate bug: copies only to the end, but consumes the full count."""
    def get(self, count):
        if count < 0:
            raise ValueError("count must be nonnegative")
        n = min(count, self.used)
        contiguous = min(n, len(self.buf) - self.read)
        out = bytes(self.buf[self.read:self.read + contiguous])
        self.read = (self.read + n) % len(self.buf)
        self.used -= n
        return out


# Literal fixtures: expectations do not depend on the packet builder.
A = bytes.fromhex("a5 5a 01") + b"\x11" * 28 + bytes.fromhex("dd")
B = bytes.fromhex("a5 5a 02") + b"\x22" * 28 + bytes.fromhex("ba")


def capacity_case(ignore_short_write=False):
    ring = Ring(64)
    ring.put(bytes(44))  # Prefill; no consumer runs during insertion below.
    free_before = ring.free
    rx = Receiver(ring, ignore_short_write)
    copied = rx.receive(A)
    ring.get(44)  # Remove known prefill, leaving the accepted prefix of A.
    return free_before, copied, rx.dropped, ring.get(64)


def wrap_case(offset, ring_type=Ring):
    ring = ring_type(64)
    ring.put(bytes(offset))
    ring.get(offset)  # Empty ring with both indices at the desired offset.
    rx, parser = Receiver(ring), Parser()
    delivered = bytearray()
    for frame in (A, B):
        rx.receive(frame)
        for size in (7, 25):
            chunk = ring.get(size)
            delivered.extend(chunk)
            parser.feed(chunk)
    return bytes(delivered), parser.packets, rx.dropped, parser.bad_checksums, parser.discarded


def recovery_case(skip_whole_bad_packet=False):
    parser = Parser(skip_whole_bad_packet)
    parser.feed(A[:20])
    parser.feed(B)
    return parser


def burst_case(drain_between):
    """Same three packets; only the consumer schedule changes (no wall clock)."""
    ring = Ring(64)
    rx, parser = Receiver(ring), Parser()
    for frame in (A, B, A):
        rx.receive(frame)
        if drain_between:
            parser.feed(ring.get(64))
    parser.feed(ring.get(64))
    return parser.packets, rx.dropped


def main():
    free, copied, dropped, prefix = capacity_case()
    print("Synthetic host model; not a Zephyr or hardware execution.")
    print(f"CAPACITY: free={free}, requested=32, copied={copied}, dropped={dropped}, delivered={len(prefix)}")
    print(f"BUG (ignored return): copied=20, reported_dropped={capacity_case(True)[2]} (expected 12)")
    for drain_between in (True, False):
        frames, drops = burst_case(drain_between)
        print(f"SCHEDULE {'drain between' if drain_between else 'burst then drain'}: packets={[p[2] for p in frames]}, dropped={drops}")
    for offset in (0, 63, 33):
        stream, frames, drops, bad, discarded = wrap_case(offset)
        print(f"WRAP offset={offset}: bytes={len(stream)}, packets={[p[2] for p in frames]}, dropped={drops}, bad_checksums={bad}, discarded={discarded}")
    stream, frames, drops, _, _ = wrap_case(63, BrokenReadRing)
    print(f"BUG (wrap read) offset=63: bytes={len(stream)}, packets={[p[2] for p in frames]}, dropped={drops} (expected 64 bytes and packets [1, 2])")
    for broken in (False, True):
        p = recovery_case(broken)
        print(f"RECOVERY {'buggy' if broken else 'correct'}: packets={[f[2] for f in p.packets]}, bad_checksums={p.bad_checksums}, discarded={p.discarded}")
    print(f"WIRE-TIME arithmetic only: {32 * 10 / 115200 * 1000:.6f} ms")


if __name__ == "__main__":
    main()
