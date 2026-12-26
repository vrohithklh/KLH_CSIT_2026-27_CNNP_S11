# Design and Development of an Adaptive Campus Network with Intelligent Traffic Management and Fault Detection
CNNP project — implemented up to CO3 on a single Ubuntu laptop using Linux network
namespaces (7 virtual nodes), Python 3 stdlib, iproute2/tc and iptables. No extra VMs.

## Topology
cse 172.16.0.10/22 ─┐
ece 172.16.4.10/23 ─┤
lib 172.16.6.10/24 ─┼─ r1 core ── isp (uplink 1, primary)
srv 172.16.7.10/25 ─┘     └── r2 backup core ── isp (uplink 2)
IPv6: fd00:1::/64 (CSE), fd00:4::/64 (servers). NAT (MASQUERADE) on r1 and r2.

## CO mapping
- CO1 Measured system: app/measure.py (RTT p50/p95/p99, jitter, loss),
  app/core.py (serialization, propagation, BDP, Little's Law, M/M/1 knee,
  header overhead), tc netem impairment, baseline vs impaired comparison,
  monitor.py synthetic probes (catches "dashboard green, users broken").
- CO2 Being the stack: app/campus_app.py epoll non-blocking server, length-prefix
  framing/reassembly, HTTP/1.1, TCP_NODELAY (Nagle), UDP telemetry, 1 MB
  bidirectional framed transfer with SHA-256 check, DNS client.
- CO3 Addressing/routing: VLSM plan for 60% growth (app/core.py), IPv6, DHCP
  server + relay (giaddr) DORA, DNS zone campus.local, longest-prefix/default
  routes with metrics, ARP (ip neigh), NAT, link-state Dijkstra SPF, second
  uplink failover with measured convergence (target <5 s), tc HTB intelligent
  traffic management (priority classes by service).

## Run order (Ubuntu)
sudo apt update && sudo apt install -y iproute2 iptables iputils-ping tcpdump bc python3
chmod +x *.sh
python3 run_tests.py && python3 app/core.py
./setup_topology.sh
./start_services.sh
sudo ip netns exec cse ping -c3 172.16.7.10
sudo ip netns exec cse python3 app/campus_app.py http 172.16.7.10
sudo ip netns exec cse python3 app/campus_app.py transfer 172.16.7.10 --mb 1
sudo ip netns exec cse python3 app/campus_app.py udp-probe 172.16.7.10 --count 50
sudo ip netns exec cse python3 app/campus_app.py dns-query 172.16.7.10 srv.campus.local
sudo ip netns exec cse python3 app/campus_app.py dhcp-client
sudo ip netns exec cse python3 app/measure.py 172.16.7.10
./traffic_and_faults.sh qos
./traffic_and_faults.sh impair   # then re-run measure/transfer, then clear-impair
./traffic_and_faults.sh failover # then restore
sudo ip netns exec cse python3 app/monitor.py 10
./teardown.sh
