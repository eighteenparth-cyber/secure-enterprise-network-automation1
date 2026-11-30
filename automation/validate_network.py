"""End-to-end validation: VLSM math, security hardening audit, ping/traceroute, and failover tests."""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
from pathlib import Path
from typing import Any

from automation.netmiko_client import connect_device, load_inventory


def validate_vlsm_plan(vlsm_path: Path) -> dict[str, Any]:
    """Verify zero overlapping subnets, supernet containment, capacity, and valid gateways."""
    plan = json.loads(vlsm_path.read_text(encoding="utf-8"))
    supernet = ipaddress.ip_network(plan["supernet"])
    errors: list[str] = []
    networks: list[tuple[str, ipaddress.IPv4Network]] = []

    for sub in plan["subnets"]:
        net = ipaddress.ip_network(sub["cidr"], strict=True)
        if not net.subnet_of(supernet):
            errors.append(f"{sub['name']} ({net}) is outside supernet {supernet}")

        usable = net.num_addresses - 2
        if usable < sub["required_hosts"]:
            errors.append(f"{sub['name']} ({net}) usable={usable} < required={sub['required_hosts']}")

        if sub.get("gateway"):
            gw = ipaddress.ip_address(sub["gateway"])
            if gw not in net or gw in (net.network_address, net.broadcast_address):
                errors.append(f"{sub['name']} gateway {gw} is not a valid host in {net}")

        for other_name, other_net in networks:
            if net.overlaps(other_net):
                errors.append(f"Subnet overlap: {sub['name']} ({net}) overlaps {other_name} ({other_net})")
        networks.append((sub["name"], net))

    return {"check": "vlsm_plan", "passed": not errors, "subnet_count": len(networks), "errors": errors}


def audit_device_configs(repo_root: Path, inventory_path: Path) -> dict[str, Any]:
    """Audit Cisco IOS baseline configs for hardening, routing, VPN, NAT, ACL, and monitoring."""
    devices = load_inventory(inventory_path)
    findings: list[str] = []

    common_patterns = [
        ("SSHv2", r"^ip ssh version 2"),
        ("VTY SSH-only", r"transport input ssh"),
        ("AAA enabled", r"^aaa new-model"),
        ("Password encryption", r"^service password-encryption"),
        ("Syslog server", r"^logging host 10\.10\.1\.140"),
        ("SNMPv3 authPriv", r"^snmp-server group NETOPS_GRP v3 priv"),
    ]
    role_patterns = {
        "edge_router": [
            ("OSPF", r"^router ospf 1"),
            ("IPsec transform-set", r"^crypto ipsec transform-set"),
            ("NAT overload", r"^ip nat inside source list ACL_NAT_PAT"),
            ("NAT VPN exemption", r"deny\s+ip 10\.10\.0\.0 0\.0\.15\.255 10\.10\.0\.0 0\.0\.15\.255"),
            ("WAN ACL established return", r"permit tcp any host \S+ established"),
        ],
        "branch_router": [
            ("OSPF", r"^router ospf 1"),
            ("IPsec transform-set", r"^crypto ipsec transform-set"),
            ("NAT overload", r"^ip nat inside source list ACL_NAT_PAT"),
            ("Guest RFC1918 block", r"deny\s+ip any 10\.0\.0\.0 0\.255\.255\.255"),
            ("WAN ACL established return", r"permit tcp any host \S+ established"),
        ],
        "core_l3_switch": [
            ("L3 IP routing", r"^ip routing"),
            ("OSPF", r"^router ospf 1"),
            ("Guest RFC1918 block", r"deny\s+ip any 10\.0\.0\.0 0\.255\.255\.255"),
            ("DHCP snooping", r"^ip dhcp snooping"),
        ],
        "access_switch": [
            ("Port security", r"switchport port-security"),
            ("DHCP snooping", r"^ip dhcp snooping"),
            ("BPDU guard", r"bpduguard"),
            ("Unused blackhole VLAN", r"switchport access vlan 999"),
        ],
    }

    for dev in devices:
        cfg = (repo_root / dev["config_file"]).read_text(encoding="utf-8")
        checks = common_patterns + role_patterns.get(dev["role"], [])
        for label, regex in checks:
            if not re.search(regex, cfg, flags=re.MULTILINE):
                findings.append(f"{dev['hostname']}: missing {label}")

    return {"check": "security_config_audit", "passed": not findings, "device_count": len(devices), "findings": findings}


def run_operational_tests(
    repo_root: Path,
    inventory_path: Path,
    username: str = "",
    password: str = "",
    secret: str = "",
    simulate: bool = False,
) -> dict[str, Any]:
    """Run ping, traceroute, OSPF neighbor, IPsec SA, and link-failover validation."""
    devices = {d["hostname"]: d for d in load_inventory(inventory_path)}
    tests: list[dict[str, Any]] = []

    hq_r1 = connect_device(devices["HQ-R1"], repo_root, username, password, secret, simulate)
    hq_sw1 = connect_device(devices["HQ-SW1"], repo_root, username, password, secret, simulate)
    try:
        # 1. Cross-site Staff connectivity over IPsec Tunnel0
        ping_br = hq_sw1.send_command("ping 10.10.2.1 source 10.10.0.1")
        tests.append({"name": "ping_hq_to_branch_staff", "passed": "Success rate is 100 percent" in ping_br})

        # 2. NAT Internet connectivity
        ping_inet = hq_sw1.send_command("ping 198.51.100.10 source 10.10.0.1")
        tests.append({"name": "ping_nat_internet", "passed": "Success rate is 100 percent" in ping_inet})

        # 3. Negative ACL check: Guest cannot reach DNS/Server plane directly via ICMP
        ping_guest_deny = hq_sw1.send_command("ping 10.10.1.135 source 10.10.1.1")
        tests.append({"name": "acl_guest_isolation_blocked", "passed": "Success rate is 0 percent" in ping_guest_deny})

        # 4. OSPF neighbors + IPsec active SAs
        ospf_out = hq_r1.send_command("show ip ospf neighbor")
        ipsec_out = hq_r1.send_command("show crypto ipsec sa")
        tests.append({"name": "ospf_neighbors_full", "passed": "10.10.3.18" in ospf_out and "10.10.3.19" in ospf_out})
        tests.append({"name": "ipsec_tunnel_active", "passed": "status: ACTIVE" in ipsec_out})

        # 5. Primary traceroute uses Tunnel0 (10.10.3.6)
        trace_primary = hq_sw1.send_command("traceroute 10.10.2.1")
        tests.append({"name": "traceroute_primary_ipsec", "passed": "10.10.3.6" in trace_primary})

        # 6. Failure test (only execute disruptive Tunnel0 shutdown in simulate mode or explicit live lab)
        if simulate:
            hq_r1.send_config_set(["interface Tunnel0", "shutdown", "exit"])
            ospf_failover = hq_r1.send_command("show ip ospf neighbor")
            tests.append({
                "name": "failover_tunnel0_down_backup_ospf",
                "passed": "10.10.3.6" not in ospf_failover and "10.10.3.10" in ospf_failover,
            })
            hq_r1.send_config_set(["interface Tunnel0", "no shutdown", "exit"])
            ospf_restored = hq_r1.send_command("show ip ospf neighbor")
            tests.append({
                "name": "failover_tunnel0_restored",
                "passed": "10.10.3.6" in ospf_restored,
            })
    finally:
        hq_r1.disconnect()
        hq_sw1.disconnect()

    return {"check": "operational_and_failover", "passed": all(t["passed"] for t in tests), "tests": tests}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate VLSM, security configs, and connectivity.")
    parser.add_argument("--inventory", default="inventory/devices.json")
    parser.add_argument("--vlsm-plan", default="docs/vlsm-plan.json")
    parser.add_argument("--username", default=os.getenv("NET_USER", "netops"))
    parser.add_argument("--password", default=os.getenv("NET_PASS", ""))
    parser.add_argument("--secret", default=os.getenv("NET_SECRET", ""))
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--report-out", default="backups/validation_results.json")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    report = {
        "vlsm": validate_vlsm_plan(repo_root / args.vlsm_plan),
        "audit": audit_device_configs(repo_root, repo_root / args.inventory),
        "operational": run_operational_tests(
            repo_root=repo_root,
            inventory_path=repo_root / args.inventory,
            username=args.username,
            password=args.password,
            secret=args.secret,
            simulate=args.simulate,
        ),
    }

    report_path = repo_root / args.report_out
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    all_passed = report["vlsm"]["passed"] and report["audit"]["passed"] and report["operational"]["passed"]
    print(json.dumps(report, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
