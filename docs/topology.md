# Enterprise Network Topology

## Logical Architecture

```mermaid
flowchart TB
    subgraph INTERNET["Simulated Internet & ISP (RFC 5737)"]
        INET["INET-WEB<br/>198.51.100.10/24"]
        ISPR1["ISP-R1<br/>Gi0/0: 203.0.113.1/30<br/>Gi0/1: 203.0.113.5/30<br/>Gi0/2: 198.51.100.1/24"]
        INET --- ISPR1
    end

    subgraph HQ["Site 1: Headquarters (10.10.0.0/21)"]
        HQR1["HQ-R1 (Edge Router)<br/>Lo0: 10.10.3.17/32<br/>Gi0/0: 203.0.113.2/30 (NAT)<br/>Gi0/1: 10.10.3.1/30 (OSPF)<br/>Tun0: 10.10.3.5/30 (IPsec)"]
        HQSW1["HQ-SW1 (L3 Core Switch)<br/>Lo0: 10.10.3.18/32<br/>Gi1/0/1: 10.10.3.2/30<br/>SVIs: V10/V20/V30/V99 + ACLs"]
        HQSW2["HQ-SW2 (Access Switch)<br/>V99 Mgmt: 10.10.1.194/27<br/>Port-Security + DHCP Snooping"]
        HQWLC["HQ-WLC1 + HQ-AP1<br/>Corp-WiFi (WPA2/WPA3-Ent, V10)<br/>Guest-WiFi (WPA2/WPA3-PSK, V30)"]
        HQSRV["Servers (VLAN 20: 10.10.1.128/26)<br/>DNS-01: .135 | NMS-01: .140<br/>AAA-01: .145 | APP-01: .150"]
        HQPC["Staff PCs (VLAN 10: 10.10.0.0/24)<br/>Guest Wi-Fi (VLAN 30: 10.10.1.0/25)"]

        HQR1 ---|"Gi0/1 <-> Gi1/0/1<br/>10.10.3.0/30 (OSPF Area 0)"| HQSW1
        HQSW1 ===|"802.1Q Trunk (10,20,30,99)"| HQSW2
        HQSW1 ---|"VLAN 20 Access"| HQSRV
        HQSW2 ---|"Trunk / Access"| HQWLC
        HQSW2 ---|"Access Ports"| HQPC
    end

    subgraph BR["Site 2: Branch Office (10.10.2.0/23)"]
        BRR1["BR-R1 (Branch Edge / ROAS)<br/>Lo0: 10.10.3.19/32<br/>Gi0/1: 203.0.113.6/30 (NAT)<br/>Gi0/0.10/.20/.30/.99 + ACLs<br/>Tun0: 10.10.3.6/30 (IPsec)"]
        BRSW1["BR-SW1 (Access Switch)<br/>V99 Mgmt: 10.10.2.226/28<br/>Port-Security + DHCP Snooping"]
        BRAP["BR-AP1<br/>Corp-WiFi (V10) | Guest-WiFi (V30)"]
        BRSRV["BR-SRV01<br/>VLAN 20: 10.10.2.200/27"]
        BRPC["Staff (VLAN 10: 10.10.2.0/25)<br/>Guest (VLAN 30: 10.10.2.128/26)"]

        BRR1 ===|"Gi0/0 <-> Gi0/1<br/>802.1Q Trunk (10,20,30,99)"| BRSW1
        BRSW1 ---|"Trunk"| BRAP
        BRSW1 ---|"VLAN 20"| BRSRV
        BRSW1 ---|"Access"| BRPC
    end

    ISPR1 ---|"WAN Link 1<br/>203.0.113.0/30"| HQR1
    ISPR1 ---|"WAN Link 2<br/>203.0.113.4/30"| BRR1
    HQR1 -.->|"Primary: GRE over IPsec Tunnel0<br/>10.10.3.4/30 (OSPF Cost 10)"| BRR1
    HQR1 -.-|"Backup WAN Link (Gi0/2)<br/>10.10.3.8/30 (OSPF Cost 100)"| BRR1
```

## Visual Topology Diagram

![Enterprise Network Topology](./topology.svg)

## Physical Cabling Matrix

| Source Device | Source Port | Target Device | Target Port | Link Type / Purpose |
|---|---|---|---|---|
| `HQ-R1` | `GigabitEthernet0/0` | `ISP-R1` | `GigabitEthernet0/0` | WAN Public (`203.0.113.0/30`) |
| `HQ-R1` | `GigabitEthernet0/1` | `HQ-SW1` | `GigabitEthernet1/0/1` | L3 Core Transit (`10.10.3.0/30`) |
| `HQ-R1` | `GigabitEthernet0/2` | `BR-R1` | `GigabitEthernet0/2` | Backup MPLS Failover (`10.10.3.8/30`) |
| `HQ-SW1` | `GigabitEthernet1/0/2` | `HQ-SW2` | `GigabitEthernet0/1` | 802.1Q Trunk (VLANs 10, 20, 30, 99) |
| `HQ-SW1` | `GigabitEthernet1/0/3-6` | `DNS-01`, `NMS-01`, `AAA-01`, `APP-01` | `eth0` | Access VLAN 20 (`SERVERS`) |
| `HQ-SW2` | `GigabitEthernet0/2` | `HQ-WLC1` | `Port 1` | 802.1Q Trunk (VLANs 10, 30, 99) |
| `HQ-SW2` | `GigabitEthernet0/3` | `HQ-AP1` | `Gi0` | 802.1Q Trunk (Native 99, VLANs 10, 30) |
| `HQ-SW2` | `FastEthernet0/1-12` | HQ Staff PCs | `NIC` | Access VLAN 10 (`STAFF` + Port-Security) |
| `BR-R1` | `GigabitEthernet0/1` | `ISP-R1` | `GigabitEthernet0/1` | WAN Public (`203.0.113.4/30`) |
| `BR-R1` | `GigabitEthernet0/0` | `BR-SW1` | `GigabitEthernet0/1` | 802.1Q ROAS Trunk (VLANs 10, 20, 30, 99) |
| `BR-SW1` | `GigabitEthernet0/2` | `BR-AP1` | `Gi0` | 802.1Q Trunk (Native 99, VLANs 10, 30) |
| `BR-SW1` | `FastEthernet0/1-10` | Branch Staff PCs | `NIC` | Access VLAN 10 (`STAFF` + Port-Security) |
| `BR-SW1` | `FastEthernet0/11` | `BR-SRV01` | `NIC` | Access VLAN 20 (`SERVERS`) |
| `ISP-R1` | `GigabitEthernet0/2` | `INET-WEB` | `NIC` | Simulated Internet (`198.51.100.0/24`) |
