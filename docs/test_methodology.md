# WLAN Performance Test Methodology

## 1. Test Environment Setup

### Topology
```
  [Test Host] ---- Ethernet ---- [Access Point] ---- 802.11ax ---- [DUT]
       |                              |
       +--- iperf3 server             +--- Channel 36, 80 MHz BW
       +--- Test framework            +--- WPA2-PSK
       +--- Report generation
```

### Requirements
- Test host and AP on the same wired network (Ethernet)
- DUT connected to AP via WiFi
- iperf3 installed on both host and DUT
- SSH access from host to DUT

## 2. Test Categories

### 2.1 Throughput Tests

**TCP Throughput**
- Metric: Bits per second transferred over TCP
- Tool: iperf3 with JSON output
- Configurations: 1-stream, 4-stream, uplink, downlink
- Duration: 30 seconds minimum for stable measurement
- Measurement: Use `sum_received.bits_per_second` from iperf3 JSON

**UDP Throughput**
- Metric: Bits per second, jitter, packet loss
- Tool: iperf3 in UDP mode
- Configurations: 512B, 1024B, 1400B packet sizes
- Duration: 30 seconds
- Measurement: `sum.bits_per_second`, `sum.jitter_ms`, `sum.lost_percent`

### 2.2 Latency Tests

**Idle Ping**
- Metric: RTT min/avg/max/mdev
- Tool: Linux ping utility
- Configuration: 100 packets, 100ms interval
- Measurement: Parse `rtt min/avg/max/mdev` line

**Latency Under Load**
- Metric: RTT while TCP traffic is running
- Procedure: Start iperf3 background, then run ping
- Purpose: Measure bufferbloat and QoS behavior

### 2.3 Scan Tests

**Scan Time**
- Metric: Time from scan trigger to results available
- Tool: `iw dev wlan0 scan`
- Configuration: 5 iterations, average reported
- Purpose: Validate scan performance for fast AP discovery

### 2.4 Roaming Tests

**Roaming Time**
- Metric: Time from disconnect to reassociation
- Procedure: Disconnect, measure time to reconnect
- Purpose: Validate fast BSS transition capability

### 2.5 Connection Tests

**Association Time**
- Metric: Time from connect command to associated state
- Procedure: Disconnect, reconnect, measure

**DHCP Time**
- Metric: Time to acquire IP address via DHCP
- Procedure: Release lease, request new, measure

**Stability**
- Metric: Connection uptime percentage over test duration
- Procedure: Periodic ping + status checks over 5+ minutes

## 3. Pass/Fail Criteria

Thresholds are configured per WiFi standard in `test_config.yaml`.
A test passes if the measured value meets the threshold condition.

| Comparison | Meaning |
|-----------|---------|
| `>` threshold | Measured must exceed (throughput) |
| `<` threshold | Measured must be below (latency, time) |

## 4. Reporting

- **HTML**: Styled table with pass/fail highlighting, summary cards
- **CSV**: Machine-readable for trend analysis and CI integration
- **Charts**: Throughput bar charts and latency histograms (matplotlib)
- **Logs**: Detailed timestamped log file for debugging failures

## 5. Best Practices

1. **Warm-up**: Allow 5-10 seconds for WiFi link to stabilize before measuring
2. **Isolation**: Minimize other traffic on the test network
3. **Consistency**: Use fixed channel and bandwidth, disable band steering
4. **Repetition**: Run each test multiple times and report averages
5. **Environment**: Document distance, obstacles, and RF environment
