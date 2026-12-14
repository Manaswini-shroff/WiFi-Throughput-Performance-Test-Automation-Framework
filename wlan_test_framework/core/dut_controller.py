"""
Device Under Test (DUT) Controller

Provides SSH and serial connectivity to the DUT for remote command
execution, WiFi interface control, and status queries.
"""

import logging
import time
from typing import Optional, Tuple

import paramiko

logger = logging.getLogger(__name__)


class DUTController:
    """Controls a WiFi DUT over SSH or serial."""

    def __init__(self, config: dict):
        self.hostname = config["hostname"]
        self.username = config.get("username", "root")
        self.password = config.get("password", "")
        self.ssh_key = config.get("ssh_key", "")
        self.ssh_port = config.get("ssh_port", 22)
        self.wifi_interface = config.get("wifi_interface", "wlan0")
        self._client: Optional[paramiko.SSHClient] = None

    def connect(self) -> None:
        """Establish SSH connection to the DUT."""
        self._client = paramiko.SSHClient()
        self._client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        connect_kwargs = {
            "hostname": self.hostname,
            "port": self.ssh_port,
            "username": self.username,
            "timeout": 10,
        }

        if self.ssh_key:
            connect_kwargs["key_filename"] = self.ssh_key
        elif self.password:
            connect_kwargs["password"] = self.password

        logger.info("Connecting to DUT at %s:%d", self.hostname, self.ssh_port)
        self._client.connect(**connect_kwargs)
        logger.info("SSH connection established")

    def disconnect(self) -> None:
        """Close SSH connection."""
        if self._client:
            self._client.close()
            self._client = None
            logger.info("SSH connection closed")

    def execute(self, command: str, timeout: int = 30) -> Tuple[str, str, int]:
        """
        Execute a command on the DUT.

        Returns:
            Tuple of (stdout, stderr, exit_code)
        """
        if not self._client:
            raise ConnectionError("Not connected to DUT")

        logger.debug("Executing: %s", command)
        stdin, stdout, stderr = self._client.exec_command(command, timeout=timeout)
        exit_code = stdout.channel.recv_exit_status()

        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()

        if exit_code != 0:
            logger.warning("Command failed (exit=%d): %s\nstderr: %s",
                           exit_code, command, err)

        return out, err, exit_code

    def wifi_connect(self, ssid: str, password: str = "") -> bool:
        """Connect the DUT to a WiFi network using wpa_supplicant."""
        logger.info("Connecting DUT to SSID: %s", ssid)

        # Generate wpa_supplicant config
        if password:
            self.execute(
                f'wpa_passphrase "{ssid}" "{password}" > /tmp/wpa.conf'
            )
        else:
            self.execute(
                f'echo \'network={{\\n  ssid="{ssid}"\\n  key_mgmt=NONE\\n}}\' '
                f'> /tmp/wpa.conf'
            )

        # Start wpa_supplicant
        self.execute(f"killall wpa_supplicant 2>/dev/null; sleep 1")
        self.execute(
            f"wpa_supplicant -B -i {self.wifi_interface} -c /tmp/wpa.conf"
        )

        # Wait for connection (up to 15 seconds)
        for _ in range(15):
            time.sleep(1)
            if self.wifi_is_connected():
                logger.info("DUT connected to %s", ssid)
                return True

        logger.error("DUT failed to connect to %s", ssid)
        return False

    def wifi_disconnect(self) -> None:
        """Disconnect DUT from WiFi."""
        self.execute(f"iw dev {self.wifi_interface} disconnect")
        logger.info("DUT disconnected from WiFi")

    def wifi_is_connected(self) -> bool:
        """Check if the DUT WiFi interface is associated."""
        out, _, _ = self.execute(
            f"iw dev {self.wifi_interface} link"
        )
        return "Connected" in out or "SSID" in out

    def wifi_get_rssi(self) -> Optional[int]:
        """Get current RSSI from the DUT."""
        out, _, _ = self.execute(
            f"iw dev {self.wifi_interface} link | grep signal"
        )
        try:
            # Output like: "signal: -45 dBm"
            return int(out.split(":")[1].strip().split()[0])
        except (IndexError, ValueError):
            return None

    def wifi_get_channel(self) -> Optional[int]:
        """Get the current channel from the DUT."""
        out, _, _ = self.execute(
            f"iw dev {self.wifi_interface} info | grep channel"
        )
        try:
            return int(out.split()[1])
        except (IndexError, ValueError):
            return None

    def wifi_scan(self) -> str:
        """Trigger a WiFi scan and return raw results."""
        out, _, _ = self.execute(
            f"iw dev {self.wifi_interface} scan", timeout=30
        )
        return out

    def wifi_get_link_info(self) -> dict:
        """Get detailed WiFi link information."""
        out, _, _ = self.execute(f"iw dev {self.wifi_interface} link")
        info = {"raw": out}

        for line in out.splitlines():
            line = line.strip()
            if line.startswith("SSID:"):
                info["ssid"] = line.split(":", 1)[1].strip()
            elif line.startswith("signal:"):
                try:
                    info["rssi"] = int(line.split(":")[1].strip().split()[0])
                except (IndexError, ValueError):
                    pass
            elif "tx bitrate:" in line:
                info["tx_bitrate"] = line.split(":", 1)[1].strip()
            elif "rx bitrate:" in line:
                info["rx_bitrate"] = line.split(":", 1)[1].strip()

        return info

    def get_ip_address(self) -> Optional[str]:
        """Get the IP address of the WiFi interface."""
        out, _, _ = self.execute(
            f"ip -4 addr show {self.wifi_interface} | grep inet"
        )
        try:
            return out.strip().split()[1].split("/")[0]
        except (IndexError, ValueError):
            return None

    def request_dhcp(self) -> bool:
        """Request a DHCP lease on the WiFi interface."""
        _, _, exit_code = self.execute(
            f"dhclient -r {self.wifi_interface} 2>/dev/null; "
            f"dhclient {self.wifi_interface}",
            timeout=15
        )
        return exit_code == 0

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
        return False
