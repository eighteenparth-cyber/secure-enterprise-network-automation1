# Network Validation & Failure Test Plan

## 1. Automated Verification (Offline CI / `--simulate`)
These checks are executed directly by `python -m automation.validate_network --simulate` and `python -m unittest discover -s tests -v`:
- **VLSM Integrity**: Zero overlapping subnets across all 12 internal subnets inside `10.10.0.0/20`, valid gateways, and host capacity validation.
- **Security Hardening Audit**: Verifies SSHv2, AAA, password encryption, Syslog (`10.10.1.140`), SNMPv3 (`authPriv`), Port-Security, DHCP Snooping, BPDU Guard, and Guest RFC1918 isolation ACLs across all 5 enterprise configs.
- **Netmiko Automation Tests**: Verifies concurrent config backup + unified diff detection and VLAN provisioning/parsing.

## 2. Live Simulation Test Matrix (Packet Tracer / GNS3)

| Test ID | Test Case | Command / Procedure | Expected Result |
|---|---|---|---|
| **T-01** | DHCP & DNS Resolution | On HQ Staff PC (`VLAN 10`), renew DHCP and `nslookup app-01.corp.enterprise.internal` | Receives `10.10.0.50+`, resolves `10.10.1.150` from `10.10.1.135`. |
| **T-02** | Cross-Site Staff Connectivity | `ping 10.10.2.1` from HQ Staff PC & `traceroute 10.10.2.1` | 100% ICMP success; hop 2 traverses `Tunnel0` (`10.10.3.6`). |
| **T-03** | IPsec Encryption Check | `show crypto ipsec sa` on `HQ-R1` & `BR-R1` | `#pkts encaps` and `#pkts decaps` increment; status `ACTIVE`. |
| **T-04** | NAT/PAT Internet Access | `ping 198.51.100.10` from HQ/Branch Staff & Guest; run `show ip nat translations` | Translates `10.10.x.x` to `203.0.113.2` / `.6`; internal site-to-site traffic is NOT NATed. |
| **T-05** | Guest Least-Privilege ACL | From Guest Wi-Fi (`10.10.1.x`), ping `10.10.1.150` (`APP-01`) and `198.51.100.10` | `10.10.1.150` fails (`Administratively prohibited` / timeout); Internet `198.51.100.10` succeeds. |
| **T-06** | OSPF Convergence & Tunnel Failover | On `HQ-R1`: `int Tunnel0` -> `shutdown`; verify `show ip ospf neighbor` & `traceroute 10.10.2.1` | OSPF reconverges to backup WAN `Gi0/2` (`10.10.3.10`, cost 100); `no shutdown` preempts back to `Tunnel0` (cost 10). |
| **T-07** | Port-Security Enforcement | Connect a 3rd unauthorized MAC on `HQ-SW2 Fa0/1` | Security violation counter increments (`violation restrict`), Syslog alert sent to `10.10.1.140`. |
| **T-08** | Hardening & Telemetry | Attempt Telnet (`telnet 10.10.1.194`) vs SSH (`ssh netops@10.10.1.194`); check `NMS-01` | Telnet refused; SSHv2 prompts AAA login; Syslog & SNMPv3 `snmpwalk` succeed from `10.10.1.140`. |
