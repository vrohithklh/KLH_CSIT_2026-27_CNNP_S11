#!/usr/bin/env python3
"""CO2: epoll TCP server (framed echo + HTTP/1.1), UDP telemetry, DNS, DHCP, clients.
Framing = 4-byte big-endian length prefix (TCP is a byte stream, not messages)."""
import argparse, hashlib, os, selectors, socket, struct, sys, time

def send_frame(sock, data):
    sock.sendall(struct.pack(">I", len(data))+data)
def recv_exact(sock, n):
    buf=b""
    while len(buf)<n:
        chunk=sock.recv(n-len(buf))
        if not chunk: raise ConnectionError("peer closed")
        buf+=chunk
    return buf
def recv_frame(sock):
    return recv_exact(sock, struct.unpack(">I", recv_exact(sock,4))[0])

# ---------- CO2 server: non-blocking epoll event loop, backpressure ----------
def serve(port):
    srv=socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR,1)
    srv.bind(("0.0.0.0",port)); srv.listen(128); srv.setblocking(False)
    sel=selectors.DefaultSelector(); sel.register(srv, selectors.EVENT_READ, None)
    bufs={}; outbufs={}; closing=set()
    print(f"epoll server on :{port} (framed echo + HTTP/1.1)", flush=True)
    def flush(conn):
        """Backpressure: keep unsent bytes, ask epoll for EVENT_WRITE, never block."""
        while outbufs[conn]:
            try: sent=conn.send(outbufs[conn])
            except BlockingIOError: break
            if sent==0: raise ConnectionError
            del outbufs[conn][:sent]
        events=selectors.EVENT_READ | (selectors.EVENT_WRITE if outbufs[conn] else 0)
        sel.modify(conn, events, sel.get_key(conn).data)
        if not outbufs[conn] and conn in closing:
            raise ConnectionError
    while True:
        for key,mask in sel.select(timeout=5):
            if key.data is None:
                conn,addr=key.fileobj.accept(); conn.setblocking(False)
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY,1)  # Nagle off
                bufs[conn]=bytearray(); outbufs[conn]=bytearray()
                sel.register(conn, selectors.EVENT_READ, addr)
                print(f"accept {addr}", flush=True); continue
            conn=key.fileobj
            try:
                if mask & selectors.EVENT_WRITE: flush(conn)
                if mask & selectors.EVENT_READ:
                    data=conn.recv(65536)
                    if not data: raise ConnectionError
                    bufs[conn]+=data
                    # HTTP/1.1 request?
                    if bufs[conn].startswith((b"GET ",b"HEAD ")):
                        if b"\r\n\r\n" in bufs[conn]:
                            body=b"Adaptive Campus Network OK\n"
                            outbufs[conn]+=(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
                                  b"Content-Length: "+str(len(body)).encode()+
                                  b"\r\nConnection: close\r\n\r\n"+body)
                            closing.add(conn); flush(conn)
                    else:  # framed echo: reply only to complete frames (reassembly)
                        while len(bufs[conn])>=4:
                            n=struct.unpack(">I", bufs[conn][:4])[0]
                            if len(bufs[conn])<4+n: break
                            frame=bytes(bufs[conn][4:4+n]); del bufs[conn][:4+n]
                            outbufs[conn]+=struct.pack(">I",len(frame))+frame
                        if outbufs[conn]: flush(conn)
            except (ConnectionError, BrokenPipeError, OSError):
                try: sel.unregister(conn)
                except Exception: pass
                bufs.pop(conn,None); outbufs.pop(conn,None); closing.discard(conn); conn.close()

def transfer(host, port, megabytes):
    """Bidirectional 1 MB interoperability gate vs unmodified Linux TCP."""
    data=os.urandom(int(megabytes*1024*1024)); digest=hashlib.sha256(data).hexdigest()
    with socket.create_connection((host,port), timeout=30) as s:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY,1)
        t0=time.time(); send_frame(s,data); echo=recv_frame(s); dt=time.time()-t0
    ok = hashlib.sha256(echo).hexdigest()==digest
    print(f"sent={len(data)}B echoed={len(echo)}B sha256_match={ok} "
          f"time={dt:.3f}s throughput={len(data)*8/dt/1e6:.2f} Mbps (one-way payload)")
    return 0 if ok else 1

def http_get(host, port):
    with socket.create_connection((host,port), timeout=10) as s:
        s.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
        resp=b""
        while True:
            chunk=s.recv(4096)
            if not chunk: break
            resp+=chunk
    print(resp.decode(errors="replace")); return 0 if b"200 OK" in resp else 1

def udp_server(port):
    s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0",port))
    print(f"UDP telemetry echo on :{port}", flush=True)
    while True:
        data,addr=s.recvfrom(65535); s.sendto(data,addr)

def udp_probe(host, port, count):
    s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2); rtts=[]; lost=0
    for i in range(count):
        t0=time.time(); s.sendto(struct.pack(">I",i),(host,port))
        try:
            s.recvfrom(65535); rtts.append((time.time()-t0)*1000)
        except socket.timeout: lost+=1
    sys.path.insert(0, os.path.dirname(__file__))
    from core import percentile, jitter_ms
    if rtts:
        print(f"UDP probes={count} lost={lost} ({100*lost/count:.1f}%) "
              f"RTT ms min={min(rtts):.2f} p50={percentile(rtts,50):.2f} "
              f"p95={percentile(rtts,95):.2f} p99={percentile(rtts,99):.2f} max={max(rtts):.2f} "
              f"jitter={jitter_ms(rtts):.2f}ms")
    else: print(f"UDP probes={count} lost={lost} (100%)")
    return 0

# ---------- CO3 DNS zone campus.local (A records) ----------
ZONE={"srv.campus.local":"172.16.7.10","cse.campus.local":"172.16.0.10",
      "ece.campus.local":"172.16.4.10","lib.campus.local":"172.16.6.10",
      "gw.campus.local":"172.16.0.1"}
def dns_server(port):
    s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0",port))
    print(f"DNS campus.local on :{port} records={ZONE}", flush=True)
    while True:
        data,addr=s.recvfrom(512)
        tid,flags,qd=data[:2],data[2:4],data[4:6]
        # parse QNAME
        i=12; labels=[]
        while data[i]!=0:
            ln=data[i]; labels.append(data[i+1:i+1+ln].decode()); i+=1+ln
        name=".".join(labels); question=data[12:i+5]
        ip=ZONE.get(name)
        if ip:
            answer=b"\xc0\x0c"+struct.pack(">HHIH",1,1,300,4)+socket.inet_aton(ip)
            resp=tid+b"\x81\x80"+qd+b"\x00\x01\x00\x00\x00\x00"+question+answer
        else:
            resp=tid+b"\x81\x83"+qd+b"\x00\x00\x00\x00\x00\x00"+question  # NXDOMAIN
        s.sendto(resp,addr); print(f"DNS {name} -> {ip or 'NXDOMAIN'}", flush=True)

def dns_query(host, port, name):
    tid=b"\x12\x34"; qname=b"".join(bytes([len(p)])+p.encode() for p in name.split("."))+b"\x00"
    pkt=tid+b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"+qname+struct.pack(">HH",1,1)
    s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(5)
    s.sendto(pkt,(host,port)); data,_=s.recvfrom(512)
    print(f"{name} -> {socket.inet_ntoa(data[-4:])}"); return 0

# ---------- CO3 DHCP server + relay (DORA, giaddr) ----------
def dhcp_server(port, pool):
    s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR,1); s.bind(("0.0.0.0",port))
    leases={}; print(f"DHCP server :{port} pool={pool}", flush=True)
    while True:
        data,addr=s.recvfrom(1024)
        if len(data)<240: continue
        xid, chaddr, giaddr = data[4:8], data[28:34], data[24:28]
        msgtype=next((data[i+2] for i in range(240,len(data)-2) if data[i]==53),1)
        mac=chaddr.hex()
        if mac not in leases: leases[mac]=pool[len(leases)%len(pool)]
        offer_ip=leases[mac]; reply_type=2 if msgtype==1 else 5  # OFFER / ACK
        resp=bytearray(240); resp[0]=2; resp[1]=1; resp[2]=6; resp[4:8]=xid
        resp[16:20]=socket.inet_aton(offer_ip); resp[24:28]=giaddr; resp[28:34]=chaddr
        resp[236:240]=b"\x63\x82\x53\x63"
        opts=bytes([53,1,reply_type, 1,4])+socket.inet_aton("255.255.252.0")+\
             bytes([3,4])+socket.inet_aton("172.16.0.1")+\
             bytes([6,4])+socket.inet_aton("172.16.7.10")+bytes([51,4])+struct.pack(">I",86400)+b"\xff"
        dest=(socket.inet_ntoa(giaddr),67) if giaddr!=b"\x00\x00\x00\x00" else addr
        s.sendto(bytes(resp)+opts, dest)
        print(f"DHCP {'DISCOVER' if msgtype==1 else 'REQUEST'} mac={mac} -> "
              f"{'OFFER' if reply_type==2 else 'ACK'} {offer_ip} via giaddr={socket.inet_ntoa(giaddr)}", flush=True)

def dhcp_relay(server_ip):
    s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR,1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST,1); s.bind(("0.0.0.0",67))
    print(f"DHCP relay :67 -> server {server_ip}:67 (sets giaddr=172.16.0.1)", flush=True)
    while True:
        data,addr=s.recvfrom(1024)
        if data[0]==1:      # client -> server, stamp giaddr
            pkt=bytearray(data); pkt[24:28]=socket.inet_aton("172.16.0.1")
            s.sendto(bytes(pkt),(server_ip,67)); print(f"relay: forwarded DISCOVER/REQUEST from {addr}",flush=True)
        else:               # server -> client broadcast on campus LAN
            s.sendto(data,("172.16.3.255",68)); print("relay: broadcast OFFER/ACK to client",flush=True)

def dhcp_client():
    s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR,1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST,1)
    s.bind(("0.0.0.0",68)); s.settimeout(8)
    xid=os.urandom(4); mac=bytes.fromhex("020000000010")
    for msgtype,label in [(1,"DISCOVER"),(3,"REQUEST")]:
        pkt=bytearray(240); pkt[0]=1; pkt[1]=1; pkt[2]=6; pkt[4:8]=xid; pkt[28:34]=mac
        pkt[236:240]=b"\x63\x82\x53\x63"
        pkt+=bytes([53,1,msgtype,55,3,1,3,6,255])
        s.sendto(bytes(pkt),("255.255.255.255",67)); print(f"DHCP {label} sent (broadcast)")
        data,_=s.recvfrom(1024)
        print(f"DHCP reply: yiaddr={socket.inet_ntoa(data[16:20])} "
              f"giaddr={socket.inet_ntoa(data[24:28])}")
    return 0

if __name__=="__main__":
    ap=argparse.ArgumentParser(); sub=ap.add_subparsers(dest="cmd",required=True)
    for name in ["serve","udp-server","dns-server"]:
        p=sub.add_parser(name); p.add_argument("--port",type=int,required=True)
    p=sub.add_parser("transfer"); p.add_argument("host"); p.add_argument("--port",type=int,default=9000); p.add_argument("--mb",type=float,default=1)
    p=sub.add_parser("http"); p.add_argument("host"); p.add_argument("--port",type=int,default=9000)
    p=sub.add_parser("udp-probe"); p.add_argument("host"); p.add_argument("--port",type=int,default=9999); p.add_argument("--count",type=int,default=50)
    p=sub.add_parser("dns-query"); p.add_argument("host"); p.add_argument("name"); p.add_argument("--port",type=int,default=53)
    p=sub.add_parser("dhcp-server"); p.add_argument("--port",type=int,default=67)
    p=sub.add_parser("dhcp-relay"); p.add_argument("server")
    sub.add_parser("dhcp-client")
    a=ap.parse_args()
    if a.cmd=="serve": serve(a.port)
    elif a.cmd=="transfer": sys.exit(transfer(a.host,a.port,a.mb))
    elif a.cmd=="http": sys.exit(http_get(a.host,a.port))
    elif a.cmd=="udp-server": udp_server(a.port)
    elif a.cmd=="udp-probe": sys.exit(udp_probe(a.host,a.port,a.count))
    elif a.cmd=="dns-server": dns_server(a.port)
    elif a.cmd=="dns-query": sys.exit(dns_query(a.host,a.port,a.name))
    elif a.cmd=="dhcp-server": dhcp_server(a.port,[f"172.16.0.{100+i}" for i in range(50)])
    elif a.cmd=="dhcp-relay": dhcp_relay(a.server)
    elif a.cmd=="dhcp-client": sys.exit(dhcp_client())
