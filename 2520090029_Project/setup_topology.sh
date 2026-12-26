#!/bin/bash
# CO3 topology: 7 Linux namespaces on ONE Ubuntu laptop (no extra VMs needed)
# cse/ece/lib/srv --- r1 (core) --- isp (uplink 1)
#                        |  \------ r2 (backup core) --- isp (uplink 2)
set -e
cd "$(dirname "$0")"
./teardown.sh >/dev/null 2>&1 || true
for ns in cse ece lib srv r1 r2 isp; do
  sudo ip netns add $ns
  sudo ip netns exec $ns ip link set lo up
done
link(){ # link <nsA> <ifA> <nsB> <ifB>
  sudo ip link add $2 netns $1 type veth peer name $4 netns $3
  sudo ip netns exec $1 ip link set $2 up
  sudo ip netns exec $3 ip link set $4 up
}
link cse eth0 r1 v-cse
link ece eth0 r1 v-ece
link lib eth0 r1 v-lib
link srv eth0 r1 v-srv
link r1 v-r2 r2 v-r1
link r1 v-isp isp v-r1
link r2 v-isp isp v-r2
addr(){ sudo ip netns exec $1 ip addr add $3 dev $2; }
# VLSM subnets (60% growth) + IPv6 ULA
addr cse eth0 172.16.0.10/22;  addr r1 v-cse 172.16.0.1/22
addr ece eth0 172.16.4.10/23;  addr r1 v-ece 172.16.4.1/23
addr lib eth0 172.16.6.10/24;  addr r1 v-lib 172.16.6.1/24
addr srv eth0 172.16.7.10/25;  addr r1 v-srv 172.16.7.1/25
addr cse eth0 fd00:1::10/64;   addr r1 v-cse fd00:1::1/64
addr srv eth0 fd00:4::10/64;   addr r1 v-srv fd00:4::1/64
# Router /30 links
addr r1 v-r2 10.0.0.1/30;  addr r2 v-r1 10.0.0.2/30
addr r1 v-isp 10.0.0.5/30; addr isp v-r1 10.0.0.6/30
addr r2 v-isp 10.0.0.9/30; addr isp v-r2 10.0.0.10/30
for ns in r1 r2 isp; do sudo ip netns exec $ns sysctl -qw net.ipv4.ip_forward=1; done
route(){ sudo ip netns exec $1 ip route add $2; }
route cse "default via 172.16.0.1"; route ece "default via 172.16.4.1"
route lib "default via 172.16.6.1"; route srv "default via 172.16.7.1"
route r1 "default via 10.0.0.6 metric 100"     # uplink 1 (primary)
route r1 "default via 10.0.0.2 metric 200"     # uplink 2 via r2 (backup)
route r2 "default via 10.0.0.10"
route r2 "172.16.0.0/16 via 10.0.0.1"
route isp "172.16.0.0/16 via 10.0.0.5 metric 100"
route isp "172.16.0.0/16 via 10.0.0.9 metric 200"
# NAT at both uplinks (CO3)
sudo ip netns exec r1 iptables -t nat -A POSTROUTING -s 172.16.0.0/16 -o v-isp -j MASQUERADE
sudo ip netns exec r2 iptables -t nat -A POSTROUTING -s 172.16.0.0/16 -o v-isp -j MASQUERADE
echo "Topology up. Verify: sudo ip netns exec cse ping -c3 172.16.7.10"
