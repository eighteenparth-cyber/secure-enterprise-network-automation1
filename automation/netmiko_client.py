"""Connection abstraction for Netmiko SSH and offline simulated IOS devices."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Protocol


class NetworkSession(Protocol):
    """Protocol matching the subset of Netmiko ConnectHandler used by automation scripts."""

    def send_command(self, command_string: str, **kwargs: Any) -> str: ...
    def send_config_set(self, config_commands: list[str], **kwargs: Any) -> str: ...
    def save_config(self) -> str: ...
    def disconnect(self) -> None: ...


class NetmikoSessionAdapter:
    """Thin wrapper around netmiko.ConnectHandler."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def send_command(self, command_string: str, **kwargs: Any) -> str:
        return str(self._conn.send_command(command_string, **kwargs))

    def send_config_set(self, config_commands: list[str], **kwargs: Any) -> str:
        return str(self._conn.send_config_set(config_commands, **kwargs))

    def save_config(self) -> str:
        return str(self._conn.save_config())

    def disconnect(self) -> None:
        self._conn.disconnect()


class SimulatedDeviceConnection:
    """Offline Cisco IOS simulator backed by baseline .cfg files for dry-run and CI testing."""

    def __init__(self, device: dict[str, Any], repo_root: Path) -> None:
        self.device = device
        self.hostname = device["hostname"]
        self.config_path = repo_root / device["config_file"]
        self.running_config = self.config_path.read_text(encoding="utf-8")
        self.tunnel0_up = True
        self.vlans = self._parse_vlans_from_config(self.running_config)

    @staticmethod
    def _parse_vlans_from_config(cfg: str) -> dict[int, str]:
        vlans: dict[int, str] = {1: "default"}
        matches = re.findall(r"^vlan\s+(\d+)\r?\n\s+name\s+(\S+)", cfg, flags=re.MULTILINE)
        for vid_str, name in matches:
            vlans[int(vid_str)] = name
        return vlans

    def send_command(self, command_string: str, **kwargs: Any) -> str:
        cmd = command_string.strip().lower()
        if cmd in ("show running-config", "show run"):
            return self.running_config
        if cmd == "show vlan brief":
            lines = [
                "VLAN Name                             Status    Ports",
                "---- -------------------------------- --------- -------------------------------",
            ]
            for vid in sorted(self.vlans):
                lines.append(f"{vid:<4} {self.vlans[vid]:<32} active")
            return "\n".join(lines)
        if cmd == "show ip ospf neighbor":
            return self._sim_ospf_neighbors()
        if cmd == "show crypto ipsec sa":
            return self._sim_ipsec_sa()
        if cmd.startswith("ping "):
            return self._sim_ping(cmd)
        if cmd.startswith("traceroute "):
            return self._sim_traceroute(cmd)
        return f"% Simulated output for '{command_string}' on {self.hostname}"

    def _sim_ospf_neighbors(self) -> str:
        if self.hostname == "HQ-R1":
            rows = ["10.10.3.18      0   FULL/  -    00:00:34    10.10.3.2       GigabitEthernet0/1"]
            if self.tunnel0_up:
                rows.append("10.10.3.19      0   FULL/  -    00:00:31    10.10.3.6       Tunnel0")
            rows.append("10.10.3.19      0   FULL/  -    00:00:36    10.10.3.10      GigabitEthernet0/2")
            return "Neighbor ID     Pri   State           Dead Time   Address         Interface\n" + "\n".join(rows)
        if self.hostname == "BR-R1":
            rows = []
            if self.tunnel0_up:
                rows.append("10.10.3.17      0   FULL/  -    00:00:31    10.10.3.5       Tunnel0")
            rows.append("10.10.3.17      0   FULL/  -    00:00:36    10.10.3.9       GigabitEthernet0/2")
            return "Neighbor ID     Pri   State           Dead Time   Address         Interface\n" + "\n".join(rows)
        if self.hostname == "HQ-SW1":
            return (
                "Neighbor ID     Pri   State           Dead Time   Address         Interface\n"
                "10.10.3.17      0   FULL/  -    00:00:35    10.10.3.1       GigabitEthernet1/0/1"
            )
        return ""

    def _sim_ipsec_sa(self) -> str:
        if self.hostname not in ("HQ-R1", "BR-R1"):
            return ""
        peer = "203.0.113.6" if self.hostname == "HQ-R1" else "203.0.113.2"
        status = "ACTIVE" if self.tunnel0_up else "DOWN"
        pkts = 1482 if self.tunnel0_up else 0
        return (
            f"interface: Tunnel0\n"
            f"   current_peer {peer} port 500\n"
            f"   #pkts encaps: {pkts}, #pkts encrypt: {pkts}, #pkts digest: {pkts}\n"
            f"   #pkts decaps: {pkts}, #pkts decrypt: {pkts}, #pkts verify: {pkts}\n"
            f"   status: {status}\n"
        )

    def _sim_ping(self, cmd: str) -> str:
        # Guest source trying to reach internal RFC1918 server is blocked by ACL_HQ_GUEST_IN / ACL_BR_GUEST_IN
        if "source 10.10.1.1" in cmd and "10.10.1.135" in cmd:
            return "Sending 5, 100-byte ICMP Echos to 10.10.1.135:\nUUUUU\nSuccess rate is 0 percent (0/5)"
        return "Type escape sequence to abort.\nSending 5, 100-byte ICMP Echos:\n!!!!!\nSuccess rate is 100 percent (5/5), round-trip min/avg/max = 2/4/7 ms"

    def _sim_traceroute(self, cmd: str) -> str:
        if "10.10.2.1" in cmd or "10.10.2.200" in cmd:
            wan_hop = "10.10.3.6" if self.tunnel0_up else "10.10.3.10"
            return (
                f"Tracing the route to 10.10.2.1\n"
                f"  1 10.10.3.1 2 msec 1 msec 1 msec\n"
                f"  2 {wan_hop} 5 msec 4 msec 4 msec\n"
                f"  3 10.10.2.1 6 msec 5 msec 5 msec"
            )
        return "  1 10.10.3.1 1 msec\n  2 203.0.113.1 4 msec\n  3 198.51.100.10 6 msec"

    def send_config_set(self, config_commands: list[str], **kwargs: Any) -> str:
        current_vlan: int | None = None
        current_iface: str | None = None
        for raw_line in config_commands:
            line = raw_line.strip()
            if line.lower().startswith("vlan "):
                try:
                    current_vlan = int(line.split()[1])
                except (IndexError, ValueError):
                    current_vlan = None
            elif line.lower().startswith("name ") and current_vlan is not None:
                self.vlans[current_vlan] = line.split()[1]
            elif line.lower().startswith("interface "):
                current_iface = line.split(maxsplit=1)[1].lower()
            elif line.lower() == "shutdown" and current_iface == "tunnel0":
                self.tunnel0_up = False
            elif line.lower() == "no shutdown" and current_iface == "tunnel0":
                self.tunnel0_up = True

        applied = "\n".join(f"{self.hostname}(config)# {c}" for c in config_commands)
        return applied

    def save_config(self) -> str:
        return f"Building configuration...\n[OK] Saved on {self.hostname}"

    def disconnect(self) -> None:
        return None


def load_inventory(inventory_path: Path) -> list[dict[str, Any]]:
    """Load device inventory JSON file."""
    data = json.loads(inventory_path.read_text(encoding="utf-8"))
    return list(data["devices"])


def connect_device(
    device: dict[str, Any],
    repo_root: Path,
    username: str = "",
    password: str = "",
    secret: str = "",
    simulate: bool = False,
) -> NetworkSession:
    """Create either a simulated session or a live Netmiko SSH session."""
    if simulate:
        return SimulatedDeviceConnection(device=device, repo_root=repo_root)

    try:
        from netmiko import ConnectHandler  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "netmiko is required for live SSH execution. Install with: pip install -r requirements.txt"
        ) from exc

    conn = ConnectHandler(
        device_type=device["device_type"],
        host=device["host"],
        port=device.get("port", 22),
        username=username,
        password=password,
        secret=secret or password,
    )
    if secret:
        conn.enable()
    return NetmikoSessionAdapter(conn)
