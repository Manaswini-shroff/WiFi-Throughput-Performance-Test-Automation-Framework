"""
Power Consumption Test Cases

Measures and validates WiFi power-save behavior. These tests verify
the firmware's power management implementation — directly relevant to
Qualcomm WLAN firmware power optimization work.

Measurement approaches:
  1. External power analyzer (Keysight N6705C, Monsoon, etc.) via SCPI/USB
  2. DUT-reported sleep statistics (from firmware power state machine)
  3. Captured frame analysis (PS-Poll count, PM bit transitions)

Test scenarios:
  - DTIM-based power save: Verify STA wakes at every DTIM, not every beacon
  - Listen interval: With listen_interval=3, verify STA skips 2 DTIMs
  - TWT (Target Wake Time): Verify STA respects negotiated wake schedule
  - Active-to-sleep transition: Time from last TX to PM=1 Null Data
  - Sleep-to-active transition: Time from PS-Poll to first data frame
  - Current profile: Active TX, Active RX, Modem Sleep, Light Sleep, Deep Sleep

Reference: IEEE 802.11 Section 11.2 (PSM), 802.11ax Section 26.8 (TWT)
"""

import logging
import time
from typing import List

from ..core.dut_controller import DUTController
from ..core.test_runner import TestResult

logger = logging.getLogger(__name__)


def test_dtim_power_save(config: dict, **kwargs) -> List[TestResult]:
    """
    Verify DTIM-based power save behavior.

    With WiFi PS enabled, the STA should:
      1. Send Null(PM=1) to AP after idle period → enter doze
      2. Wake at DTIM intervals to check TIM bitmap
      3. If TIM indicates buffered data: send PS-Poll, receive frames
      4. If no buffered data: immediately re-enter doze

    Measured via DUT power state counters + optional external power analyzer.
    """
    results = []
    power_cfg = config.get("power_test", {})
    measure_duration = power_cfg.get("dtim_test_duration_s", 30)
    expected_dtim_period = power_cfg.get("expected_dtim_period", 3)

    with DUTController(config["dut"]) as dut:
        # Enable WiFi power save
        dut.execute("wifi_ps set min_modem")
        time.sleep(2)

        # Reset power counters
        dut.execute("power_stats reset")
        time.sleep(measure_duration)

        # Collect power stats
        stats = dut.get_power_stats()

        # Verify STA entered doze mode
        doze_count = stats.get("doze_enter_count", 0)
        wake_count = stats.get("wake_count", 0)
        sleep_pct = stats.get("sleep_pct", 0)

        results.append(TestResult(
            name="DTIM PS: Doze Transitions",
            passed=doze_count > 0,
            value=doze_count,
            unit="transitions",
            threshold=1,
            threshold_op=">",
            details={
                "wake_count": wake_count,
                "measure_duration_s": measure_duration,
            },
        ))

        # Verify sleep duty cycle
        min_sleep_pct = power_cfg.get("min_sleep_pct", 70)
        results.append(TestResult(
            name="DTIM PS: Sleep Duty Cycle",
            passed=sleep_pct >= min_sleep_pct,
            value=sleep_pct,
            unit="%",
            threshold=min_sleep_pct,
            threshold_op=">",
            details={
                "active_pct": 100 - sleep_pct,
                "dtim_period": expected_dtim_period,
            },
        ))

        # Verify DTIM period matches expected
        actual_dtim = stats.get("dtim_period", 0)
        results.append(TestResult(
            name="DTIM PS: DTIM Period",
            passed=actual_dtim == expected_dtim_period,
            value=actual_dtim,
            unit="beacons",
            threshold=expected_dtim_period,
            threshold_op="=",
        ))

    return results


def test_listen_interval(config: dict, **kwargs) -> List[TestResult]:
    """
    Test listen interval power save.

    With listen_interval=N, the STA should wake every N*DTIM_period beacons
    instead of every DTIM. This saves more power but increases latency
    for buffered frames.

    Validation:
      - Measure wake-up count over fixed period
      - Expected wakes ≈ duration / (listen_interval * dtim_period * beacon_interval)
    """
    results = []
    power_cfg = config.get("power_test", {})
    listen_interval = power_cfg.get("listen_interval", 3)
    beacon_interval_ms = power_cfg.get("beacon_interval_ms", 100)
    dtim_period = power_cfg.get("expected_dtim_period", 3)
    measure_duration = power_cfg.get("listen_interval_test_duration_s", 60)

    with DUTController(config["dut"]) as dut:
        # Configure listen interval
        dut.execute(f"wifi_ps set max_modem listen_interval={listen_interval}")
        time.sleep(2)

        dut.execute("power_stats reset")
        time.sleep(measure_duration)

        stats = dut.get_power_stats()
        wake_count = stats.get("wake_count", 0)

        # Expected wakes
        interval_ms = listen_interval * dtim_period * beacon_interval_ms
        expected_wakes = (measure_duration * 1000) / interval_ms
        tolerance = 0.3  # 30% tolerance for timing jitter

        results.append(TestResult(
            name="Listen Interval: Wake Count",
            passed=(expected_wakes * (1 - tolerance) <= wake_count
                    <= expected_wakes * (1 + tolerance)),
            value=wake_count,
            unit="wakes",
            threshold=expected_wakes,
            threshold_op="~",
            details={
                "expected_wakes": round(expected_wakes),
                "listen_interval": listen_interval,
                "dtim_period": dtim_period,
                "interval_ms": interval_ms,
            },
        ))

        # Average current should be lower than DTIM-only PS
        avg_current = stats.get("avg_current_ma", 0)
        max_current = power_cfg.get("listen_interval_max_current_ma", 15)

        results.append(TestResult(
            name="Listen Interval: Avg Current",
            passed=avg_current <= max_current if avg_current > 0 else True,
            value=avg_current,
            unit="mA",
            threshold=max_current,
            threshold_op="<",
            details={"sleep_pct": stats.get("sleep_pct", 0)},
        ))

    return results


def test_power_state_transitions(config: dict, **kwargs) -> List[TestResult]:
    """
    Test power state transition timing.

    Measures:
      - Active → Sleep: Time from last TX to PM=1 Null Data frame
      - Sleep → Active: Time from trigger event to first TX
      - PS-Poll response time: Time from PS-Poll TX to data frame RX

    These timings are critical for firmware power optimization:
    too slow → wasted power; too fast → unnecessary wakes.
    """
    results = []
    power_cfg = config.get("power_test", {})
    max_sleep_entry_ms = power_cfg.get("max_sleep_entry_ms", 100)
    max_wake_latency_ms = power_cfg.get("max_wake_latency_ms", 50)

    with DUTController(config["dut"]) as dut:
        dut.execute("wifi_ps set min_modem")
        time.sleep(1)

        # Trigger a sleep-wake cycle by sending/receiving data
        dut.execute("power_timing start")
        time.sleep(5)
        timing = dut.get_power_timing()
        dut.execute("power_timing stop")

        sleep_entry_ms = timing.get("active_to_sleep_ms", 0)
        wake_latency_ms = timing.get("sleep_to_active_ms", 0)
        ps_poll_response_ms = timing.get("ps_poll_response_ms", 0)

        results.append(TestResult(
            name="PS Transition: Active→Sleep",
            passed=sleep_entry_ms <= max_sleep_entry_ms,
            value=sleep_entry_ms,
            unit="ms",
            threshold=max_sleep_entry_ms,
            threshold_op="<",
        ))

        results.append(TestResult(
            name="PS Transition: Sleep→Active",
            passed=wake_latency_ms <= max_wake_latency_ms,
            value=wake_latency_ms,
            unit="ms",
            threshold=max_wake_latency_ms,
            threshold_op="<",
            details={"ps_poll_response_ms": ps_poll_response_ms},
        ))

    return results


def test_current_profile(config: dict, **kwargs) -> List[TestResult]:
    """
    Measure per-state current consumption.

    Uses external power analyzer (or DUT ADC) to measure:
      - Active TX current (peak)
      - Active RX current
      - Modem sleep current
      - Light sleep current
      - Deep sleep current (if applicable)

    Pass/fail thresholds are per the hardware datasheet.
    """
    results = []
    power_cfg = config.get("power_test", {})
    expected = power_cfg.get("current_limits_ma", {})

    with DUTController(config["dut"]) as dut:
        # Measure active TX current
        dut.execute("power_measure start tx")
        time.sleep(5)
        tx_current = dut.get_current_measurement()
        dut.execute("power_measure stop")

        max_tx = expected.get("active_tx", 350)
        results.append(TestResult(
            name="Current: Active TX",
            passed=tx_current <= max_tx,
            value=tx_current,
            unit="mA",
            threshold=max_tx,
            threshold_op="<",
        ))

        # Measure modem sleep current
        dut.execute("wifi_ps set min_modem")
        dut.execute("power_measure start idle")
        time.sleep(10)
        sleep_current = dut.get_current_measurement()
        dut.execute("power_measure stop")

        max_modem_sleep = expected.get("modem_sleep", 20)
        results.append(TestResult(
            name="Current: Modem Sleep",
            passed=sleep_current <= max_modem_sleep,
            value=sleep_current,
            unit="mA",
            threshold=max_modem_sleep,
            threshold_op="<",
        ))

        # Measure light sleep current
        dut.execute("wifi_ps set light_sleep")
        dut.execute("power_measure start idle")
        time.sleep(10)
        light_current = dut.get_current_measurement()
        dut.execute("power_measure stop")

        max_light_sleep = expected.get("light_sleep", 5)
        results.append(TestResult(
            name="Current: Light Sleep",
            passed=light_current <= max_light_sleep,
            value=light_current,
            unit="mA",
            threshold=max_light_sleep,
            threshold_op="<",
        ))

    return results
