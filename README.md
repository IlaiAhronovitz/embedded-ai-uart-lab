# Find where UART bytes disappear

**Embedded × AI · A runnable debugging lab**

[![ci](https://github.com/IlaiAhronovitz/embedded-ai-uart-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/IlaiAhronovitz/embedded-ai-uart-lab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Turn an intermittent receive-path bug into a test plan: define the expected behavior, ask AI for discriminating tests, and check the results.

[Download v1.0.1](https://github.com/IlaiAhronovitz/embedded-ai-uart-lab/releases/download/v1.0.1/uart-host-demo-v1.0.1.zip) · [Detailed guide](docs/GUIDE.md) · [Recorded results](evidence/run-output.txt)

## The 32 / 20 / 12 example

A 32-byte insertion with **20 bytes free** copies 20 bytes. In this example, the caller discards and counts the remaining **12 bytes**. Ignoring the return value hides that loss; counting it makes the loss visible, but does not recover the packet.

This models the copy-count behavior documented for [Zephyr's ring buffer API](https://docs.zephyrproject.org/latest/kernel/data_structures/ring_buffers.html). The runnable lab is original Python code, not a Zephyr execution.

## Run it

**Python 3.10+ · Standard library only · No hardware**

1. [Download the ZIP](https://github.com/IlaiAhronovitz/embedded-ai-uart-lab/releases/download/v1.0.1/uart-host-demo-v1.0.1.zip) and extract it.
2. Open a terminal inside the extracted `uart-host-demo-v1.0.1` folder.
3. Run the demonstration, then the tests:

```bash
python uart_demo.py
python -m unittest -v
```

Use `python3` if that is your system's Python command. No `pip install` is needed.

**Expected:** 14 tests, `OK`. Three tests confirm that deliberately broken variants are detected. Tested on Windows with Python 3.12.9; [full output](evidence/run-output.txt) and [validation record](evidence/validation.json) are included.

## What the results teach

- **Capacity:** `requested=32`, `copied=20`, `dropped=12`. The broken caller reports zero drops despite delivering the same truncated input.
- **Wrap:** the correct ring delivers all 64 bytes at every tested offset. A broken read delivers only 58 bytes while the producer's drop counter stays zero. Check more than one stage.
- **Consumer scheduling:** draining after each packet delivers A/B/A. Draining after the burst delivers A/B and drops the last 32-byte packet. This changes operation order, not simulated wall-clock time.
- **Recovery:** A truncated at 20 bytes, followed by B, recovers B under the specified toy protocol. The broken parser skips too much and loses B.

The tests also compare 3,000 deterministic operations with a separate FIFO model and check all 65 two-chunk splits of two consecutive packets.

## A prompt to adapt

Copy the prompt below and fill in the brackets. Use the synthetic example here, or inputs permitted in your own environment.

```text
Review this UART receive
path.

Context: [MCU, RTOS/driver
version, FIFO/DMA,
baud/framing, producer chunk
sizes].
Contract: [packet format,
buffer capacity,
overflow policy, ISR/task
ownership, recovery rules].
Inputs: [permitted code,
synthetic byte sequence].

Map peripheral -> buffer ->
parser.
Identify hardware error
flags, copied/unqueued
byte counts and parser error
counters.

Rank up to three hypotheses
from the code.
Design tests for partial
insertion, wrap,
consumer scheduling and
parser recovery.
Hold unrelated variables
fixed.

For each test give:
- Exact input and initial
  buffer/parser state.
- Expected result from the
  contract.
- Observation that
  distinguishes the
  hypotheses.
- Host, simulator or board
  requirements.

Ask about missing
requirements.
Return a test table and the
first test to run.
Propose tests before
changing code.
```

## Read further

- [Protocol, test setup and interpretation](docs/GUIDE.md)
- [Implementation](uart_demo.py) and [executable tests](test_uart_demo.py)
- [Recorded test output](evidence/run-output.txt)
- [Environment, exit codes and source SHA-256 hashes](evidence/validation.json)

This single-threaded model covers synthetic byte handling. It does not validate ISR latency, hardware UART errors, DMA or concurrency. The toy checksum can collide; the recovery example tests one truncation length, not arbitrary corruption.

## Sources

- [Zephyr: Ring Buffers](https://docs.zephyrproject.org/latest/kernel/data_structures/ring_buffers.html) — copying API returns the number of bytes actually copied; the regular copy API handles ring wrap.
- [Microchip: TB3216, Overview, p. 5](https://ww1.microchip.com/downloads/en/Appnotes/TB3216-Getting-Started-with-USART-90003216B.pdf) — 8N1 framing. The demo's 2.777778 ms figure is `32 × 10 / 115200 × 1000`, assuming 32 on-wire bytes without gaps; it is arithmetic, not a timing measurement.

Maintained by [Ilai Ahronovitz](https://github.com/IlaiAhronovitz). Corrections are welcome through an issue with a synthetic reproducer and expected result.

Prepared with Codex and reviewed with Claude. The execution evidence records the actual local run; AI review is not hardware validation.

[MIT license](LICENSE) · Validated 6 December 2026 · Release v1.0.1
