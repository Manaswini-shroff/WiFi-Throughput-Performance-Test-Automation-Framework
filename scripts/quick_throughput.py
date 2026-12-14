#!/usr/bin/env python3
"""
Quick Throughput Test

Runs a single TCP throughput test and prints the result.
Useful for quick validation during development.

Usage:
    python scripts/quick_throughput.py --config configs/test_config.yaml
    python scripts/quick_throughput.py --config configs/test_config.yaml --duration 60 --streams 4
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import yaml
from wlan_test_framework.core.dut_controller import DUTController
from wlan_test_framework.core.iperf_wrapper import IperfWrapper
from wlan_test_framework.utils.logger import setup_logging


def main():
    parser = argparse.ArgumentParser(description="Quick WiFi Throughput Test")
    parser.add_argument("--config", required=True, help="Config YAML path")
    parser.add_argument("--duration", type=int, default=30, help="Test duration (s)")
    parser.add_argument("--streams", type=int, default=1, help="TCP stream count")
    parser.add_argument("--udp", action="store_true", help="Run UDP instead of TCP")
    parser.add_argument("--reverse", action="store_true", help="Downlink mode")
    args = parser.parse_args()

    with open(args.config) as f:
        config = yaml.safe_load(f)

    setup_logging()

    print(f"\nQuick {'UDP' if args.udp else 'TCP'} Throughput Test")
    print(f"Duration: {args.duration}s, Streams: {args.streams}, "
          f"Direction: {'DL' if args.reverse else 'UL'}")
    print("-" * 50)

    with DUTController(config["dut"]) as dut:
        iperf = IperfWrapper(config.get("iperf", {}))

        if args.udp:
            result = iperf.run_udp_test(
                dut, duration=args.duration, reverse=args.reverse
            )
            print(f"\nResult: {result.throughput_mbps:.1f} Mbps")
            print(f"Jitter: {result.jitter_ms:.2f} ms")
            print(f"Packet Loss: {result.packet_loss_pct:.2f}%")
        else:
            result = iperf.run_tcp_test(
                dut, duration=args.duration, streams=args.streams,
                reverse=args.reverse
            )
            print(f"\nResult: {result.throughput_mbps:.1f} Mbps")
            print(f"Retransmits: {result.retransmits}")

    print("-" * 50)
    sys.exit(0 if result.passed else 1)


if __name__ == "__main__":
    main()
