"""Unit and integration tests for VLSM, IOS config security audit, and Netmiko automation."""

from __future__ import annotations

import ipaddress
import json
import re
import tempfile
import unittest
from pathlib import Path

from automation.backup_configs import run_backups
from automation.provision_vlans import build_vlan_commands, parse_show_vlan_brief, provision_switches
from automation.validate_network import audit_device_configs, run_operational_tests, validate_vlsm_plan

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestEnterpriseNetworkAutomation(unittest.TestCase):
    """Verify VLSM math, Cisco IOS security baselines, and simulated Netmiko workflows."""

    def test_vlsm_plan_has_no_overlaps_and_meets_capacity(self) -> None:
        result = validate_vlsm_plan(REPO_ROOT / "docs" / "vlsm-plan.json")
        self.assertTrue(result["passed"], msg=f"VLSM errors: {result['errors']}")
        self.assertEqual(result["subnet_count"], 12)

    def test_all_device_configs_pass_security_and_routing_audit(self) -> None:
        result = audit_device_configs(REPO_ROOT, REPO_ROOT / "inventory" / "devices.json")
        self.assertTrue(result["passed"], msg=f"Audit findings: {result['findings']}")
        self.assertEqual(result["device_count"], 5)

    def test_backup_configs_creates_snapshots_and_detects_diffs(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir) / "backups"
            first_run = run_backups(
                repo_root=REPO_ROOT,
                inventory_path=REPO_ROOT / "inventory" / "devices.json",
                backup_root=backup_dir,
                simulate=True,
            )
            self.assertEqual(len(first_run), 5)
            self.assertTrue(all(not item["changed_since_last"] for item in first_run))

            # Modify one latest snapshot to verify diff generation on next backup
            hq_latest = backup_dir / "HQ-R1" / "latest.cfg"
            hq_latest.write_text(hq_latest.read_text(encoding="utf-8") + "\n! drift line\n", encoding="utf-8")

            second_run = run_backups(
                repo_root=REPO_ROOT,
                inventory_path=REPO_ROOT / "inventory" / "devices.json",
                backup_root=backup_dir,
                simulate=True,
            )
            by_host = {item["hostname"]: item for item in second_run}
            self.assertTrue(by_host["HQ-R1"]["changed_since_last"])
            self.assertGreater(by_host["HQ-R1"]["diff_line_count"], 0)
            self.assertFalse(by_host["BR-R1"]["changed_since_last"])

    def test_provision_vlans_pushes_and_verifies_all_vlans(self) -> None:
        results = provision_switches(
            repo_root=REPO_ROOT,
            inventory_path=REPO_ROOT / "inventory" / "devices.json",
            vlan_plan_path=REPO_ROOT / "inventory" / "vlans.json",
            simulate=True,
        )
        self.assertEqual(len(results), 3)
        for res in results:
            self.assertEqual(res["status"], "PASS", msg=res)
            self.assertEqual(res["missing_vlans"], [])

    def test_vlan_command_builder_and_parser(self) -> None:
        cmds = build_vlan_commands(
            vlans=[{"id": 10, "name": "STAFF"}],
            trunk_interfaces=[{"interface": "Gi0/1", "native_vlan": 99, "allowed_vlans": [10, 99]}],
        )
        self.assertIn("vlan 10", cmds)
        self.assertIn(" switchport trunk allowed vlan 10,99", cmds)

        parsed = parse_show_vlan_brief("10   STAFF                            active    Fa0/1\n")
        self.assertEqual(parsed[10], "STAFF")

    def test_operational_and_failover_simulation(self) -> None:
        result = run_operational_tests(
            repo_root=REPO_ROOT,
            inventory_path=REPO_ROOT / "inventory" / "devices.json",
            simulate=True,
        )
        self.assertTrue(result["passed"], msg=result["tests"])
        test_map = {t["name"]: t["passed"] for t in result["tests"]}
        self.assertTrue(test_map["ping_hq_to_branch_staff"])
        self.assertTrue(test_map["acl_guest_isolation_blocked"])
        self.assertTrue(test_map["failover_tunnel0_down_backup_ospf"])
        self.assertTrue(test_map["failover_tunnel0_restored"])

    def test_dns_zone_records_match_vlsm_subnets(self) -> None:
        plan = json.loads((REPO_ROOT / "docs" / "vlsm-plan.json").read_text(encoding="utf-8"))
        subnets = [ipaddress.ip_network(s["cidr"]) for s in plan["subnets"]]
        zone_text = (REPO_ROOT / "configs" / "services" / "dns-zone.db").read_text(encoding="utf-8")
        a_records = re.findall(r"^\S+\s+IN\s+A\s+(\d+\.\d+\.\d+\.\d+)", zone_text, flags=re.MULTILINE)
        self.assertGreaterEqual(len(a_records), 10)
        for ip_str in a_records:
            addr = ipaddress.ip_address(ip_str)
            self.assertTrue(
                any(addr in net for net in subnets),
                msg=f"DNS A record {ip_str} does not belong to any VLSM subnet",
            )


if __name__ == "__main__":
    unittest.main()
