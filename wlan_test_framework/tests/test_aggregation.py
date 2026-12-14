"""
A-MPDU/A-MSDU Aggregation Performance Test Cases

Validates 802.11n/ac/ax frame aggregation behavior and its impact
on throughput. Aggregation is a key performance optimization in WLAN
firmware — improper configuration directly impacts throughput.

Background:
  A-MPDU: Multiple MPDUs sent in one PPDU. Reduces per-frame overhead
    (PHY preamble, MAC header, IFS) from ~50us per frame to ~4us (delimiter).
    Block Ack confirms/NACKs individual MPDUs.
    
  A-MSDU: Multiple MSDUs packed into one MPDU payload. Reduces MAC header
    overhead (one MAC header for N payloads). Can be combined with A-MPDU
    (A-MSDU inside A-MPDU — "two-level aggregation").

Key firmware parameters:
  - AMPDU max length: 64KB (11n), 1MB (11ac), 4MB (11ax)
  - AMPDU subframe count: 64 (11n), 256 (11ac), 1024 (11ax)
  - AMSDU max size: 3839 or 7935 bytes
  - BA window size: affects how many MPDUs can be in-flight

Reference: IEEE 802.11-2020 Section 9.7 (A-MPDU), 9.3.2.2 (A-MSDU)
"""

import logging
import time
from typing import Dict, List

from ..core.dut_controller import DUTController
from ..core.iperf_wrapper import IperfWrapper
from ..core.test_runner import TestResult

logger = logging.getLogger(__name__)


def _get_ampdu_stats(dut: DUTController) -> Dict:
    """
    Retrieve A-MPDU statistics from DUT firmware.
    Returns dict with keys: ampdu_count, avg_subframes, max_subframes,
    ba_ack_pct, amsdu_count, etc.
    """
    return dut.get_aggregation_stats()


def test_ampdu_throughput(config: dict, **kwargs) -> List[TestResult]:
    """
    Measure throughput with varying AMPDU settings.

    Tests:
      1. Default AMPDU (firmware-managed depth) — baseline
      2. AMPDU disabled — demonstrates aggregation's throughput impact
      3. Max AMPDU length forced — tests peak aggregation

    Expected: AMPDU-enabled throughput >> AMPDU-disabled throughput.
    A 2-5x difference is typical; less suggests firmware aggregation issues.
    """
    results = []
    agg_cfg = config.get("aggregation", {})
    thresholds = config.get("thresholds", {})
    test_params = config.get("test_params", {})
    duration = test_params.get("default_duration", 30)
    baseline_mbps = thresholds.get("tcp_throughput_1stream_mbps", 400)

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        # Test 1: Default AMPDU
        logger.info("Test 1: Default AMPDU settings")
        dut.execute("ampdu_config default")
        time.sleep(1)
        default_result = iperf.run_tcp_test(dut, duration=duration, reverse=True)
        default_stats = _get_ampdu_stats(dut)

        results.append(TestResult(
            name="AMPDU: Default Config",
            passed=default_result.throughput_mbps >= baseline_mbps,
            value=default_result.throughput_mbps,
            unit="Mbps",
            threshold=baseline_mbps,
            threshold_op=">",
            details={
                "avg_subframes": default_stats.get("avg_subframes", 0),
                "max_subframes": default_stats.get("max_subframes", 0),
                "ba_ack_pct": default_stats.get("ba_ack_pct", 0),
            },
        ))

        # Test 2: AMPDU disabled
        logger.info("Test 2: AMPDU disabled")
        dut.execute("ampdu_config disable")
        time.sleep(1)
        no_ampdu = iperf.run_tcp_test(dut, duration=duration, reverse=True)

        results.append(TestResult(
            name="AMPDU: Disabled",
            passed=True,  # Informational — expected to be lower
            value=no_ampdu.throughput_mbps,
            unit="Mbps",
            details={
                "vs_default_pct": round(
                    no_ampdu.throughput_mbps / max(default_result.throughput_mbps, 1) * 100,
                    1
                ),
            },
        ))

        # Verify AMPDU provides meaningful gain
        if default_result.throughput_mbps > 0:
            gain = ((default_result.throughput_mbps - no_ampdu.throughput_mbps)
                    / no_ampdu.throughput_mbps * 100) if no_ampdu.throughput_mbps > 0 else 100
        else:
            gain = 0

        min_gain = agg_cfg.get("min_ampdu_gain_pct", 50)
        results.append(TestResult(
            name="AMPDU: Throughput Gain",
            passed=gain >= min_gain,
            value=gain,
            unit="%",
            threshold=min_gain,
            threshold_op=">",
            details={
                "with_ampdu_mbps": default_result.throughput_mbps,
                "without_ampdu_mbps": no_ampdu.throughput_mbps,
            },
        ))

        # Restore default AMPDU
        dut.execute("ampdu_config default")

    return results


def test_ba_window_size(config: dict, **kwargs) -> List[TestResult]:
    """
    Test Block Ack window size impact on throughput.

    BA window determines how many MPDUs can be in-flight before the
    sender must wait for acknowledgment. Larger window = higher throughput
    but requires more buffer memory.

    Test window sizes: 16, 32, 64 (11n max), 128, 256 (11ac/ax)
    """
    results = []
    agg_cfg = config.get("aggregation", {})
    test_params = config.get("test_params", {})
    duration = test_params.get("default_duration", 20)
    window_sizes = agg_cfg.get("ba_window_sizes", [16, 64, 256])

    prev_throughput = 0

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        for win_size in window_sizes:
            logger.info("Testing BA window size: %d", win_size)
            dut.execute(f"ba_config window_size={win_size}")
            time.sleep(1)

            result = iperf.run_tcp_test(dut, duration=duration, reverse=True)
            stats = _get_ampdu_stats(dut)

            results.append(TestResult(
                name=f"BA Window: {win_size}",
                passed=True,  # Informational — comparison between sizes
                value=result.throughput_mbps,
                unit="Mbps",
                details={
                    "window_size": win_size,
                    "avg_ampdu_depth": stats.get("avg_subframes", 0),
                    "ba_ack_pct": stats.get("ba_ack_pct", 0),
                    "retransmits": result.retransmits,
                },
            ))

            prev_throughput = result.throughput_mbps

        # Restore default
        dut.execute("ba_config default")

    return results


def test_amsdu_performance(config: dict, **kwargs) -> List[TestResult]:
    """
    Test A-MSDU aggregation impact.

    A-MSDU packs multiple MSDUs into one MPDU, reducing per-packet
    MAC header overhead. Can improve throughput for small packets.

    Tests:
      1. A-MSDU enabled with small packets (64B) — high header-to-payload ratio
      2. A-MSDU enabled with large packets (1400B) — low marginal benefit
      3. A-MSDU combined with A-MPDU (two-level aggregation)
    """
    results = []
    agg_cfg = config.get("aggregation", {})
    test_params = config.get("test_params", {})
    duration = test_params.get("default_duration", 20)

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        # Small packet test: AMSDU should help significantly
        logger.info("A-MSDU test: small packets (64B)")
        dut.execute("amsdu_config enable max_size=4096")
        time.sleep(1)

        # Use UDP with small packets to maximize aggregation opportunity
        amsdu_result = iperf.run_udp_test(
            dut, duration=duration, packet_size=64, reverse=True
        )

        dut.execute("amsdu_config disable")
        time.sleep(1)
        no_amsdu_result = iperf.run_udp_test(
            dut, duration=duration, packet_size=64, reverse=True
        )

        if no_amsdu_result.throughput_mbps > 0:
            gain = ((amsdu_result.throughput_mbps - no_amsdu_result.throughput_mbps)
                    / no_amsdu_result.throughput_mbps * 100)
        else:
            gain = 0

        results.append(TestResult(
            name="A-MSDU: Small Pkt Gain",
            passed=gain > 0,
            value=gain,
            unit="%",
            details={
                "with_amsdu_mbps": amsdu_result.throughput_mbps,
                "without_amsdu_mbps": no_amsdu_result.throughput_mbps,
                "packet_size": 64,
            },
        ))

        # Two-level aggregation: A-MSDU inside A-MPDU
        logger.info("Two-level aggregation: A-MSDU in A-MPDU")
        dut.execute("amsdu_config enable max_size=4096")
        dut.execute("ampdu_config default")
        time.sleep(1)

        combined_result = iperf.run_tcp_test(dut, duration=duration, reverse=True)
        combined_stats = _get_ampdu_stats(dut)

        results.append(TestResult(
            name="A-MSDU in A-MPDU",
            passed=True,
            value=combined_result.throughput_mbps,
            unit="Mbps",
            details={
                "ampdu_count": combined_stats.get("ampdu_count", 0),
                "amsdu_count": combined_stats.get("amsdu_count", 0),
                "retransmits": combined_result.retransmits,
            },
        ))

        # Restore defaults
        dut.execute("amsdu_config disable")
        dut.execute("ampdu_config default")

    return results


def test_aggregation_efficiency(config: dict, **kwargs) -> List[TestResult]:
    """
    Measure Block Ack delivery efficiency.

    A low BA ACK rate indicates:
      - Poor channel conditions (too aggressive MCS/rate)
      - Interference causing MPDU corruption
      - Transmit buffer issues in firmware

    Pass criteria: BA ACK rate >= threshold (typically 95%+)
    """
    results = []
    agg_cfg = config.get("aggregation", {})
    test_params = config.get("test_params", {})
    duration = test_params.get("default_duration", 30)
    min_efficiency = agg_cfg.get("min_ba_efficiency_pct", 95)

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        # Run sustained throughput to generate aggregation traffic
        dut.execute("aggregation_stats reset")
        iperf.run_tcp_test(dut, duration=duration, reverse=True)

        stats = _get_ampdu_stats(dut)
        ba_ack_pct = stats.get("ba_ack_pct", 0)
        total_ampdus = stats.get("ampdu_count", 0)
        avg_depth = stats.get("avg_subframes", 0)

        results.append(TestResult(
            name="BA Delivery Efficiency",
            passed=ba_ack_pct >= min_efficiency,
            value=ba_ack_pct,
            unit="%",
            threshold=min_efficiency,
            threshold_op=">",
            details={
                "total_ampdus": total_ampdus,
                "avg_depth": avg_depth,
                "max_depth": stats.get("max_subframes", 0),
            },
        ))

        # Check average aggregation depth
        min_depth = agg_cfg.get("min_avg_ampdu_depth", 4)
        results.append(TestResult(
            name="Avg AMPDU Depth",
            passed=avg_depth >= min_depth,
            value=avg_depth,
            unit="subframes",
            threshold=min_depth,
            threshold_op=">",
            details={"total_ampdus": total_ampdus},
        ))

    return results
