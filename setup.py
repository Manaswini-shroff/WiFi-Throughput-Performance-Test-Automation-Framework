from setuptools import setup, find_packages

setup(
    name="wlan-test-framework",
    version="1.0.0",
    description="WiFi Throughput & Performance Test Automation Framework",
    author="Manaswini",
    packages=find_packages(),
    python_requires=">=3.8",
    install_requires=[
        "paramiko>=2.12.0",
        "pyserial>=3.5",
        "PyYAML>=6.0",
        "matplotlib>=3.5.0",
        "jinja2>=3.1.0",
    ],
    entry_points={
        "console_scripts": [
            "wlan-test=scripts.run_full_suite:main",
        ],
    },
)
