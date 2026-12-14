"""
Throughput Test Cases

Measures TCP and UDP throughput using iperf3 in various configurations:
- TCP single-stream and multi-stream
- UDP with varying packet sizes
- Uplink and downlink directions
"""

import logging
from typing import List

from ..core.dut_controller import DUTController
from ..core.iperf_wrapper import IperfWrapper
from ..core.test_runner import TestResult

logger = logging.getLogger(__name__)


def test_tcp_throughput(config: dict, **kwargs) -> List[TestResult]:
    """
    Run TCP throughput tests with configurable stream counts.

    Tests both single-stream and multi-stream TCP throughput in both
    uplink and downlink directions. Results are compared against
    per-standard thresholds from config.
    """
    results = []
    thresholds = config.get("thresholds", {})
    test_params = config.get("test_params", {})
    duration = test_params.get("default_duration", 30)
    stream_counts = test_params.get("tcp_streams", [1, 4])

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        for streams in stream_counts:
            # Downlink test (server -> DUT)
            result = iperf.run_tcp_test(
                dut, duration=duration, streams=streams, reverse=True
            )

            thresh_key = f"tcp_throughput_{streams}stream_mbps"
            threshold = thresholds.get(thresh_key,
                                       thresholds.get("tcp_throughput_1stream_mbps", 400))

            results.append(TestResult(
                name=f"TCP Throughput DL ({streams} stream{'s' if streams > 1 else ''})",
                passed=result.throughput_mbps >= threshold,
                value=result.throughput_mbps,
                unit="Mbps",
                threshold=threshold,
                threshold_op=">",
                details={
                    "retransmits": result.retransmits,
                    "intervals": result.intervals,
                },
            ))

            # Uplink test (DUT -> server)
            result = iperf.run_tcp_test(
                dut, duration=duration, streams=streams, reverse=False
            )

            results.append(TestResult(
                name=f"TCP Throughput UL ({streams} stream{'s' if streams > 1 else ''})",
                passed=result.throughput_mbps >= threshold * 0.8,  # UL typically lower
                value=result.throughput_mbps,
                unit="Mbps",
                threshold=threshold * 0.8,
                threshold_op=">",
                details={"retransmits": result.retransmits},
            ))

    return results


def test_udp_throughput(config: dict, **kwargs) -> List[TestResult]:
    """
    Run UDP throughput tests with varying packet sizes.

    Tests UDP throughput at different packet sizes to characterize
    the impact of per-packet overhead on throughput.
    """
    results = []
    thresholds = config.get("thresholds", {})
    test_params = config.get("test_params", {})
    duration = test_params.get("default_duration", 30)
    packet_sizes = test_params.get("udp_packet_sizes", [512, 1024, 1400])
    udp_threshold = thresholds.get("udp_throughput_mbps", 350)

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        for pkt_size in packet_sizes:
            result = iperf.run_udp_test(
                dut, duration=duration, packet_size=pkt_size, reverse=True
            )

            # Scale threshold by packet size (smaller packets = less throughput)
            scaled_threshold = udp_threshold * (pkt_size / 1400)

            results.append(TestResult(
                name=f"UDP Throughput ({pkt_size}B)",
                passed=result.throughput_mbps >= scaled_threshold,
                value=result.throughput_mbps,
                unit="Mbps",
                threshold=scaled_threshold,
                threshold_op=">",
                details={
                    "jitter_ms": result.jitter_ms,
                    "packet_loss_pct": result.packet_loss_pct,
                    "packet_size": pkt_size,
                },
            ))

    return results
