#!/bin/bash
sudo pkill -f campus_app.py 2>/dev/null || true
for ns in cse ece lib srv r1 r2 isp; do sudo ip netns del $ns 2>/dev/null || true; done
echo "cleaned"
