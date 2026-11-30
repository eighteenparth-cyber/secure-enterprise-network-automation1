"""Automated VLAN and 802.1Q trunk provisioning + verification via Netmiko."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any

from automation.netmiko_client import connect_device, load_inventory


def build_vlan_commands(
    vlans: list[dict[str, Any]],
    trunk_interfaces: list[dict[str, Any]],
) -> list[str]:
    """Generate idempotent Cisco IOS CLI commands for VLANs and 802.1Q trunks."""
    cmds: list[str] = []
    for vlan in vlans:
        cmds.append(f"vlan {vlan['id']}")
        cmds.append(f" name {vlan['name']}")
    cmds.append("exit")

    for trunk in trunk_interfaces:
        allowed = ",".join(str(v) for v in trunk["allowed_vlans"])
        cmds.extend(
            [
                f"interface {trunk['interface']}",
                " switchport mode trunk",
                f" switchport trunk native vlan {trunk['native_vlan']}",
                f" switchport trunk allowed vlan {allowed}",
                " switchport nonegotiate",
                " exit",
            ]
        )
    return cmds


def parse_show_vlan_brief(output: str) -> dict[int, str]:
    """Parse Cisco IOS 'show vlan brief' output into a {vlan_id: name} dictionary."""
    found: dict[int, str] = {}
    for line in output.splitlines():
        match = re.match(r"^(\d+)\s+(\S+)\s+(?:active|act/unsup)", line.strip())
        if match:
            found[int(match.group(1))] = match.group(2)
    return found


def provision_switches(
    repo_root: Path,
    inventory_path: Path,
    vlan_plan_path: Path,
    username: str = "",
    password: str = "",
    secret: str = "",
    simulate: bool = False,
) -> list[dict[str, Any]]:
    """Push VLAN/trunk configs to target switches and verify via 'show vlan brief'."""
    devices_by_name = {d["hostname"]: d for d in load_inventory(inventory_path)}
    vlan_plan = json.loads(vlan_plan_path.read_text(encoding="utf-8"))
    vlans = vlan_plan["vlans"]
    expected_ids = {int(v["id"]) for v in vlans}
    results: list[dict[str, Any]] = []

    for target in vlan_plan["switch_targets"]:
        hostname = target["hostname"]
        device = devices_by_name[hostname]
        commands = build_vlan_commands(vlans=vlans, trunk_interfaces=target["trunk_interfaces"])

        session = connect_device(
            device=device,
            repo_root=repo_root,
            username=username,
            password=password,
            secret=secret,
            simulate=simulate,
        )
        try:
            session.send_config_set(commands)
            session.save_config()
            vlan_output = session.send_command("show vlan brief")
        finally:
            session.disconnect()

        active_vlans = parse_show_vlan_brief(vlan_output)
        missing = sorted(expected_ids - set(active_vlans))
        results.append(
            {
                "hostname": hostname,
                "commands_pushed": len(commands),
                "verified_vlans": sorted(active_vlans),
                "missing_vlans": missing,
                "status": "PASS" if not missing else "FAIL",
            }
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision and verify VLANs across Cisco switches.")
    parser.add_argument("--inventory", default="inventory/devices.json")
    parser.add_argument("--vlan-plan", default="inventory/vlans.json")
    parser.add_argument("--username", default=os.getenv("NET_USER", "netops"))
    parser.add_argument("--password", default=os.getenv("NET_PASS", ""))
    parser.add_argument("--secret", default=os.getenv("NET_SECRET", ""))
    parser.add_argument("--simulate", action="store_true")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    results = provision_switches(
        repo_root=repo_root,
        inventory_path=repo_root / args.inventory,
        vlan_plan_path=repo_root / args.vlan_plan,
        username=args.username,
        password=args.password,
        secret=args.secret,
        simulate=args.simulate,
    )
    for res in results:
        print(
            f"[{res['status']}] {res['hostname']:<8} | pushed={res['commands_pushed']} cmds | "
            f"active_vlans={res['verified_vlans']}"
        )
    return 0 if all(r["status"] == "PASS" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
