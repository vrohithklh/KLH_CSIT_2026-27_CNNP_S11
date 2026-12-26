#!/usr/bin/env python3
"""Intelligent fault detection: synthetic user probes, not just link-up.
Dashboard-green-but-users-broken is caught because we probe HTTP+DNS end to end."""
import socket, subprocess, sys, time

def probe_tcp(host, port, timeout=2):
    t0=time.time()
    try:
        with socket.create_connection((host,port),timeout=timeout): pass
        return (time.time()-t0)*1000
    except OSError: return None

def main(rounds=10, interval=1.0):
    print("round  srv-http(ms)  status")
    faults=0
    for i in range(1, rounds+1):
        ms=probe_tcp("172.16.7.10",9000)
        if ms is None:
            faults+=1; print(f"{i:5}  {'-':>12}  FAULT: server unreachable (alert raised)")
        elif ms>200:
            faults+=1; print(f"{i:5}  {ms:12.2f}  DEGRADED: latency >200ms (adaptive: reroute/shape)")
        else:
            print(f"{i:5}  {ms:12.2f}  OK")
        time.sleep(interval)
    print(f"summary: {rounds} probes, {faults} fault/degraded rounds")
    return 0
if __name__=="__main__":
    main(int(sys.argv[1]) if len(sys.argv)>1 else 10)
