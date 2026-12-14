"""
iperf3 Wrapper

Programmatic control of iperf3 for throughput and latency testing.
Supports TCP/UDP, uplink/downlink, single/multi-stream, and parses
the JSON output for structured results.
"""

import json
import logging
import subprocess
import time
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass
class IperfResult:
    """Parsed iperf3 test result."""
    throughput_mbps: float = 0.0
    jitter_ms: float = 0.0
    packet_loss_pct: float = 0.0
    retransmits: int = 0
    duration_s: float = 0.0
    protocol: str = "TCP"
    direction: str = "downlink"
    streams: int = 1
    intervals: List[float] = field(default_factory=list)
    raw_json: dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.throughput_mbps > 0


class IperfWrapper:
    """Controls iperf3 server and client for throughput measurement."""

    def __init__(self, config: dict):
        self.server_ip = config.get("server_ip", "192.168.1.50")
        self.port = config.get("port", 5201)
        self.binary = config.get("binary_path", "iperf3")

    def run_tcp_test(
        self,
        dut_controller,
        duration: int = 30,
        streams: int = 1,
        reverse: bool = False,
    ) -> IperfResult:
        """
        Run a TCP throughput test.

        Args:
            dut_controller: Connected DUT controller for remote execution
            duration: Test duration in seconds
            streams: Number of parallel TCP streams
            reverse: If True, server sends to client (downlink from DUT perspective)

        Returns:
            IperfResult with throughput and retransmit data
        """
        direction = "downlink" if reverse else "uplink"
        logger.info("Starting TCP %s test (%d streams, %ds)",
                     direction, streams, duration)

        cmd = (
            f"{self.binary} -c {self.server_ip} -p {self.port} "
            f"-t {duration} -P {streams} -J"
        )
        if reverse:
            cmd += " -R"

        out, err, exit_code = dut_controller.execute(cmd, timeout=duration + 30)

        if exit_code != 0:
            logger.error("iperf3 failed: %s", err)
            return IperfResult(protocol="TCP", direction=direction, streams=streams)

        return self._parse_tcp_result(out, direction, streams)

    def run_udp_test(
        self,
        dut_controller,
        duration: int = 30,
        bandwidth: str = "0",
        packet_size: int = 1400,
        reverse: bool = False,
    ) -> IperfResult:
        """
        Run a UDP throughput test.

        Args:
            dut_controller: Connected DUT controller
            duration: Test duration in seconds
            bandwidth: Target bandwidth (0 = unlimited)
            packet_size: UDP packet size in bytes
            reverse: If True, server sends to client

        Returns:
            IperfResult with throughput, jitter, and packet loss
        """
        direction = "downlink" if reverse else "uplink"
        logger.info("Starting UDP %s test (pkt=%dB, %ds)",
                     direction, packet_size, duration)

        cmd = (
            f"{self.binary} -c {self.server_ip} -p {self.port} "
            f"-u -t {duration} -b {bandwidth} -l {packet_size} -J"
        )
        if reverse:
            cmd += " -R"

        out, err, exit_code = dut_controller.execute(cmd, timeout=duration + 30)

        if exit_code != 0:
            logger.error("iperf3 UDP failed: %s", err)
            return IperfResult(protocol="UDP", direction=direction)

        return self._parse_udp_result(out, direction, packet_size)

    def start_server_local(self) -> Optional[subprocess.Popen]:
        """Start a local iperf3 server for receiving DUT traffic."""
        logger.info("Starting local iperf3 server on port %d", self.port)
        try:
            proc = subprocess.Popen(
                [self.binary, "-s", "-p", str(self.port), "-J"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            time.sleep(1)
            if proc.poll() is not None:
                logger.error("iperf3 server failed to start")
                return None
            logger.info("iperf3 server running (PID=%d)", proc.pid)
            return proc
        except FileNotFoundError:
            logger.error("iperf3 binary not found: %s", self.binary)
            return None

    @staticmethod
    def stop_server(proc: subprocess.Popen) -> None:
        """Stop a local iperf3 server."""
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
            logger.info("iperf3 server stopped")

    def _parse_tcp_result(self, json_str: str, direction: str,
                          streams: int) -> IperfResult:
        """Parse iperf3 TCP JSON output."""
        result = IperfResult(protocol="TCP", direction=direction, streams=streams)

        try:
            data = json.loads(json_str)
            result.raw_json = data
        except json.JSONDecodeError:
            logger.error("Failed to parse iperf3 JSON output")
            return result

        try:
            end = data.get("end", {})
            sum_sent = end.get("sum_sent", {})
            sum_received = end.get("sum_received", {})

            # Use received throughput for accuracy
            bits_per_second = sum_received.get("bits_per_second", 0)
            result.throughput_mbps = bits_per_second / 1_000_000
            result.retransmits = sum_sent.get("retransmits", 0)
            result.duration_s = sum_received.get("seconds", 0)

            # Extract per-interval throughput for trend analysis
            for interval in data.get("intervals", []):
                bps = interval.get("sum", {}).get("bits_per_second", 0)
                result.intervals.append(bps / 1_000_000)

        except (KeyError, TypeError) as e:
            logger.error("Error parsing TCP result: %s", e)

        logger.info("TCP %s: %.1f Mbps (retransmits=%d)",
                     direction, result.throughput_mbps, result.retransmits)
        return result

    def _parse_udp_result(self, json_str: str, direction: str,
                          packet_size: int) -> IperfResult:
        """Parse iperf3 UDP JSON output."""
        result = IperfResult(protocol="UDP", direction=direction)

        try:
            data = json.loads(json_str)
            result.raw_json = data
        except json.JSONDecodeError:
            logger.error("Failed to parse iperf3 UDP JSON output")
            return result

        try:
            end = data.get("end", {})
            udp_sum = end.get("sum", {})

            result.throughput_mbps = udp_sum.get("bits_per_second", 0) / 1_000_000
            result.jitter_ms = udp_sum.get("jitter_ms", 0)
            result.packet_loss_pct = udp_sum.get("lost_percent", 0)
            result.duration_s = udp_sum.get("seconds", 0)

        except (KeyError, TypeError) as e:
            logger.error("Error parsing UDP result: %s", e)

        logger.info("UDP %s: %.1f Mbps (jitter=%.2fms, loss=%.2f%%)",
                     direction, result.throughput_mbps,
                     result.jitter_ms, result.packet_loss_pct)
        return result
