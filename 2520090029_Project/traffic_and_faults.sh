#!/bin/bash
# Intelligent traffic management (tc HTB priority) + impairment + fault/failover
# Usage: ./traffic_and_faults.sh qos|impair|clear-impair|failover|restore|stats
set -e
case "$1" in
qos)
  sudo ip netns exec r1 tc qdisc del dev v-cse root 2>/dev/null || true
  sudo ip netns exec r1 tc qdisc add dev v-cse root handle 1: htb default 30
  sudo ip netns exec r1 tc class add dev v-cse parent 1: classid 1:1 htb rate 100mbit
  sudo ip netns exec r1 tc class add dev v-cse parent 1:1 classid 1:10 htb rate 70mbit ceil 100mbit prio 0
  sudo ip netns exec r1 tc class add dev v-cse parent 1:1 classid 1:20 htb rate 20mbit ceil 100mbit prio 1
  sudo ip netns exec r1 tc class add dev v-cse parent 1:1 classid 1:30 htb rate 10mbit ceil 100mbit prio 2
  # Academic/HTTP (sport 9000) = high, bulk UDP telemetry (sport 9999) = low
  sudo ip netns exec r1 tc filter add dev v-cse protocol ip parent 1: prio 1 u32 match ip sport 9000 0xffff flowid 1:10
  sudo ip netns exec r1 tc filter add dev v-cse protocol ip parent 1: prio 2 u32 match ip sport 9999 0xffff flowid 1:30
  echo "QoS on: class 1:10=70M prio0 (HTTP), 1:20=20M, 1:30=10M prio2 (bulk)";;
impair)
  sudo ip netns exec r1 tc qdisc del dev v-srv root 2>/dev/null || true
  sudo ip netns exec r1 tc qdisc add dev v-srv root netem delay 50ms 10ms loss 2%
  echo "impairment on r1->srv: delay 50ms jitter 10ms loss 2%";;
clear-impair)
  sudo ip netns exec r1 tc qdisc del dev v-srv root 2>/dev/null || true
  echo "impairment cleared";;
failover)
  echo "FAULT INJECTED: primary uplink r1-isp down; measuring convergence..."
  START=$(date +%s.%N)
  sudo ip netns exec r1 ip link set v-isp down
  sudo ip netns exec isp ip route del 172.16.0.0/16 via 10.0.0.5 metric 100 2>/dev/null || true
  until sudo ip netns exec cse ping -c1 -W1 10.0.0.10 >/dev/null 2>&1; do sleep 0.2; done
  END=$(date +%s.%N)
  echo "converged via r2 (second uplink) in $(echo "$END-$START"|bc)s  [target <5s]"
  sudo ip netns exec r1 ip route get 10.0.0.10;;
restore)
  sudo ip netns exec r1 ip link set v-isp up
  sudo ip netns exec isp ip route add 172.16.0.0/16 via 10.0.0.5 metric 100 2>/dev/null || true
  echo "primary uplink restored";;
stats)
  sudo ip netns exec r1 tc -s class show dev v-cse || true
  sudo ip netns exec r1 ip -s link show v-cse;;
*) echo "usage: $0 qos|impair|clear-impair|failover|restore|stats"; exit 1;;
esac
