"""
WiFi Roaming Tests

Measures roaming performance between access points:
- Roaming time (transition from one AP to another)
- Data continuity during roam
- RSSI-triggered roaming behavior
"""

import logging
import re
import time
from typing import List, Optional

from ..core.dut_controller import DUTController
from ..core.test_runner import TestResult

logger = logging.getLogger(__name__)


def test_roaming_time(config: dict, **kwargs) -> TestResult:
    """
    Measure the time it takes for the DUT to roam between APs.

    Test procedure:
    1. Ensure DUT is connected to primary AP
    2. Trigger roaming (via deauthentication or RSSI change)
    3. Measure time until DUT reconnects
    4. Compare against threshold

    Note: This test requires two APs with the same SSID on different channels.
    In a simplified setup, we measure reassociation time after disconnect.
    """
    thresholds = config.get("thresholds", {})
    roam_threshold = thresholds.get("roaming_time_ms", 150)

    with DUTController(config["dut"]) as dut:
        # Verify initial connection
        if not dut.wifi_is_connected():
            return TestResult(
                name="Roaming Time",
                passed=False,
                error="DUT not connected before roaming test",
            )

        initial_info = dut.wifi_get_link_info()
        logger.info("Initial connection: SSID=%s, RSSI=%s",
                     initial_info.get("ssid"), initial_info.get("rssi"))

        # Trigger reassociation by disconnecting and measuring reconnect time
        logger.info("Triggering reassociation...")
        dut.wifi_disconnect()

        # Measure time to reconnect
        start = time.time()
        reconnected = False

        for _ in range(100):  # Poll for up to 10 seconds
            time.sleep(0.1)
            if dut.wifi_is_connected():
                reconnected = True
                break

        roam_time_ms = (time.time() - start) * 1000

        if reconnected:
            new_info = dut.wifi_get_link_info()
            logger.info("Reconnected in %.0f ms (SSID=%s)",
                         roam_time_ms, new_info.get("ssid"))
        else:
            logger.error("Failed to reconnect within 10 seconds")
            # Attempt manual reconnect
            ssid = config.get("access_point", {}).get("ssid", "")
            password = config.get("access_point", {}).get("password", "")
            dut.wifi_connect(ssid, password)

        return TestResult(
            name="Roaming Time",
            passed=reconnected and roam_time_ms <= roam_threshold,
            value=roam_time_ms,
            unit="ms",
            threshold=roam_threshold,
            threshold_op="<",
            details={
                "reconnected": reconnected,
                "initial_rssi": initial_info.get("rssi"),
            },
        )
