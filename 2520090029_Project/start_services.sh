#!/bin/bash
# CO2/CO3 services: HTTP+framed TCP :9000, UDP :9999, DNS :53, DHCP :67 on srv; DHCP relay on r1
set -e; cd "$(dirname "$0")"
sudo pkill -f campus_app.py 2>/dev/null || true; sleep 1
sudo ip netns exec srv nohup python3 app/campus_app.py serve --port 9000 >/tmp/campus-http.log 2>&1 &
sudo ip netns exec srv nohup python3 app/campus_app.py udp-server --port 9999 >/tmp/campus-udp.log 2>&1 &
sudo ip netns exec srv nohup python3 app/campus_app.py dns-server --port 53 >/tmp/campus-dns.log 2>&1 &
sudo ip netns exec srv nohup python3 app/campus_app.py dhcp-server --port 67 >/tmp/campus-dhcp.log 2>&1 &
sudo ip netns exec r1  nohup python3 app/campus_app.py dhcp-relay 172.16.7.10 >/tmp/campus-relay.log 2>&1 &
sleep 2
echo "services started; logs: /tmp/campus-*.log"
sudo ip netns exec srv ss -tulnp | grep -E '9000|9999|:53|:67' || true
