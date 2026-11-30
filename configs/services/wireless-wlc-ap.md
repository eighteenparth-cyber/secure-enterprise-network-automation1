# Secure Wireless LAN Design (WPA2/WPA3)

## Overview
Both Headquarters (`HQ-WLC1` + `HQ-AP1`) and Branch (`BR-AP1`) broadcast two logically segmented SSIDs mapped to separate 802.1Q VLANs, enforcing strict corporate/guest separation.

## SSID Profiles

| Parameter | Corporate SSID | Guest SSID |
|---|---|---|
| **SSID Name** | `Corp-WiFi` | `Guest-WiFi` |
| **Security Mode** | WPA2/WPA3-Enterprise (802.1X / EAP-TLS or PEAP) | WPA2/WPA3-Personal (PSK / SAE Transition Mode) |
| **Encryption** | AES-CCMP-128 / GCMP-256 | AES-CCMP-128 |
| **PMF (802.11w)** | Required (WPA3) / Capable (WPA2) | Capable / Required on WPA3 clients |
| **Authentication Server** | `AAA-01` (`10.10.1.145`, RADIUS port `1812`) | Local PSK (`GuestPortal#2026!`) |
| **Mapped VLAN** | VLAN 10 (`STAFF`) | VLAN 30 (`GUEST`) |
| **HQ Subnet** | `10.10.0.0/24` | `10.10.1.0/25` |
| **Branch Subnet** | `10.10.2.0/25` | `10.10.2.128/26` |
| **Client Isolation (P2P Blocking)** | Disabled (normal corporate access) | **Enabled** (blocks guest-to-guest lateral traffic) |
| **ACL Applied** | `ACL_HQ_STAFF_IN` / `ACL_BR_STAFF_IN` | `ACL_HQ_GUEST_IN` / `ACL_BR_GUEST_IN` |

## Cisco WLC / AP CLI Reference (`HQ-WLC1` / `BR-AP1`)

```text
! --- HQ-WLC1 Management & RADIUS ---
config interface address management 10.10.1.195 255.255.255.224 10.10.1.193
config radius auth add 1 10.10.1.145 1812 ascii RadiusShared#2026!

! --- Dynamic Interfaces for Staff & Guest ---
config interface create staff-vlan10 10
config interface address dynamic-interface staff-vlan10 10.10.0.10 255.255.255.0 10.10.0.1
config interface dhcp dynamic-interface staff-vlan10 primary 10.10.3.1

config interface create guest-vlan30 30
config interface address dynamic-interface guest-vlan30 10.10.1.10 255.255.255.128 10.10.1.1
config interface dhcp dynamic-interface guest-vlan30 primary 10.10.3.1

! --- WLAN 1: Corp-WiFi (WPA2/WPA3-Enterprise -> VLAN 10) ---
config wlan create 1 Corp-WiFi Corp-WiFi
config wlan interface 1 staff-vlan10
config wlan security wpa enable 1
config wlan security wpa wpa2 enable 1
config wlan security wpa wpa2 ciphers aes enable 1
config wlan security wpa akm 802.1x enable 1
config wlan security pmf optional 1
config wlan radius_server auth add 1 1
config wlan enable 1

! --- WLAN 2: Guest-WiFi (WPA2/WPA3-PSK + P2P Isolation -> VLAN 30) ---
config wlan create 2 Guest-WiFi Guest-WiFi
config wlan interface 2 guest-vlan30
config wlan security wpa enable 2
config wlan security wpa wpa2 enable 2
config wlan security wpa wpa2 ciphers aes enable 2
config wlan security wpa akm psk set-key ascii GuestPortal#2026! 2
config wlan peer-blocking drop 2
config wlan enable 2
```
