# WiFi Throughput & Performance Test Automation Framework

A production-grade Python framework for automated WLAN performance testing. Automates throughput, latency, roaming, scan, and connection stability tests with iperf3 integration, SSH/serial DUT control, and HTML/CSV reporting.

## Architecture

```
+---------------------------------------------------------------------+
|                      Test Automation Host                            |
|                                                                     |
|  +------------------+    +------------------+   +-----------------+ |
|  |  Test Runner     |    |  Report Engine   |   | CLI / Scripts   | |
|  |  - discovery     |--->|  - HTML report   |<--| - run_full_suite| |
|  |  - orchestration |    |  - CSV export    |   | - quick_tput    | |
|  |  - pass/fail     |    |  - charts        |   +-----------------+ |
|  +--------+---------+    +------------------+                       |
|           |                                                         |
|  +--------v---------+    +------------------+                       |
|  |  Test Cases       |    |  Config (YAML)  |                       |
|  |  - throughput     |    |  - DUT settings  |                       |
|  |  - latency        |    |  - AP settings   |                       |
|  |  - scan           |    |  - thresholds    |                       |
|  |  - roaming        |    +------------------+                       |
|  |  - connection     |                                               |
|  |  - coexistence    |                                               |
|  |  - power save     |                                               |
|  |  - aggregation    |                                               |
|  +--------+----------+                                               |
|           |                                                         |
|  +--------v----------+   +------------------+                       |
|  |  iperf3 Wrapper   |   | DUT Controller   |                       |
|  |  - TCP/UDP        |   | - SSH (paramiko) |                       |
|  |  - JSON parsing   |   | - Serial         |                       |
|  |  - multi-stream   |   | - iw / iwconfig  |                       |
|  +-------------------+   +--------+---------+                       |
+-------------------------------------|-------------------------------+
                                      | SSH / Serial
                              +-------v--------+
                              |  Device Under  |
                              |  Test (DUT)    |
                              +-------+--------+
                                      | 802.11ax/ac
                              +-------v--------+
                              | Access Point   |
                              +----------------+
```

## Features

| Category | Tests |
|----------|-------|
| **Throughput** | TCP single/multi-stream, UDP variable packet size, UL/DL |
| **Latency** | Ping RTT stats, latency under iperf load, packet-size sweep |
| **Scan** | Scan time, scan completeness, hidden SSID detection |
| **Roaming** | Roam time between APs, data loss during roam |
| **Connection** | Association time, DHCP time, reconnect after AP restart, stability |
| **BT/WLAN Coexistence** | WiFi throughput during BT scan, A2DP + WiFi, BLE + WiFi latency, WiFi scan + BT HID |
| **Power Save** | DTIM power save, listen interval, PS transition timing, per-state current profiling |
| **Aggregation** | AMPDU throughput gain, BA window size impact, AMSDU performance, BA delivery efficiency |

## Installation

```bash
git clone https://github.com/Manaswini-wq/wifi-test-automation.git
cd wifi-test-automation
pip install -e .
```

## Configuration

Edit `configs/test_config.yaml`:
```yaml
dut:
  hostname: 192.168.1.100
  username: root
  wifi_interface: wlan0
access_point:
  ssid: TestNet_AX
  channel: 36
  bandwidth: 80
thresholds:
  tcp_throughput_mbps: 400
  max_latency_ms: 10
```

## Usage

```bash
# Full test suite
python scripts/run_full_suite.py --config configs/test_config.yaml

# Quick throughput test
python scripts/quick_throughput.py --config configs/test_config.yaml --duration 30

# Skip specific categories
python scripts/run_full_suite.py --config configs/test_config.yaml --skip coexistence power

# Run only coexistence + aggregation tests
python scripts/run_full_suite.py --config configs/test_config.yaml \
    --skip throughput latency scan roaming connection
```

## Sample Output

```
================================================================================
  WiFi Performance Test Suite - Results Summary
================================================================================
  Test                            Result    Value         Threshold   Status
  --------------------------------------------------------------------------
  TCP Throughput (1 stream)       PASS      487.3 Mbps   > 400 Mbps  [OK]
  TCP Throughput (4 streams)      PASS      612.8 Mbps   > 500 Mbps  [OK]
  UDP Throughput (1400B)          PASS      423.1 Mbps   > 350 Mbps  [OK]
  Ping RTT (average)             PASS        2.4 ms     < 10  ms    [OK]
  Latency Under Load             PASS        8.7 ms     < 50  ms    [OK]
  Scan Time                      PASS        1.2 s      <  3  s     [OK]
  Association Time               PASS        0.8 s      <  2  s     [OK]
  Roaming Time                   FAIL      320.0 ms     < 150 ms    [FAIL]
  Coex: WiFi + BT Scan           PASS      385.2 Mbps   > 300 Mbps  [OK]
  Coex: WiFi + BT A2DP           PASS      248.1 Mbps   > 240 Mbps  [OK]
  DTIM PS: Sleep Duty Cycle      PASS       82.3 %      >  70 %     [OK]
  AMPDU: Default Config          PASS      487.3 Mbps   > 400 Mbps  [OK]
  BA Delivery Efficiency         PASS       97.8 %      >  95 %     [OK]
  --------------------------------------------------------------------------
  Total: 13 | Passed: 12 | Failed: 1 | Skipped: 0
================================================================================
```

## Thresholds

| Metric | WiFi 5 (11ac) | WiFi 6 (11ax) | Unit |
|--------|---------------|---------------|------|
| TCP Throughput (1x1) | > 250 | > 400 | Mbps |
| UDP Throughput | > 200 | > 350 | Mbps |
| Ping Latency (avg) | < 15 | < 10 | ms |
| Scan Time | < 5 | < 3 | s |
| Association Time | < 3 | < 2 | s |
| Roaming Time | < 300 | < 150 | ms |

## License

MIT License - Copyright (c) 2026 Manaswini
