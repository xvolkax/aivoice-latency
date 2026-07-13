"""Probe outbound with a proper caller-ID (From). Tests whether the 403 is due
to From/CLI not being a valid owned DID. Tries combinations of From-number and
destination. Registers once, then INVITE per combo (CANCELs immediately)."""
import hashlib, re, socket, time, uuid

SERVER="dbb5b739.sip.vobiz.ai"; PORT=5060; USER="aivoiceout"; PASS="aivoiceout@"
# (from_cli, to_dest) combinations to probe
COMBOS=[
    ("918049280461","918789192262"),  # owned DID as From -> dial a mobile
    ("918049280461","911171366938"),
    ("aivoiceout",  "918049280461"),  # dial the new number itself
]
ip=socket.gethostbyname(SERVER)
md5=lambda s: hashlib.md5(s.encode()).hexdigest()
def pa(h): return {m.group(1).lower():m.group(2) for m in re.finditer(r'(\w+)="?([^",]+)"?',h)}
def dig(method,uri,a,nc="00000001"):
    ha1=md5(f"{USER}:{a.get('realm','')}:{PASS}"); ha2=md5(f"{method}:{uri}"); cn=uuid.uuid4().hex[:16]
    if a.get("qop"):
        r=md5(f"{ha1}:{a['nonce']}:{nc}:{cn}:auth:{ha2}")
        return (f'Digest username="{USER}", realm="{a["realm"]}", nonce="{a["nonce"]}", uri="{uri}", '
                f'response="{r}", qop=auth, nc={nc}, cnonce="{cn}"')
    r=md5(f"{ha1}:{a['nonce']}:{ha2}")
    return f'Digest username="{USER}", realm="{a["realm"]}", nonce="{a["nonce"]}", uri="{uri}", response="{r}"'
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.settimeout(5); s.bind(("0.0.0.0",0))
lip=socket.gethostbyname(socket.gethostname()); lport=s.getsockname()[1]
code=lambda d: int(re.match(r"SIP/2.0 (\d{3})",d.decode('utf-8','ignore')).group(1))

for frm,dest in COMBOS:
    cid=uuid.uuid4().hex; tag=uuid.uuid4().hex[:8]; br="z9hG4bK"+uuid.uuid4().hex[:16]
    uri=f"sip:{dest}@{SERVER}"
    frm_uri=f"sip:{frm}@{SERVER}"
    sdp=(f"v=0\r\no=- 1 1 IN IP4 {lip}\r\ns=t\r\nc=IN IP4 {lip}\r\nt=0 0\r\n"
         f"m=audio 40000 RTP/AVP 0\r\na=rtpmap:0 PCMU/8000\r\n")
    def inv(cseq,auth=None):
        L=[f"INVITE {uri} SIP/2.0",f"Via: SIP/2.0/UDP {lip}:{lport};branch={br};rport","Max-Forwards: 70",
           f"From: \"{frm}\" <{frm_uri}>;tag={tag}",f"To: <{uri}>",f"Call-ID: {cid}",f"CSeq: {cseq} INVITE",
           f"Contact: <{frm_uri.replace(SERVER, lip+':'+str(lport))}>",
           f"P-Asserted-Identity: <{frm_uri}>",
           "Content-Type: application/sdp",f"Content-Length: {len(sdp)}"]
        if auth: L.insert(9,f"Proxy-Authorization: {auth}")
        return ("\r\n".join(L)+"\r\n\r\n"+sdp).encode()
    s.sendto(inv(1),(ip,PORT)); codes=[]; final=None
    try:
        while True:
            d,_=s.recvfrom(65535); c=code(d); codes.append(c)
            if c==407 and codes.count(407)==1:
                a=pa(re.search(r"Proxy-Authenticate:\s*(.+)",d.decode('utf-8','ignore')).group(1))
                s.sendto(inv(2,dig("INVITE",uri,a)),(ip,PORT)); continue
            if c>=200: final=c; break
    except socket.timeout: pass
    s.sendto(("\r\n".join([f"CANCEL {uri} SIP/2.0",f"Via: SIP/2.0/UDP {lip}:{lport};branch={br};rport",
        "Max-Forwards: 70",f"From: <{frm_uri}>;tag={tag}",f"To: <{uri}>",f"Call-ID: {cid}",
        "CSeq: 1 CANCEL","Content-Length: 0"])+"\r\n\r\n").encode(),(ip,PORT))
    print(f"From {frm:14s} -> To {dest:14s} : codes {codes} final {final}")
    time.sleep(0.6)
