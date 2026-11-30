# Secure Small Enterprise Network with Automation

[![Network Automation & Config Audit CI](https://github.com/eighteenparth-cyber/secure-enterprise-network-automation1/actions/workflows/ci.yml/badge.svg)](https://github.com/eighteenparth-cyber/secure-enterprise-network-automation1/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

A complete 2-site enterprise network architecture (**Headquarters + Branch + Simulated ISP**) engineered with VLSM subnetting, VLAN segmentation, least-privilege ACLs, OSPFv2, NAT/PAT, site-to-site GRE-over-IPsec VPN, secure WPA2/WPA3 Wi-Fi, device hardening, Syslog/SNMPv3 monitoring, and **Python (Netmiko)** automation.

![Enterprise Topology](./docs/topology.svg)

## Key Capabilities

- **2-Site VLSM Architecture (`10.10.0.0/20`)**: Zero-overlap, largest-to-smallest VLSM allocation across HQ, Branch, P2P transit, IPsec tunnel, backup failover, and router loopbacks ([IP Plan](./docs/ip-plan.md) | [JSON](./docs/vlsm-plan.json)).
- **4-VLAN Segmentation & Least-Privilege ACLs**:
  - `VLAN 10 (STAFF)`: Corporate wired/wireless users.
  - `VLAN 20 (SERVERS)`: DNS (`DNS-01`), Syslog/SNMP/Netmiko (`NMS-01`), AAA (`AAA-01`), App (`APP-01`).
  - `VLAN 30 (GUEST)`: Isolated guest Wi-Fi restricted to DHCP, DNS, and Internet via NAT (all RFC1918 subnets blocked).
  - `VLAN 99 (MGMT)`: Dedicated management plane for SSHv2, SNMPv3, and Syslog.
- **WAN Routing, NAT & IPsec VPN**:
  - **OSPFv2 (Area 0)** with MD5 authentication between `HQ-SW1`, `HQ-R1`, and `BR-R1`.
  - **GRE-over-IPsec (`Tunnel0`)** using AES-256 / SHA-256 / DH Group 14 as primary path (OSPF cost `10`), plus a secondary WAN failover path (`Gi0/2`, OSPF cost `100`).
  - **NAT/PAT Overload** on both edge routers with explicit VPN traffic exemption (`ACL_NAT_PAT`).
- **Services & Wireless**:
  - Centralized HQ DHCP (via `ip helper-address` relay) + local Branch DHCP pools, internal DNS zone ([dns-zone.db](./configs/services/dns-zone.db)), and WPA2/WPA3-Enterprise (`Corp-WiFi`) + WPA2/WPA3-PSK with P2P isolation (`Guest-WiFi`) ([Wireless Design](./configs/services/wireless-wlc-ap.md)).
- **Hardening & Monitoring**:
  - SSHv2-only VTY access restricted by ACL, `aaa new-model` (TACACS+ with local fallback), Port Security + sticky MAC + DHCP Snooping + DAI + BPDU Guard + unused ports in `VLAN 999 (BLACKHOLE)`, Syslog (`10.10.1.140`), and SNMPv3 (`authPriv`).
- **Python Netmiko Automation & CI**:
  - Concurrent running-config backups with unified diff tracking ([backup_configs.py](./automation/backup_configs.py)).
  - Declarative VLAN & 802.1Q trunk provisioning + `show vlan brief` verification ([provision_vlans.py](./automation/provision_vlans.py)).
  - Automated VLSM math, security baseline audit, ping/traceroute, and OSPF failover validation ([validate_network.py](./automation/validate_network.py)).

## Repository Structure

```text
├── .github/workflows/ci.yml        # Automated CI checks on push/PR
├── automation/
│   ├── backup_configs.py           # Concurrent Netmiko config backup + diff generator
│   ├── netmiko_client.py           # Netmiko SSH wrapper + offline IOS simulator
│   ├── provision_vlans.py          # Automated VLAN/trunk deployment + verification
│   └── validate_network.py         # VLSM, security audit, ping/traceroute & failover checks
├── configs/
│   ├── hq/                         # HQ-R1.cfg, HQ-SW1.cfg, HQ-SW2.cfg
│   ├── branch/                     # BR-R1.cfg, BR-SW1.cfg
│   ├── isp/                        # ISP-R1.cfg
│   └── services/                   # dns-zone.db, wireless-wlc-ap.md
├── docs/
│   ├── ip-plan.md / .csv / .json   # Full VLSM subnetting and host tables
│   ├── topology.md / topology.svg  # Architecture & physical cabling matrix
│   ├── packet-tracer-gns3-guide.md # Lab assembly instructions for PT 8.2+ / GNS3
│   └── validation-report.md        # Ping, traceroute, ACL, and failover test plan
├── inventory/
│   ├── devices.json                # Netmiko target inventory
│   └── vlans.json                  # Declarative VLAN and trunk matrix
└── tests/
    └── test_network_automation.py  # Unit & integration test suite
```

## Quick Start

### 1. Run Offline Validation & Tests (No Lab Required)
```bash
python -m unittest discover -s tests -v
python -m automation.provision_vlans --simulate
python -m automation.backup_configs --simulate
python -m automation.validate_network --simulate
```

### 2. Run Against Live GNS3 / Lab Devices
```bash
pip install -r requirements.txt
export NET_USER=netops
export NET_PASS=<password>
export NET_SECRET=<enable-secret>

python -m automation.provision_vlans
python -m automation.backup_configs
python -m automation.validate_network
```

See [docs/packet-tracer-gns3-guide.md](./docs/packet-tracer-gns3-guide.md) to build and simulate the topology in Cisco Packet Tracer or GNS3.
