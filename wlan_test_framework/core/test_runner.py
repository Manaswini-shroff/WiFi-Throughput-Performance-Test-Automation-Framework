"""
Test Runner

Orchestrates test discovery, execution, and result collection.
Loads configuration from YAML, runs test cases, and generates reports.
"""

import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, List, Optional

import yaml

from ..utils.logger import setup_logging
from ..utils.report_generator import ReportGenerator

logger = logging.getLogger(__name__)


@dataclass
class TestResult:
    """Result of a single test case."""
    name: str
    passed: bool
    value: float = 0.0
    unit: str = ""
    threshold: float = 0.0
    threshold_op: str = ">"     # ">" or "<"
    duration_s: float = 0.0
    error: str = ""
    details: dict = field(default_factory=dict)

    @property
    def status_str(self) -> str:
        return "PASS" if self.passed else "FAIL"


@dataclass
class TestSuiteResult:
    """Aggregated result of all test cases."""
    results: List[TestResult] = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if not r.passed)

    @property
    def duration_s(self) -> float:
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return 0.0


class TestRunner:
    """Orchestrates WLAN performance test execution."""

    def __init__(self, config_path: str):
        with open(config_path, "r") as f:
            self.config = yaml.safe_load(f)

        setup_logging(self.config.get("report", {}).get("output_dir", "reports"))
        self._tests: List[Dict] = []
        self._suite_result = TestSuiteResult()

    def register_test(self, name: str, func: Callable, **kwargs) -> None:
        """Register a test case for execution."""
        self._tests.append({"name": name, "func": func, "kwargs": kwargs})

    def run_all(self) -> TestSuiteResult:
        """Execute all registered test cases."""
        self._suite_result = TestSuiteResult(start_time=datetime.now())

        logger.info("=" * 70)
        logger.info("  WLAN Performance Test Suite")
        logger.info("  Started: %s", self._suite_result.start_time)
        logger.info("=" * 70)

        for test in self._tests:
            logger.info("")
            logger.info("-" * 50)
            logger.info("Running: %s", test["name"])
            logger.info("-" * 50)

            start = time.time()
            try:
                result = test["func"](self.config, **test["kwargs"])
                result.duration_s = time.time() - start

                if isinstance(result, TestResult):
                    self._suite_result.results.append(result)
                    logger.info(
                        "  %s: %s (%.2f %s, threshold %s %.2f)",
                        result.name, result.status_str,
                        result.value, result.unit,
                        result.threshold_op, result.threshold
                    )
                elif isinstance(result, list):
                    for r in result:
                        r.duration_s = time.time() - start
                        self._suite_result.results.append(r)
                        logger.info(
                            "  %s: %s (%.2f %s)",
                            r.name, r.status_str, r.value, r.unit
                        )
            except Exception as e:
                logger.error("Test '%s' raised exception: %s", test["name"], e)
                self._suite_result.results.append(
                    TestResult(
                        name=test["name"],
                        passed=False,
                        error=str(e),
                        duration_s=time.time() - start,
                    )
                )

        self._suite_result.end_time = datetime.now()
        self._print_summary()
        return self._suite_result

    def generate_report(self, suite_result: TestSuiteResult,
                        output_dir: str = "reports") -> None:
        """Generate HTML and CSV reports."""
        os.makedirs(output_dir, exist_ok=True)
        generator = ReportGenerator(output_dir)

        formats = self.config.get("report", {}).get("format", ["html", "csv"])

        if "html" in formats:
            path = generator.generate_html(suite_result)
            logger.info("HTML report: %s", path)

        if "csv" in formats:
            path = generator.generate_csv(suite_result)
            logger.info("CSV report: %s", path)

    def _print_summary(self) -> None:
        """Print test results summary to console."""
        sr = self._suite_result

        print("\n" + "=" * 78)
        print("  WiFi Performance Test Suite - Results Summary")
        print("=" * 78)
        print(f"  {'Test':<35} {'Result':<8} {'Value':<14} "
              f"{'Threshold':<14} {'Status'}")
        print("  " + "-" * 72)

        for r in sr.results:
            if r.error:
                status = "[ERROR]"
            else:
                status = "[OK]" if r.passed else "[FAIL]"

            value_str = f"{r.value:.1f} {r.unit}" if r.unit else "N/A"
            thresh_str = (f"{r.threshold_op} {r.threshold:.1f} {r.unit}"
                          if r.threshold else "")

            print(f"  {r.name:<35} {r.status_str:<8} {value_str:<14} "
                  f"{thresh_str:<14} {status}")

        print("  " + "-" * 72)
        print(f"  Total: {sr.total} | Passed: {sr.passed} | "
              f"Failed: {sr.failed}")
        if sr.duration_s > 0:
            print(f"  Duration: {sr.duration_s:.1f}s")
        print("=" * 78)
