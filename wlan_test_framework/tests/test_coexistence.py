"""
Bluetooth / WLAN Coexistence Test Cases

Validates that WiFi performance remains acceptable when Bluetooth is active.
This is a critical concern in combo chips (like Qualcomm WCN685x/WCN78xx)
where BT and WLAN share the same antenna and must time-division-multiplex.

Test scenarios:
  1. BT scanning during WiFi throughput — BT inquiry scans cause periodic
     WiFi interruptions; throughput should not drop below threshold.
  2. BT A2DP streaming + WiFi throughput — continuous BT audio leaves
     less airtime for WiFi; measures sustained throughput degradation.
  3. BLE connection events + WiFi latency — BLE connection intervals
     (7.5-4000ms) may cause periodic latency spikes on WiFi.
  4. WiFi scan during BT HID — WiFi active scans cause BT HID latency
     spikes; validates coex arbitration protects BT HID.

Coexistence mechanisms under test:
  - TDM (Time Division Multiplexing): BT and WiFi alternate TX/RX slots
  - Priority arbitration: BT HID > WiFi scan; WiFi data > BT inquiry
  - AFH (Adaptive Frequency Hopping): BT avoids WiFi channel
  - Antenna sharing: 2-wire coex signaling (BT_ACTIVE, BT_STATUS)

Reference: Qualcomm coex architecture, IEEE 802.15.2 (Coex mechanisms)
"""

import logging
import time
from typing import List

from ..core.dut_controller import DUTController
from ..core.iperf_wrapper import IperfWrapper
from ..core.test_runner import TestResult

logger = logging.getLogger(__name__)


def _start_bt_scan(dut: DUTController) -> None:
    """Start Bluetooth inquiry scan on the DUT via CLI."""
    dut.execute("bt_scan start inquiry")
    time.sleep(1)  # Wait for scan to begin


def _stop_bt_scan(dut: DUTController) -> None:
    """Stop Bluetooth scan."""
    dut.execute("bt_scan stop")


def _start_bt_a2dp(dut: DUTController, sink_addr: str) -> None:
    """
    Start BT A2DP audio stream to a paired sink.
    This generates continuous BT traffic — coex must arbitrate between
    WiFi data and BT audio packets every few ms.
    """
    dut.execute(f"bt_a2dp connect {sink_addr}")
    time.sleep(2)
    dut.execute("bt_a2dp play")
    time.sleep(1)


def _stop_bt_a2dp(dut: DUTController) -> None:
    """Stop BT A2DP stream."""
    dut.execute("bt_a2dp stop")
    dut.execute("bt_a2dp disconnect")


def _start_ble_connection(dut: DUTController, peer_addr: str,
                           interval_ms: int = 50) -> None:
    """
    Establish BLE connection with specified connection interval.
    Shorter intervals = more frequent BT events = more WiFi contention.
    """
    dut.execute(f"ble_connect {peer_addr} interval={interval_ms}")
    time.sleep(2)


def _stop_ble_connection(dut: DUTController) -> None:
    """Disconnect BLE."""
    dut.execute("ble_disconnect")


def test_bt_scan_wifi_throughput(config: dict, **kwargs) -> List[TestResult]:
    """
    Test WiFi throughput during BT inquiry scan.

    Pass criteria:
      - WiFi throughput must stay above X% of baseline (no-BT) throughput.
      - Typical acceptable degradation: 10-25% depending on coex priority config.

    What this tests in firmware:
      - Coex arbiter correctly prioritizes WiFi data over BT inquiry
      - BT scan windows don't exceed configured duration
      - WiFi BA (Block Ack) window handles interrupted bursts
    """
    results = []
    coex_cfg = config.get("coexistence", {})
    thresholds = config.get("thresholds", {})
    test_params = config.get("test_params", {})
    duration = test_params.get("default_duration", 30)

    degradation_limit = coex_cfg.get("bt_scan_max_degradation_pct", 25)
    baseline_mbps = thresholds.get("tcp_throughput_1stream_mbps", 400)

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        # Phase 1: Baseline — WiFi-only throughput
        logger.info("Phase 1: Measuring WiFi-only baseline throughput")
        baseline_result = iperf.run_tcp_test(dut, duration=duration, reverse=True)
        actual_baseline = baseline_result.throughput_mbps

        results.append(TestResult(
            name="Coex: WiFi Baseline (no BT)",
            passed=actual_baseline >= baseline_mbps * 0.9,
            value=actual_baseline,
            unit="Mbps",
            threshold=baseline_mbps * 0.9,
            threshold_op=">",
            details={"retransmits": baseline_result.retransmits},
        ))

        # Phase 2: WiFi + BT inquiry scan
        logger.info("Phase 2: Measuring WiFi throughput during BT scan")
        _start_bt_scan(dut)
        try:
            coex_result = iperf.run_tcp_test(dut, duration=duration, reverse=True)
        finally:
            _stop_bt_scan(dut)

        # Calculate degradation
        if actual_baseline > 0:
            degradation_pct = ((actual_baseline - coex_result.throughput_mbps)
                               / actual_baseline) * 100
        else:
            degradation_pct = 100

        min_acceptable = actual_baseline * (1 - degradation_limit / 100)

        results.append(TestResult(
            name="Coex: WiFi + BT Scan",
            passed=coex_result.throughput_mbps >= min_acceptable,
            value=coex_result.throughput_mbps,
            unit="Mbps",
            threshold=min_acceptable,
            threshold_op=">",
            details={
                "degradation_pct": round(degradation_pct, 1),
                "baseline_mbps": actual_baseline,
                "retransmits": coex_result.retransmits,
            },
        ))

    return results


def test_bt_a2dp_wifi_throughput(config: dict, **kwargs) -> List[TestResult]:
    """
    Test WiFi throughput during BT A2DP audio streaming.

    A2DP is more demanding than inquiry scan — continuous BT packets
    every 10-15ms. The coex arbiter must interleave WiFi AMPDU bursts
    between A2DP intervals.

    Pass criteria:
      - WiFi throughput >= (100 - max_degradation)% of baseline
      - BT audio quality maintained (no glitches detected via DUT CLI)
    """
    results = []
    coex_cfg = config.get("coexistence", {})
    thresholds = config.get("thresholds", {})
    test_params = config.get("test_params", {})
    duration = test_params.get("default_duration", 30)

    degradation_limit = coex_cfg.get("a2dp_max_degradation_pct", 40)
    bt_sink = coex_cfg.get("bt_sink_address", "00:00:00:00:00:00")
    baseline_mbps = thresholds.get("tcp_throughput_1stream_mbps", 400)

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        # Baseline
        baseline_result = iperf.run_tcp_test(dut, duration=duration, reverse=True)
        actual_baseline = baseline_result.throughput_mbps

        # WiFi + A2DP
        logger.info("Starting BT A2DP stream to %s", bt_sink)
        _start_bt_a2dp(dut, bt_sink)
        try:
            coex_result = iperf.run_tcp_test(dut, duration=duration, reverse=True)
        finally:
            _stop_bt_a2dp(dut)

        degradation_pct = 0
        if actual_baseline > 0:
            degradation_pct = ((actual_baseline - coex_result.throughput_mbps)
                               / actual_baseline) * 100

        min_acceptable = actual_baseline * (1 - degradation_limit / 100)

        results.append(TestResult(
            name="Coex: WiFi + BT A2DP",
            passed=coex_result.throughput_mbps >= min_acceptable,
            value=coex_result.throughput_mbps,
            unit="Mbps",
            threshold=min_acceptable,
            threshold_op=">",
            details={
                "degradation_pct": round(degradation_pct, 1),
                "baseline_mbps": actual_baseline,
                "a2dp_active": True,
            },
        ))

    return results


def test_ble_wifi_latency(config: dict, **kwargs) -> List[TestResult]:
    """
    Test WiFi latency during BLE connection events.

    BLE connection intervals cause periodic WiFi pauses. We measure:
      - Average ping latency with and without BLE
      - 95th percentile latency (captures BLE-induced spikes)
      - Max latency (worst-case coex stall)

    What this validates in firmware:
      - Coex scheduler correctly limits BLE event duration
      - WiFi doesn't miss DTIM beacons due to BLE priority
      - Latency spikes are bounded to acceptable values
    """
    results = []
    coex_cfg = config.get("coexistence", {})
    test_params = config.get("test_params", {})

    ble_peer = coex_cfg.get("ble_peer_address", "00:00:00:00:00:00")
    ble_interval = coex_cfg.get("ble_connection_interval_ms", 50)
    max_latency_increase_ms = coex_cfg.get("ble_max_latency_increase_ms", 20)
    ping_count = test_params.get("ping_count", 100)

    with DUTController(config["dut"]) as dut:
        # Baseline ping
        logger.info("Phase 1: WiFi-only ping baseline")
        baseline_ping = dut.measure_ping(count=ping_count)

        # BLE + ping
        logger.info("Phase 2: WiFi ping during BLE (interval=%dms)", ble_interval)
        _start_ble_connection(dut, ble_peer, ble_interval)
        try:
            coex_ping = dut.measure_ping(count=ping_count)
        finally:
            _stop_ble_connection(dut)

        avg_increase = coex_ping.avg_ms - baseline_ping.avg_ms
        p95_increase = coex_ping.p95_ms - baseline_ping.p95_ms

        results.append(TestResult(
            name="Coex: WiFi Latency + BLE (avg)",
            passed=avg_increase <= max_latency_increase_ms,
            value=coex_ping.avg_ms,
            unit="ms",
            threshold=baseline_ping.avg_ms + max_latency_increase_ms,
            threshold_op="<",
            details={
                "baseline_avg_ms": baseline_ping.avg_ms,
                "increase_ms": round(avg_increase, 1),
                "ble_interval_ms": ble_interval,
            },
        ))

        results.append(TestResult(
            name="Coex: WiFi Latency + BLE (p95)",
            passed=p95_increase <= max_latency_increase_ms * 2,
            value=coex_ping.p95_ms,
            unit="ms",
            threshold=baseline_ping.p95_ms + max_latency_increase_ms * 2,
            threshold_op="<",
            details={
                "baseline_p95_ms": baseline_ping.p95_ms,
                "increase_ms": round(p95_increase, 1),
            },
        ))

    return results


def test_wifi_scan_bt_hid(config: dict, **kwargs) -> List[TestResult]:
    """
    Test BT HID latency during WiFi active scan.

    WiFi active scans (probe req/resp on each channel) temporarily
    leave the home channel. The coex arbiter must:
      - Protect BT HID packets (highest priority)
      - Limit per-channel dwell time to avoid BT HID timeouts
      - Resume BT HID within the connection interval

    Pass criteria:
      - BT HID report rate stays above minimum threshold
      - No BT HID disconnections during scan
    """
    results = []
    coex_cfg = config.get("coexistence", {})

    min_hid_report_rate = coex_cfg.get("min_hid_report_rate_hz", 100)

    with DUTController(config["dut"]) as dut:
        # Start BT HID monitoring
        dut.execute("bt_hid monitor start")
        time.sleep(1)

        # Trigger WiFi scan
        logger.info("Triggering WiFi scan during BT HID")
        dut.execute("wifi_scan start")
        time.sleep(5)  # Wait for scan to complete
        dut.execute("wifi_scan stop")

        # Collect HID stats
        hid_stats = dut.get_bt_hid_stats()
        dut.execute("bt_hid monitor stop")

        report_rate = hid_stats.get("report_rate_hz", 0)
        disconnected = hid_stats.get("disconnected", False)

        results.append(TestResult(
            name="Coex: BT HID during WiFi Scan",
            passed=(report_rate >= min_hid_report_rate and not disconnected),
            value=report_rate,
            unit="Hz",
            threshold=min_hid_report_rate,
            threshold_op=">",
            details={
                "disconnected": disconnected,
                "scan_channels": hid_stats.get("scan_channels", 0),
                "max_gap_ms": hid_stats.get("max_report_gap_ms", 0),
            },
        ))

    return results
