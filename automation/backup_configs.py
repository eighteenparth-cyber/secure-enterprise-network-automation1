"""Automated running-config backup and diff tool using Netmiko."""

from __future__ import annotations

import argparse
import difflib
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from automation.netmiko_client import connect_device, load_inventory


def backup_single_device(
    device: dict[str, Any],
    repo_root: Path,
    backup_root: Path,
    username: str,
    password: str,
    secret: str,
    simulate: bool,
    timestamp: str,
) -> dict[str, Any]:
    """Connect to one device, capture running-config, and compute diff against latest snapshot."""
    hostname = device["hostname"]
    device_dir = backup_root / hostname
    device_dir.mkdir(parents=True, exist_ok=True)
    latest_path = device_dir / "latest.cfg"
    previous_text = latest_path.read_text(encoding="utf-8") if latest_path.exists() else None

    session = connect_device(
        device=device,
        repo_root=repo_root,
        username=username,
        password=password,
        secret=secret,
        simulate=simulate,
    )
    try:
        running_cfg = session.send_command("show running-config")
    finally:
        session.disconnect()

    snapshot_path = device_dir / f"{hostname}_{timestamp}.cfg"
    snapshot_path.write_text(running_cfg, encoding="utf-8")
    latest_path.write_text(running_cfg, encoding="utf-8")

    diff_lines: list[str] = []
    changed = False
    if previous_text is not None and previous_text != running_cfg:
        changed = True
        diff_lines = list(
            difflib.unified_diff(
                previous_text.splitlines(),
                running_cfg.splitlines(),
                fromfile=f"{hostname}/previous",
                tofile=f"{hostname}/{snapshot_path.name}",
                lineterm="",
            )
        )
        (device_dir / f"{hostname}_{timestamp}.diff").write_text(
            "\n".join(diff_lines) + "\n", encoding="utf-8"
        )

    try:
        snapshot_display = str(snapshot_path.relative_to(repo_root))
    except ValueError:
        snapshot_display = str(snapshot_path)

    return {
        "hostname": hostname,
        "host": device["host"],
        "snapshot": snapshot_display,
        "bytes": len(running_cfg.encode("utf-8")),
        "changed_since_last": changed,
        "diff_line_count": len(diff_lines),
    }


def run_backups(
    repo_root: Path,
    inventory_path: Path,
    backup_root: Path,
    username: str = "",
    password: str = "",
    secret: str = "",
    simulate: bool = False,
    max_workers: int = 5,
) -> list[dict[str, Any]]:
    """Run concurrent backups across all inventory devices and save summary JSON."""
    devices = load_inventory(inventory_path)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(
                backup_single_device,
                device,
                repo_root,
                backup_root,
                username,
                password,
                secret,
                simulate,
                timestamp,
            )
            for device in devices
        ]
        for future in as_completed(futures):
            results.append(future.result())

    results.sort(key=lambda item: item["hostname"])
    backup_root.mkdir(parents=True, exist_ok=True)
    summary_path = backup_root / "backup_summary.json"
    summary_path.write_text(
        json.dumps({"timestamp_utc": timestamp, "simulate": simulate, "devices": results}, indent=2),
        encoding="utf-8",
    )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up Cisco IOS device configs via Netmiko.")
    parser.add_argument("--inventory", default="inventory/devices.json", help="Path to device inventory JSON")
    parser.add_argument("--output-dir", default="backups", help="Directory for config backups")
    parser.add_argument("--username", default=os.getenv("NET_USER", "netops"))
    parser.add_argument("--password", default=os.getenv("NET_PASS", ""))
    parser.add_argument("--secret", default=os.getenv("NET_SECRET", ""))
    parser.add_argument("--simulate", action="store_true", help="Run against local baseline configs without SSH")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    results = run_backups(
        repo_root=repo_root,
        inventory_path=repo_root / args.inventory,
        backup_root=repo_root / args.output_dir,
        username=args.username,
        password=args.password,
        secret=args.secret,
        simulate=args.simulate,
    )
    for item in results:
        print(f"[OK] {item['hostname']:<8} -> {item['snapshot']} ({item['bytes']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
