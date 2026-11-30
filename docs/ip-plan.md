# VLSM IP Addressing Plan & VLAN Design

## Supernet Allocation
- **Enterprise RFC1918 Supernet:** `10.10.0.0/20` (`10.10.0.0` – `10.10.15.255`)
- **Simulated Public WAN (RFC 5737 TEST-NET-3):** `203.0.113.0/24`
- **Simulated Internet Services (RFC 5737 TEST-NET-2):** `198.51.100.0/24`

## VLAN Segmentation Matrix

| VLAN ID | Name | Security Zone | Least-Privilege Policy |
|---|---|---|---|
| **10** | `STAFF` | Corporate LAN / Wi-Fi | Access to `SERVERS`, `BRANCH STAFF`, and Internet (NAT). Blocked from `GUEST` and restricted on `MGMT` (SSH/HTTPS only from admin IPs). |
| **20** | `SERVERS` | Internal Services | Hosts DNS, AAA (RADIUS/TACACS+), Syslog, SNMP, and internal apps. Reachable from `STAFF` and `MGMT`. |
| **30** | `GUEST` | Untrusted Visitor | DHCP + DNS (UDP/TCP 53 to `10.10.1.135` only) + Internet via NAT. **Explicitly denied** from all RFC1918 (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`). |
| **99** | `MGMT` | Infrastructure Mgmt | Dedicated management plane for SSHv2, SNMPv3, Syslog, and Netmiko automation. |

## VLSM Subnet Table (Allocated Largest-to-Smallest)

| Site | Segment | VLAN | Subnet / CIDR | Subnet Mask | Usable Range | Gateway | Required / Capacity |
|---|---|---|---|---|---|---|---|
| **HQ** | Staff LAN/Wi-Fi | 10 | `10.10.0.0/24` | `255.255.255.0` | `10.10.0.1` – `10.10.0.254` | `10.10.0.1` (`HQ-SW1`) | 200 / 254 |
| **HQ** | Guest Wi-Fi | 30 | `10.10.1.0/25` | `255.255.255.128` | `10.10.1.1` – `10.10.1.126` | `10.10.1.1` (`HQ-SW1`) | 120 / 126 |
| **HQ** | Servers | 20 | `10.10.1.128/26` | `255.255.255.192` | `10.10.1.129` – `10.10.1.190` | `10.10.1.129` (`HQ-SW1`) | 50 / 62 |
| **HQ** | Management | 99 | `10.10.1.192/27` | `255.255.255.224` | `10.10.1.193` – `10.10.1.222` | `10.10.1.193` (`HQ-SW1`) | 25 / 30 |
| **HQ** | *Reserved Growth* | — | `10.10.1.224/27` | `255.255.255.224` | — | — | Future use |
| **Branch** | Staff LAN/Wi-Fi | 10 | `10.10.2.0/25` | `255.255.255.128` | `10.10.2.1` – `10.10.2.126` | `10.10.2.1` (`BR-R1`) | 100 / 126 |
| **Branch** | Guest Wi-Fi | 30 | `10.10.2.128/26` | `255.255.255.192` | `10.10.2.129` – `10.10.2.190` | `10.10.2.129` (`BR-R1`) | 60 / 62 |
| **Branch** | Local Services | 20 | `10.10.2.192/27` | `255.255.255.224` | `10.10.2.193` – `10.10.2.222` | `10.10.2.193` (`BR-R1`) | 25 / 30 |
| **Branch** | Management | 99 | `10.10.2.224/28` | `255.255.255.240` | `10.10.2.225` – `10.10.2.238` | `10.10.2.225` (`BR-R1`) | 12 / 14 |
| **Branch** | *Reserved Growth* | — | `10.10.2.240/28` | `255.255.255.240` | — | — | Future use |
| **HQ** | Core-Edge Transit | — | `10.10.3.0/30` | `255.255.255.252` | `10.10.3.1` – `10.10.3.2` | P2P (`HQ-R1` <-> `HQ-SW1`) | 2 / 2 |
| **WAN** | IPsec GRE Tunnel0 | — | `10.10.3.4/30` | `255.255.255.252` | `10.10.3.5` – `10.10.3.6` | P2P (`HQ-R1` <-> `BR-R1`) | 2 / 2 |
| **WAN** | Backup MPLS Link | — | `10.10.3.8/30` | `255.255.255.252` | `10.10.3.9` – `10.10.3.10` | P2P (`HQ-R1` <-> `BR-R1`) | 2 / 2 |
| **Core** | Router Loopbacks | — | `10.10.3.16/28` | `255.255.255.240` | `10.10.3.17` – `10.10.3.19` | OSPF Router-IDs | 3 / 14 |
| **ISP** | HQ WAN Link | — | `203.0.113.0/30` | `255.255.255.252` | `203.0.113.1` – `203.0.113.2` | `203.0.113.1` (`ISP-R1`) | 2 / 2 |
| **ISP** | Branch WAN Link | — | `203.0.113.4/30` | `255.255.255.252` | `203.0.113.5` – `203.0.113.6` | `203.0.113.5` (`ISP-R1`) | 2 / 2 |
| **ISP** | Internet Test Net | — | `198.51.100.0/24` | `255.255.255.0` | `198.51.100.1` – `198.51.100.254` | `198.51.100.1` (`ISP-R1`) | Test Web |

## Key Static Host Assignments

| Device / Server | Interface / VLAN | IP Address | Role |
|---|---|---|---|
| `HQ-R1` | `Gi0/0` (WAN) | `203.0.113.2/30` | HQ Edge Router, NAT/PAT, IPsec VPN, OSPF |
| `HQ-R1` | `Gi0/1` (Transit) | `10.10.3.1/30` | Routed uplink to `HQ-SW1` |
| `HQ-R1` | `Tunnel0` (IPsec) | `10.10.3.5/30` | Primary encrypted WAN to `BR-R1` (OSPF cost 10) |
| `HQ-R1` | `Gi0/2` (Backup) | `10.10.3.9/30` | Backup WAN to `BR-R1` (OSPF cost 100) |
| `HQ-R1` | `Loopback0` | `10.10.3.17/32` | OSPF Router-ID & SSH/SNMP source |
| `HQ-SW1` | `Gi1/0/1` (Routed) | `10.10.3.2/30` | L3 Core Switch uplink to `HQ-R1` |
| `HQ-SW1` | `Vlan10/20/30/99` | `.0.1` / `.1.129` / `.1.1` / `.1.193` | HQ Inter-VLAN Routing SVIs + DHCP Relay |
| `HQ-SW1` | `Loopback0` | `10.10.3.18/32` | OSPF Router-ID |
| `HQ-SW2` | `Vlan99` | `10.10.1.194/27` | HQ Access Switch (Port-Security, Snooping) |
| `HQ-WLC1` | `Vlan99` | `10.10.1.195/27` | Wireless Controller (Corporate + Guest SSIDs) |
| `HQ-AP1` | `Vlan99` | `10.10.1.196/27` | Lightweight AP (HQ Wireless) |
| `DNS-01` | `Vlan20` | `10.10.1.135/26` | Internal DNS (`corp.enterprise.internal`) |
| `NMS-01` | `Vlan20` | `10.10.1.140/26` | Syslog + SNMPv3 + Netmiko Automation Host |
| `AAA-01` | `Vlan20` | `10.10.1.145/26` | RADIUS / TACACS+ Authentication Server |
| `APP-01` | `Vlan20` | `10.10.1.150/26` | Internal Enterprise Web/File Server |
| `BR-R1` | `Gi0/1` (WAN) | `203.0.113.6/30` | Branch Edge Router, NAT/PAT, IPsec VPN, ROAS |
| `BR-R1` | `Gi0/0.10/.20/.30/.99` | `.2.1` / `.2.193` / `.2.129` / `.2.225` | Branch Router-on-a-Stick + Local DHCP |
| `BR-R1` | `Tunnel0` (IPsec) | `10.10.3.6/30` | Primary encrypted WAN to `HQ-R1` (OSPF cost 10) |
| `BR-R1` | `Gi0/2` (Backup) | `10.10.3.10/30` | Backup WAN to `HQ-R1` (OSPF cost 100) |
| `BR-R1` | `Loopback0` | `10.10.3.19/32` | OSPF Router-ID |
| `BR-SW1` | `Vlan99` | `10.10.2.226/28` | Branch Access Switch (Port-Security, Snooping) |
| `BR-AP1` | `Vlan99` | `10.10.2.227/28` | Branch Access Point (WPA2/WPA3 Corp + Guest) |
| `BR-SRV01` | `Vlan20` | `10.10.2.200/27` | Branch Local Print/Cache Server |
| `ISP-R1` | `Gi0/0` / `Gi0/1` / `Gi0/2` | `203.0.113.1` / `.5` / `198.51.100.1` | Simulated ISP Backbone |
| `INET-WEB` | `Gi0/2` (Internet) | `198.51.100.10/24` | External Test Web Server (`8.8.8.8`/`198.51.100.10`) |
