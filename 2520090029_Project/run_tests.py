#!/usr/bin/env python3
import sys; sys.path.insert(0,"app")
from core import vlsm, dijkstra, path, percentile, CAMPUS_DEMANDS, TOPOLOGY
plan=vlsm("172.16.0.0/16",CAMPUS_DEMANDS)
assert [p["subnet"] for p in plan]==["172.16.0.0/22","172.16.4.0/23","172.16.6.0/24","172.16.7.0/25","172.16.7.128/26"], plan
d,p=dijkstra(TOPOLOGY,"r1"); assert path(p,"r1","isp")==["r1","isp"]
assert percentile([1,2,3,4],50)==2.5
print("ALL TESTS PASS"); [print(x) for x in plan]
