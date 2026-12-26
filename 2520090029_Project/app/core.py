#!/usr/bin/env python3
"""CO1 metrics + CO3 VLSM + link-state routing (stdlib only)."""
import ipaddress, math, statistics

def vlsm(base, demands):
    """demands: [(name, hosts_now)] -> plan sized for 60% growth, largest first."""
    net = ipaddress.ip_network(base); cursor = int(net.network_address); out=[]
    for name, hosts in sorted(demands, key=lambda x:-x[1]):
        need = math.ceil(hosts*1.6)+2  # +60% growth, network+broadcast
        bits = math.ceil(math.log2(need)); size = 1 << bits; prefix = 32-bits
        cursor = (cursor + size - 1)//size*size
        subnet = ipaddress.ip_network((cursor, prefix))
        if not subnet.subnet_of(net): raise ValueError(f"{name} does not fit in {base}")
        out.append(dict(name=name, hosts_now=hosts, hosts_60pct=math.ceil(hosts*1.6),
                        subnet=str(subnet), gateway=str(subnet.network_address+1),
                        usable=subnet.num_addresses-2,
                        first=str(subnet.network_address+2), last=str(subnet.broadcast_address-1)))
        cursor += size
    return out

def serialization_delay_s(packet_bytes, link_bps): return packet_bytes*8/link_bps
def propagation_delay_s(distance_m, speed=2e8): return distance_m/speed
def bdp_bytes(bps, rtt_s): return bps*rtt_s/8
def littles_law(arrival_rate, time_in_system): return arrival_rate*time_in_system  # L=lambda*W
def mm1_delay_s(service_rate, arrival_rate):
    if arrival_rate >= service_rate: return math.inf
    return 1/(service_rate-arrival_rate)
def header_overhead_pct(payload, headers): return 100*headers/(payload+headers)
def percentile(data, p):
    if not data: return 0.0
    s=sorted(data); k=(len(s)-1)*p/100; f=math.floor(k); c=math.ceil(k)
    return s[int(k)] if f==c else s[f]*(c-k)+s[c]*(k-f)
def jitter_ms(rtts_ms):
    return statistics.mean(abs(b-a) for a,b in zip(rtts_ms, rtts_ms[1:])) if len(rtts_ms)>1 else 0.0
def throughput_mbps(nbytes, seconds): return nbytes*8/seconds/1e6 if seconds else 0.0

def dijkstra(graph, src):
    """graph: {node:{nbr:cost}} -> (dist, prev). This is the OSPF SPF step."""
    import heapq
    dist={n:math.inf for n in graph}; prev={}; dist[src]=0; pq=[(0,src)]
    while pq:
        d,u=heapq.heappop(pq)
        if d>dist[u]: continue
        for v,c in graph.get(u,{}).items():
            if d+c < dist.get(v,math.inf):
                dist[v]=d+c; prev[v]=u; heapq.heappush(pq,(dist[v],v))
    return dist,prev

def path(prev, src, dst):
    p=[dst]
    while p[-1]!=src:
        if p[-1] not in prev: return []
        p.append(prev[p[-1]])
    return list(reversed(p))

CAMPUS_DEMANDS=[("CSE",500),("ECE",250),("Library",100),("Servers",50),("Management",20)]
# r1=core, r2=backup core, isp=uplink. Costs: primary cheap, backup dearer.
TOPOLOGY={"cse":{"r1":1},"ece":{"r1":1},"lib":{"r1":1},"srv":{"r1":1},
          "r1":{"cse":1,"ece":1,"lib":1,"srv":1,"r2":2,"isp":1},
          "r2":{"r1":2,"isp":5},"isp":{"r1":1,"r2":5}}

if __name__=="__main__":
    print("=== CO3 VLSM plan: 172.16.0.0/16, sized for 60% growth ===")
    for r in vlsm("172.16.0.0/16", CAMPUS_DEMANDS):
        print(f"{r['name']:11} now={r['hosts_now']:4} +60%={r['hosts_60pct']:4} "
              f"{r['subnet']:18} gw={r['gateway']:15} usable={r['usable']}")
    print("\n=== CO3 link-state (OSPF SPF / Dijkstra) from r1 ===")
    d,p=dijkstra(TOPOLOGY,"r1")
    for n in sorted(d): print(f"r1 -> {n:4} cost={d[n]} path={' -> '.join(path(p,'r1',n))}")
    broken={k:dict(v) for k,v in TOPOLOGY.items()}
    del broken["r1"]["isp"]; del broken["isp"]["r1"]   # primary uplink fails
    d,p=dijkstra(broken,"r1")
    print(f"After r1-isp failure: r1 -> isp cost={d['isp']} path={' -> '.join(path(p,'r1','isp'))}")
    print("\n=== CO1 worked numbers ===")
    print(f"Serialization 1500B @100Mbps : {serialization_delay_s(1500,100e6)*1e6:.1f} us")
    print(f"Propagation 2km fibre        : {propagation_delay_s(2000)*1e6:.1f} us")
    print(f"BDP 100Mbps x 20ms RTT       : {bdp_bytes(100e6,0.020)/1024:.1f} KiB in flight")
    print(f"Little's Law 500 req/s x 0.2s: L = {littles_law(500,0.2):.0f} requests in system")
    print(f"M/M/1 mu=1000 lambda=800     : {mm1_delay_s(1000,800)*1000:.1f} ms (knee as rho->1)")
    print(f"Header overhead 1460B payload: {header_overhead_pct(1460,40):.2f}% (TCP+IP 40B)")
