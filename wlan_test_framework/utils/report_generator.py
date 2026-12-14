"""
Report Generator

Generates HTML and CSV test reports from TestSuiteResult data.
HTML reports include styled tables and optional throughput trend charts.
"""

import csv
import logging
import os
from datetime import datetime
from typing import Optional

from ..reports.html_template import HTML_TEMPLATE

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generates HTML and CSV test reports."""

    def __init__(self, output_dir: str = "reports"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def generate_html(self, suite_result) -> str:
        """
        Generate an HTML report with test results table.

        Args:
            suite_result: TestSuiteResult with all test data

        Returns:
            Path to the generated HTML file
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"wifi_test_report_{timestamp}.html"
        filepath = os.path.join(self.output_dir, filename)

        # Build table rows
        rows_html = ""
        for r in suite_result.results:
            status_class = "pass" if r.passed else "fail"
            status_icon = "PASS" if r.passed else "FAIL"
            value_str = f"{r.value:.2f} {r.unit}" if r.unit else "N/A"
            thresh_str = (f"{r.threshold_op} {r.threshold:.2f} {r.unit}"
                          if r.threshold else "-")
            error_str = f" ({r.error})" if r.error else ""

            rows_html += f"""
            <tr class="{status_class}">
                <td>{r.name}{error_str}</td>
                <td>{value_str}</td>
                <td>{thresh_str}</td>
                <td class="status">{status_icon}</td>
                <td>{r.duration_s:.1f}s</td>
            </tr>"""

        # Fill template
        html = HTML_TEMPLATE.format(
            title="WiFi Performance Test Report",
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            total=suite_result.total,
            passed=suite_result.passed,
            failed=suite_result.failed,
            duration=f"{suite_result.duration_s:.1f}s",
            rows=rows_html,
        )

        with open(filepath, "w") as f:
            f.write(html)

        logger.info("HTML report generated: %s", filepath)
        return filepath

    def generate_csv(self, suite_result) -> str:
        """
        Generate a CSV report with test results.

        Args:
            suite_result: TestSuiteResult with all test data

        Returns:
            Path to the generated CSV file
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"wifi_test_report_{timestamp}.csv"
        filepath = os.path.join(self.output_dir, filename)

        with open(filepath, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "Test Name", "Result", "Value", "Unit",
                "Threshold", "Threshold Op", "Duration (s)", "Error"
            ])

            for r in suite_result.results:
                writer.writerow([
                    r.name,
                    "PASS" if r.passed else "FAIL",
                    f"{r.value:.4f}",
                    r.unit,
                    f"{r.threshold:.4f}" if r.threshold else "",
                    r.threshold_op,
                    f"{r.duration_s:.2f}",
                    r.error,
                ])

        logger.info("CSV report generated: %s", filepath)
        return filepath

    def generate_chart(self, suite_result, chart_type: str = "throughput") -> Optional[str]:
        """
        Generate a matplotlib chart from test results.

        Args:
            suite_result: TestSuiteResult
            chart_type: Type of chart ("throughput" or "latency")

        Returns:
            Path to the saved chart image, or None if matplotlib unavailable
        """
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            logger.warning("matplotlib not available — skipping charts")
            return None

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join(self.output_dir, f"{chart_type}_{timestamp}.png")

        fig, ax = plt.subplots(figsize=(10, 6))

        if chart_type == "throughput":
            # Bar chart of throughput results
            tput_results = [r for r in suite_result.results
                            if "Throughput" in r.name and r.unit == "Mbps"]
            names = [r.name for r in tput_results]
            values = [r.value for r in tput_results]
            thresholds = [r.threshold for r in tput_results]
            colors = ["#2ecc71" if r.passed else "#e74c3c" for r in tput_results]

            x = range(len(names))
            ax.bar(x, values, color=colors, alpha=0.8, label="Measured")
            ax.bar(x, thresholds, fill=False, edgecolor="black",
                   linestyle="--", label="Threshold")
            ax.set_xticks(x)
            ax.set_xticklabels(names, rotation=45, ha="right")
            ax.set_ylabel("Throughput (Mbps)")
            ax.set_title("WiFi Throughput Test Results")
            ax.legend()

        elif chart_type == "latency":
            # Bar chart of latency results
            lat_results = [r for r in suite_result.results
                           if "Latency" in r.name or "Ping" in r.name
                           or "RTT" in r.name]
            names = [r.name for r in lat_results]
            values = [r.value for r in lat_results]
            colors = ["#2ecc71" if r.passed else "#e74c3c" for r in lat_results]

            ax.bar(names, values, color=colors, alpha=0.8)
            ax.set_ylabel("Latency (ms)")
            ax.set_title("WiFi Latency Test Results")
            plt.xticks(rotation=45, ha="right")

        plt.tight_layout()
        plt.savefig(filepath, dpi=150)
        plt.close()

        logger.info("Chart saved: %s", filepath)
        return filepath
