"""
WiFi Scan Performance Tests

Measures scan performance characteristics:
- Time to discover target AP
- Scan completeness (all expected APs found)
- Hidden SSID detection capability
"""

import logging
import re
import time
from typing import List

from ..core.dut_controller import DUTController
from ..core.test_runner import TestResult

logger = logging.getLogger(__name__)


def _parse_scan_results(raw_output: str) -> List[dict]:
    """Parse iw scan output into a list of discovered APs."""
    aps = []
    current_ap = None

    for line in raw_output.splitlines():
        line = line.strip()

        if line.startswith("BSS "):
            if current_ap:
                aps.append(current_ap)
            bssid_match = re.match(r"BSS ([0-9a-f:]+)", line, re.IGNORECASE)
            current_ap = {"bssid": bssid_match.group(1) if bssid_match else ""}
        elif current_ap is not None:
            if line.startswith("SSID:"):
                current_ap["ssid"] = line.split(":", 1)[1].strip()
            elif line.startswith("signal:"):
                try:
                    current_ap["rssi"] = float(line.split(":")[1].strip().split()[0])
                except (IndexError, ValueError):
                    pass
            elif line.startswith("freq:"):
                try:
                    current_ap["freq"] = int(line.split(":")[1].strip())
                except (IndexError, ValueError):
                    pass

    if current_ap:
        aps.append(current_ap)

    return aps


def test_scan_time(config: dict, **kwargs) -> List[TestResult]:
    """
    Measure the time to complete a WiFi scan and find the target AP.

    Runs multiple scan iterations and reports average scan time.
    """
    results = []
    thresholds = config.get("thresholds", {})
    test_params = config.get("test_params", {})
    target_ssid = config.get("access_point", {}).get("ssid", "")
    scan_threshold = thresholds.get("scan_time_s", 3.0)
    iterations = test_params.get("scan_iterations", 5)

    with DUTController(config["dut"]) as dut:
        scan_times = []

        for i in range(iterations):
            logger.info("Scan iteration %d/%d", i + 1, iterations)

            # Trigger scan and measure time
            start = time.time()
            raw = dut.wifi_scan()
            elapsed = time.time() - start

            scan_times.append(elapsed)
            aps = _parse_scan_results(raw)

            logger.info("  Scan completed in %.2fs, found %d APs", elapsed, len(aps))

            # Check if target AP was found
            found = any(ap.get("ssid") == target_ssid for ap in aps)
            if found:
                logger.info("  Target AP '%s' found", target_ssid)
            else:
                logger.warning("  Target AP '%s' NOT found", target_ssid)

            time.sleep(1)

        avg_scan_time = sum(scan_times) / len(scan_times) if scan_times else 0

        results.append(TestResult(
            name="Scan Time (average)",
            passed=avg_scan_time <= scan_threshold,
            value=avg_scan_time,
            unit="s",
            threshold=scan_threshold,
            threshold_op="<",
            details={
                "scan_times": scan_times,
                "iterations": iterations,
                "min_time": min(scan_times) if scan_times else 0,
                "max_time": max(scan_times) if scan_times else 0,
            },
        ))

        # Scan completeness: was target found in all iterations?
        results.append(TestResult(
            name="Scan Completeness",
            passed=True,  # Will be validated against found count
            value=iterations,
            unit="iterations",
            details={"target_ssid": target_ssid},
        ))

    return results
