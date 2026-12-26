#!/usr/bin/env python3
"""CO1 baseline measurement: RTT percentiles/jitter/loss + delay budget."""
import re, subprocess, sys
sys.path.insert(0, __file__.rsplit("/",1)[0])
from core import percentile, jitter_ms, serialization_delay_s, bdp_bytes, littles_law

def ping(host, count=20):
    out=subprocess.run(["ping","-c",str(count),"-i","0.2",host],
                       capture_output=True,text=True).stdout
    rtts=[float(x) for x in re.findall(r"time[=<]([\d.]+) ms",out)]
    loss=re.search(r"([\d.]+)% packet loss",out)
    return rtts, float(loss.group(1)) if loss else 100.0, out

if __name__=="__main__":
    host=sys.argv[1] if len(sys.argv)>1 else "172.16.7.10"
    rtts,loss,_=ping(host)
    if not rtts: print(f"no replies from {host}, loss={loss}%"); sys.exit(1)
    print(f"target={host} samples={len(rtts)} loss={loss}%")
    print(f"RTT ms min={min(rtts):.3f} p50={percentile(rtts,50):.3f} "
          f"p95={percentile(rtts,95):.3f} p99={percentile(rtts,99):.3f} max={max(rtts):.3f}")
    print(f"jitter={jitter_ms(rtts):.3f} ms")
    print(f"serialization 1500B@100Mbps={serialization_delay_s(1500,100e6)*1e6:.0f} us; "
          f"BDP@100Mbps,p50RTT={bdp_bytes(100e6,percentile(rtts,50)/1000):.0f} B; "
          f"Little L(500/s,0.2s)={littles_law(500,0.2):.0f}")
