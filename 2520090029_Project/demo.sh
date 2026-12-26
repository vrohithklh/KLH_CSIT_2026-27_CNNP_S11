#!/bin/bash
# One-command demo for viva: ./demo.sh  (press Enter between sections)
cd "$(dirname "$0")"
pause(){ echo; read -p ">>> Press Enter for next: $1" _; echo; }
sudo -v
echo "===== Adaptive Campus Network - CO1 to CO3 demo ====="
echo "--- CO3 VLSM addressing (60% growth) + CO1 worked numbers ---"
python3 app/core.py
pause "build topology"
./setup_topology.sh
sudo ip netns list
sudo ip netns exec cse ping -c3 172.16.7.10
sudo ip netns exec r1 ip route
pause "start services, CO2 tests"
./start_services.sh
sudo ip netns exec cse python3 app/campus_app.py http 172.16.7.10
sudo ip netns exec cse python3 app/campus_app.py transfer 172.16.7.10 --mb 1
sudo ip netns exec cse python3 app/campus_app.py udp-probe 172.16.7.10 --count 50
pause "CO3 DNS + DHCP relay"
sudo ip netns exec cse python3 app/campus_app.py dns-query 172.16.7.10 srv.campus.local
sudo ip netns exec cse python3 app/campus_app.py dhcp-client
pause "CO1 baseline vs impairment"
sudo ip netns exec cse python3 app/measure.py 172.16.7.10
./traffic_and_faults.sh impair
sudo ip netns exec cse python3 app/measure.py 172.16.7.10
sudo ip netns exec cse python3 app/campus_app.py transfer 172.16.7.10 --mb 1
./traffic_and_faults.sh clear-impair
pause "intelligent traffic management (QoS) + fault monitor"
./traffic_and_faults.sh qos
sudo ip netns exec cse python3 app/campus_app.py transfer 172.16.7.10 --mb 1
sudo ip netns exec cse python3 app/monitor.py 5
pause "fault injection: primary uplink failover"
./traffic_and_faults.sh failover
sudo ip netns exec cse ping -c3 10.0.0.10
./traffic_and_faults.sh restore
echo
echo "===== DEMO COMPLETE. Topology still up for questions. ====="
echo "When finished: ./teardown.sh"
