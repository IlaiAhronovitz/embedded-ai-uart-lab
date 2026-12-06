# UART receive-path lab: detailed guide

## Run locally
Requires Python 3.10+; tested with Python 3.12.9 on Windows.
No packages to install. No board, serial port, network or work data needed.
Open a terminal in this folder and run:

    python uart_demo.py
    python -m unittest -v test_uart_demo.py

On systems where Python is named python3, replace python with python3.
The first command explains the scenarios. The second verifies their results.
Expected test result: OK. The mutation-detection tests pass when they correctly
reject deliberately broken implementations; green does not mean the bugs passed.

## What to inspect
0. Same input, different consumer schedule: send A, B, A into a 64-byte ring.
   Drain after each packet: all three arrive, zero drops. Drain only after the
   burst: A and B arrive; the final 32-byte A is dropped. This is deterministic
   scheduling, not elapsed-time simulation or a real-time throughput result.

1. Capacity: a 64-byte ring is prefilled with 44 known bytes. With no consumer
   running during insertion, 20 slots are free. Requesting 32 copies the first
   20 bytes. Receiver discards the remaining 12 and counts them.
   Ignoring the return value produces the same truncated stream, but reports
   zero dropped bytes. Accounting makes the loss visible; it does not repair it.

2. Wrap: insert the same A/B packets, one 32-byte producer chunk at a time;
   after each, the consumer reads 7 then 25 bytes. Repeat with an empty ring
   starting at offsets 0 (no-wrap control), 63 and 33. Offset 63 splits A's sync header across
   the boundary; offset 33 places A's checksum at index 0. All three yield
   the identical 64-byte stream, packets [1, 2], and zero error/drop counters.
   BrokenReadRing copies only to the end of storage but advances the read
   position by the full requested count. Offset 0 still passes; offsets 63
   and 33 lose data even though the producer's dropped-byte counter is zero.

3. Recovery: feed A's first 20 bytes, then all of B. With the protocol below,
   the parser rejects one candidate, discards 20 bytes and emits packet B.
   A deliberately broken parser skips 32 bytes after a checksum failure;
   it consumes part of B and emits no packet in this scenario.

## Protocol and model contract
Every packet is exactly 32 bytes INCLUDING header and checksum:
  A5 5A | sequence (1 byte) | payload (28 bytes) | checksum (1 byte)
Checksum = sum(sequence + payload bytes) modulo 256; header is excluded.
A = sequence 1, payload 0x11 repeated 28 times, checksum 0xDD.
B = sequence 2, payload 0x22 repeated 28 times, checksum 0xBA.
The literal fixtures are independent of the packet-building function.

Parser scans one byte at a time for A5 5A, waits for 32 bytes, validates the
checksum and emits the packet. On a bad checksum it discards ONE byte and
resumes scanning. It retains incomplete input for the next call.
There is no idle timeout: an incomplete final packet waits for more input.

Ring.put copies the prefix that fits, returns its length and never overwrites
unread bytes. Ring.get returns up to the requested count in FIFO order.
Receiver's chosen policy discards the unaccepted suffix, with no retry.
"dropped" counts bytes rejected by this caller; "discarded" counts bytes the
parser removed while searching/recovering. They refer to different stages.

## Tests and connection to the post
Post's 32 / 20 / 12 example -> test_capacity_32_20_12
Same stream across wrap -> test_wrap_preserves_bytes_packets_and_counters
Recovery follows the protocol -> test_truncation_recovers_next_packet
The ring's actual accepted prefix feeds recovery -> test_partial_insertion_then_parser_recovery
Identical packets with different drain schedules -> test_same_packets_with_two_consumer_schedules
Isolated/back-to-back packets -> test_isolated_packet,
  test_back_to_back_and_all_two_chunk_splits (all 65 split positions),
  test_byte_at_a_time
Ring behavior beyond one example -> 3,000 deterministic operations against
  a separate linear FIFO model, across capacities 1, 7 and 64, seed 20261206
Tests expose actual errors -> three intentional mutants rejected by the SAME
  capacity/wrap/recovery contract checks used for the correct implementations

Recorded results (Python 3.12.9 on Windows): 14 test methods passed. Three of
those methods check that deliberately broken variants are rejected. See
[run-output.txt](../evidence/run-output.txt) for complete, unedited stdout/stderr and exit codes.
In the read-wrap mutant at offset 63, 58 of 64 bytes reach the parser, only B
is decoded, yet the producer's dropped counter stays 0. A single counter at
one stage cannot establish that the entire path preserved the stream.

Timing background moved from the longer post:
At 115200 baud with 8N1, each byte uses 10 bit times (start + 8 data + stop).
32 total on-wire bytes take 32 * 10 / 115200 * 1000 = 2.777778 ms without gaps.
This is transmission-time arithmetic, not a measured software deadline.

## Scope
This is an original, single-threaded Python teaching model, not Zephyr source
or a run of its implementation. It tests byte handling and these synthetic
recovery vectors, not ISR latency, UART errors, DMA or concurrency. The toy
checksum can collide; arbitrary-corruption recovery is not guaranteed.
The recovery example tests one truncation length: 20 bytes of packet A.

## Source correspondence
The modeled copy-count contract matches the documented Zephyr ring_buf_put
behavior; documentation checked 6 December 2026:
https://docs.zephyrproject.org/latest/kernel/data_structures/ring_buffers.html
8N1 framing (10 bits per byte): Microchip TB3216, Overview, p. 5:
https://ww1.microchip.com/downloads/en/Appnotes/TB3216-Getting-Started-with-USART-90003216B.pdf

## Try it with AI
Give the assistant uart_demo.py and the protocol above. Ask it to propose an
input and expected output that expose each deliberate bug, before showing it
test_uart_demo.py. Compare its predictions against the actual test output.
Ask it to explain why counting 12 dropped bytes does not recover the packet.

## Full reusable prompt
Review this UART receive path.

Context: [MCU, RTOS/driver version, baud/framing, FIFO/DMA].
Contract: [packet format, buffer capacity, overflow policy,
ISR/task ownership, recovery rules].
Inputs: [public or permitted code, synthetic byte sequence].

Map peripheral -> buffer -> parser.
Identify available hardware error flags, copied/unqueued byte counts
and parser error counters.

Rank up to three hypotheses grounded in the code.
Design tests for partial insertion, wrap, consumer scheduling and parser
recovery. Match the producer's actual chunk sizes; hold unrelated variables
fixed when comparing cases.

For each test provide:
- Exact input and initial buffer/parser state.
- Expected result derived from the contract.
- Observation that distinguishes the hypotheses.
- Whether it needs a host, simulator or physical board.

Ask about missing requirements.
Return a test table and the first test to run.
Propose tests before changing code.
