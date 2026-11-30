# Cisco Packet Tracer & GNS3 Lab Setup Guide

## Recommended Device Models

| Logical Node | Cisco Packet Tracer 8.2+ | GNS3 Appliance |
|---|---|---|
| `HQ-R1`, `BR-R1`, `ISP-R1` | Cisco 2911 or 4321 ISR (enable `securityk9` license for IPsec) | Cisco IOSv / c7200 |
| `HQ-SW1` | Catalyst 3560-24PS or 3650-24PS (L3 Switch) | Cisco IOSvL2 |
| `HQ-SW2`, `BR-SW1` | Catalyst 2960-24TT | Cisco IOSvL2 |
| `HQ-WLC1` | WLC-2504 (or WLC-3504) | Virtual WLC / vSZ |
| `HQ-AP1`, `BR-AP1` | LAP-PT / AP-PT | Virtual AP / Bridge |
| `DNS-01`, `NMS-01`, `AAA-01`, `APP-01`, `INET-WEB` | PT Server-PT | Ubuntu / Alpine Docker containers |

## Step-by-Step Build Instructions

1. **Place & Cable Devices**: Follow the Physical Cabling Matrix in [topology.md](./topology.md).
2. **Apply Baseline Configurations**:
   - Paste [HQ-R1.cfg](../configs/hq/HQ-R1.cfg) into `HQ-R1`
   - Paste [HQ-SW1.cfg](../configs/hq/HQ-SW1.cfg) into `HQ-SW1`
   - Paste [HQ-SW2.cfg](../configs/hq/HQ-SW2.cfg) into `HQ-SW2`
   - Paste [BR-R1.cfg](../configs/branch/BR-R1.cfg) into `BR-R1`
   - Paste [BR-SW1.cfg](../configs/branch/BR-SW1.cfg) into `BR-SW1`
   - Paste [ISP-R1.cfg](../configs/isp/ISP-R1.cfg) into `ISP-R1`
3. **Configure Server Farm (`VLAN 20: 10.10.1.128/26`)**:
   - `DNS-01` (`10.10.1.135/26`, GW `10.10.1.129`): Enable DNS service and load [dns-zone.db](../configs/services/dns-zone.db).
   - `NMS-01` (`10.10.1.140/26`, GW `10.10.1.129`): Enable Syslog UDP/514, SNMPv3 trap/poll (`netops`), and install Python + `netmiko`.
   - `AAA-01` (`10.10.1.145/26`, GW `10.10.1.129`): Enable TACACS+ (port 49, key `TacacsShared#2026!`) and RADIUS (port 1812, key `RadiusShared#2026!`).
4. **Configure Wireless (`HQ-WLC1`, `HQ-AP1`, `BR-AP1`)**:
   - Apply the SSID, WPA2/WPA3, RADIUS, and P2P client isolation settings from [wireless-wlc-ap.md](./../configs/services/wireless-wlc-ap.md).
5. **Run Python Automation from `NMS-01` (or GNS3 Host)**:
   ```bash
   pip install -r requirements.txt
   export NET_USER=netops
   export NET_PASS=<your-password>
   python -m automation.provision_vlans
   python -m automation.backup_configs
   python -m automation.validate_network
   ```
