"""
Latency Test Cases

Measures ping RTT and latency behavior under various conditions:
- Idle ping (baseline latency)
- Ping under iperf3 load (latency degradation)
- Latency vs packet size characterization
"""

import logging
import re
import time
from typing import Dict, List, Optional

from ..core.dut_controller import DUTController
from ..core.iperf_wrapper import IperfWrapper
from ..core.test_runner import TestResult

logger = logging.getLogger(__name__)


def _parse_ping_output(output: str) -> Dict[str, float]:
    """
    Parse ping statistics from standard Linux ping output.

    Example:
        rtt min/avg/max/mdev = 1.234/2.456/5.678/0.890 ms

    Returns:
        Dict with keys: min, avg, max, mdev (all in ms)
    """
    stats = {"min": 0.0, "avg": 0.0, "max": 0.0, "mdev": 0.0,
             "loss_pct": 0.0, "packets_sent": 0, "packets_recv": 0}

    # Parse RTT statistics
    rtt_match = re.search(
        r"rtt min/avg/max/mdev = ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)",
        output
    )
    if rtt_match:
        stats["min"] = float(rtt_match.group(1))
        stats["avg"] = float(rtt_match.group(2))
        stats["max"] = float(rtt_match.group(3))
        stats["mdev"] = float(rtt_match.group(4))

    # Parse packet loss
    loss_match = re.search(r"(\d+)% packet loss", output)
    if loss_match:
        stats["loss_pct"] = float(loss_match.group(1))

    # Parse packet counts
    pkt_match = re.search(r"(\d+) packets transmitted, (\d+) received", output)
    if pkt_match:
        stats["packets_sent"] = int(pkt_match.group(1))
        stats["packets_recv"] = int(pkt_match.group(2))

    return stats


def test_ping_latency(config: dict, **kwargs) -> List[TestResult]:
    """
    Test idle ping latency to the access point / gateway.

    Measures RTT min/avg/max over configurable packet count.
    """
    results = []
    thresholds = config.get("thresholds", {})
    test_params = config.get("test_params", {})
    ping_count = test_params.get("ping_count", 100)
    ping_interval = test_params.get("ping_interval", 0.1)
    ap_ip = config.get("access_point", {}).get("ip", "192.168.1.1")

    avg_threshold = thresholds.get("ping_avg_ms", 10)
    max_threshold = thresholds.get("ping_max_ms", 50)

    with DUTController(config["dut"]) as dut:
        logger.info("Running ping test: %d packets to %s", ping_count, ap_ip)

        out, _, _ = dut.execute(
            f"ping -c {ping_count} -i {ping_interval} {ap_ip}",
            timeout=int(ping_count * ping_interval) + 30
        )

        stats = _parse_ping_output(out)
        logger.info("Ping stats: min=%.1f avg=%.1f max=%.1f mdev=%.1f ms",
                     stats["min"], stats["avg"], stats["max"], stats["mdev"])

        results.append(TestResult(
            name="Ping RTT (average)",
            passed=stats["avg"] <= avg_threshold,
            value=stats["avg"],
            unit="ms",
            threshold=avg_threshold,
            threshold_op="<",
            details=stats,
        ))

        results.append(TestResult(
            name="Ping RTT (max)",
            passed=stats["max"] <= max_threshold,
            value=stats["max"],
            unit="ms",
            threshold=max_threshold,
            threshold_op="<",
        ))

    return results


def test_latency_under_load(config: dict, **kwargs) -> TestResult:
    """
    Test latency while running iperf3 TCP traffic.

    This measures how much latency degrades when the WiFi link is
    saturated — an important metric for gaming, VoIP, and real-time
    applications.
    """
    thresholds = config.get("thresholds", {})
    load_threshold = thresholds.get("latency_under_load_ms", 50)
    ap_ip = config.get("access_point", {}).get("ip", "192.168.1.1")

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        # Start iperf3 in background on DUT
        logger.info("Starting background iperf3 traffic...")
        dut.execute(
            f"iperf3 -c {iperf.server_ip} -p {iperf.port} -t 20 -R &",
            timeout=5
        )

        # Wait for traffic to stabilize
        time.sleep(3)

        # Run ping concurrently with iperf traffic
        logger.info("Running ping under load...")
        out, _, _ = dut.execute(
            f"ping -c 50 -i 0.2 {ap_ip}",
            timeout=30
        )

        stats = _parse_ping_output(out)
        logger.info("Latency under load: avg=%.1f ms, max=%.1f ms",
                     stats["avg"], stats["max"])

        # Wait for background iperf to finish
        time.sleep(5)

        return TestResult(
            name="Latency Under Load",
            passed=stats["avg"] <= load_threshold,
            value=stats["avg"],
            unit="ms",
            threshold=load_threshold,
            threshold_op="<",
            details=stats,
        )
