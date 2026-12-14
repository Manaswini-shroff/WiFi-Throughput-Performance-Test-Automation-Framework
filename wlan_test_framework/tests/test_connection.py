"""
WiFi Connection Stability Tests

Measures connection establishment and stability:
- Association time (time to connect to AP)
- DHCP acquisition time
- Reconnection after AP restart
- Long-duration connection stability
"""

import logging
import time
from typing import List

from ..core.dut_controller import DUTController
from ..core.test_runner import TestResult

logger = logging.getLogger(__name__)


def test_association_time(config: dict, **kwargs) -> TestResult:
    """
    Measure the time from WiFi connect command to associated state.

    Procedure:
    1. Disconnect DUT from WiFi
    2. Issue connect command
    3. Measure time until associated
    """
    thresholds = config.get("thresholds", {})
    assoc_threshold = thresholds.get("association_time_s", 2.0)
    ssid = config.get("access_point", {}).get("ssid", "")
    password = config.get("access_point", {}).get("password", "")

    with DUTController(config["dut"]) as dut:
        # Ensure disconnected state
        dut.wifi_disconnect()
        time.sleep(2)

        logger.info("Measuring association time to '%s'...", ssid)
        start = time.time()

        # Initiate connection
        connected = dut.wifi_connect(ssid, password)
        assoc_time = time.time() - start

        logger.info("Association %s in %.2f s",
                     "succeeded" if connected else "failed", assoc_time)

        return TestResult(
            name="Association Time",
            passed=connected and assoc_time <= assoc_threshold,
            value=assoc_time,
            unit="s",
            threshold=assoc_threshold,
            threshold_op="<",
        )


def test_dhcp_time(config: dict, **kwargs) -> TestResult:
    """
    Measure DHCP lease acquisition time.

    Procedure:
    1. Release current DHCP lease
    2. Request new lease
    3. Measure time until IP address is obtained
    """
    thresholds = config.get("thresholds", {})
    dhcp_threshold = thresholds.get("dhcp_time_s", 5.0)

    with DUTController(config["dut"]) as dut:
        if not dut.wifi_is_connected():
            ssid = config.get("access_point", {}).get("ssid", "")
            password = config.get("access_point", {}).get("password", "")
            dut.wifi_connect(ssid, password)

        # Release current lease
        iface = dut.wifi_interface
        dut.execute(f"dhclient -r {iface} 2>/dev/null")
        time.sleep(1)

        logger.info("Requesting DHCP lease...")
        start = time.time()
        success = dut.request_dhcp()
        dhcp_time = time.time() - start

        ip = dut.get_ip_address() if success else None
        logger.info("DHCP %s in %.2f s (IP=%s)",
                     "succeeded" if success else "failed", dhcp_time, ip)

        return TestResult(
            name="DHCP Acquisition Time",
            passed=success and dhcp_time <= dhcp_threshold,
            value=dhcp_time,
            unit="s",
            threshold=dhcp_threshold,
            threshold_op="<",
            details={"ip_address": ip},
        )


def test_connection_stability(config: dict, **kwargs) -> TestResult:
    """
    Test long-duration connection stability.

    Monitors the connection for a configurable duration, checking:
    - Connection drops
    - RSSI variations
    - Ping success rate
    """
    test_params = config.get("test_params", {})
    duration = kwargs.get("duration",
                          test_params.get("connection_stability_duration", 60))
    ap_ip = config.get("access_point", {}).get("ip", "192.168.1.1")

    with DUTController(config["dut"]) as dut:
        if not dut.wifi_is_connected():
            return TestResult(
                name="Connection Stability",
                passed=False,
                error="DUT not connected",
            )

        logger.info("Running connection stability test for %d seconds...", duration)

        checks = 0
        failures = 0
        rssi_values = []
        check_interval = 5  # seconds

        start = time.time()
        while (time.time() - start) < duration:
            checks += 1

            # Check WiFi connection status
            if not dut.wifi_is_connected():
                failures += 1
                logger.warning("Connection lost at check %d", checks)

            # Record RSSI
            rssi = dut.wifi_get_rssi()
            if rssi is not None:
                rssi_values.append(rssi)

            # Quick ping check
            out, _, exit_code = dut.execute(
                f"ping -c 3 -W 2 {ap_ip}", timeout=10
            )
            if exit_code != 0:
                failures += 1

            time.sleep(check_interval)

        success_rate = ((checks - failures) / checks * 100) if checks > 0 else 0
        avg_rssi = (sum(rssi_values) / len(rssi_values)
                    if rssi_values else 0)

        logger.info("Stability: %d/%d checks passed (%.1f%%), avg RSSI=%d dBm",
                     checks - failures, checks, success_rate, avg_rssi)

        return TestResult(
            name="Connection Stability",
            passed=success_rate >= 99.0,
            value=success_rate,
            unit="%",
            threshold=99.0,
            threshold_op=">",
            details={
                "total_checks": checks,
                "failures": failures,
                "avg_rssi": avg_rssi,
                "rssi_min": min(rssi_values) if rssi_values else 0,
                "rssi_max": max(rssi_values) if rssi_values else 0,
                "duration_s": duration,
            },
        )
