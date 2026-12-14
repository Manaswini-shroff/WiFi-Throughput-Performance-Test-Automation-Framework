#!/usr/bin/env python3
"""
Run Full WiFi Performance Test Suite

CLI entry point that executes all test categories and generates reports.

Usage:
    python scripts/run_full_suite.py --config configs/test_config.yaml
"""

import argparse
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wlan_test_framework.core.test_runner import TestRunner
from wlan_test_framework.tests.test_throughput import (
    test_tcp_throughput, test_udp_throughput
)
from wlan_test_framework.tests.test_latency import (
    test_ping_latency, test_latency_under_load
)
from wlan_test_framework.tests.test_scan import test_scan_time
from wlan_test_framework.tests.test_roaming import test_roaming_time
from wlan_test_framework.tests.test_connection import (
    test_association_time, test_dhcp_time, test_connection_stability
)
from wlan_test_framework.tests.test_coexistence import (
    test_bt_scan_wifi_throughput, test_bt_a2dp_wifi_throughput,
    test_ble_wifi_latency, test_wifi_scan_bt_hid
)
from wlan_test_framework.tests.test_power import (
    test_dtim_power_save, test_listen_interval,
    test_power_state_transitions, test_current_profile
)
from wlan_test_framework.tests.test_aggregation import (
    test_ampdu_throughput, test_ba_window_size,
    test_amsdu_performance, test_aggregation_efficiency
)


def main():
    parser = argparse.ArgumentParser(
        description="WLAN Performance Test Suite"
    )
    parser.add_argument(
        "--config", required=True,
        help="Path to test configuration YAML file"
    )
    parser.add_argument(
        "--output", default="reports",
        help="Report output directory"
    )
    parser.add_argument(
        "--skip", nargs="*", default=[],
        choices=["throughput", "latency", "scan", "roaming", "connection",
                 "coexistence", "power", "aggregation"],
        help="Test categories to skip"
    )
    args = parser.parse_args()

    runner = TestRunner(args.config)

    # Register test cases by category
    if "connection" not in args.skip:
        runner.register_test("Association Time", test_association_time)
        runner.register_test("DHCP Time", test_dhcp_time)

    if "throughput" not in args.skip:
        runner.register_test("TCP Throughput", test_tcp_throughput)
        runner.register_test("UDP Throughput", test_udp_throughput)

    if "latency" not in args.skip:
        runner.register_test("Ping Latency", test_ping_latency)
        runner.register_test("Latency Under Load", test_latency_under_load)

    if "scan" not in args.skip:
        runner.register_test("Scan Performance", test_scan_time)

    if "roaming" not in args.skip:
        runner.register_test("Roaming Time", test_roaming_time)

    if "connection" not in args.skip:
        runner.register_test("Connection Stability", test_connection_stability,
                             duration=60)

    if "coexistence" not in args.skip:
        runner.register_test("BT Scan + WiFi Throughput", test_bt_scan_wifi_throughput)
        runner.register_test("BT A2DP + WiFi Throughput", test_bt_a2dp_wifi_throughput)
        runner.register_test("BLE + WiFi Latency", test_ble_wifi_latency)
        runner.register_test("WiFi Scan + BT HID", test_wifi_scan_bt_hid)

    if "power" not in args.skip:
        runner.register_test("DTIM Power Save", test_dtim_power_save)
        runner.register_test("Listen Interval PS", test_listen_interval)
        runner.register_test("PS Transitions", test_power_state_transitions)
        runner.register_test("Current Profile", test_current_profile)

    if "aggregation" not in args.skip:
        runner.register_test("AMPDU Throughput", test_ampdu_throughput)
        runner.register_test("BA Window Size", test_ba_window_size)
        runner.register_test("AMSDU Performance", test_amsdu_performance)
        runner.register_test("Aggregation Efficiency", test_aggregation_efficiency)

    # Execute all tests
    results = runner.run_all()

    # Generate reports
    runner.generate_report(results, output_dir=args.output)

    # Exit with non-zero code if any test failed
    sys.exit(0 if results.failed == 0 else 1)


if __name__ == "__main__":
    main()
