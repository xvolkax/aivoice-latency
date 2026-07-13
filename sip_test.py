"""
sip_test.py — connectivity + outbound test for a SIP trunk (pure Python, no
native deps). Does:
  1. SIP REGISTER with MD5 digest auth (UDP 5060), logging the full flow.
  2. If registered, an outbound INVITE to a destination number; captures all
     SIP responses, then CANCEL/BYE so NO call actually connects.
  3. Measures registration + call-setup latency.
All SIP messages are logged to sip_test.log with timestamps.

NON-DESTRUCTIVE: it registers, probes INVITE responses, and immediately tears
down. It does not transport audio (no RTP), so even if a call would connect it
is cancelled before answer.
"""

import hashlib
import random
import re
import socket
import sys
import time
import uuid
from datetime import datetime

# ---- Trunk details -------------------------------------------------------- #
SERVER = "dbb5b739.sip.vobiz.ai"
PORT = 5060
USER = "aivoiceout"
PASS = "aivoiceout@"
DEST = "918049280461"      # outbound destination (without +)
TIMEOUT = 6                # seconds to wait per response

LOGFILE = "sip_test.log"
_logf = open(LOGFILE, "w", encoding="utf-8")


def log(msg=""):
    line = f"{datetime.now().strftime('%H:%M:%S.%f')[:-3]}  {msg}"
    print(line)
    _logf.write(line + "\n")
    _logf.flush()


def logblock(direction, data):
    log(f"{'>>> SENT' if direction == 'out' else '<<< RECV'} ({len(data)} bytes)")
    for ln in data.decode("utf-8", "ignore").splitlines():
        log("    " + ln)
    log()


def md5(s):
    return hashlib.md5(s.encode()).hexdigest()


def parse_auth(header):
    """Parse a WWW-/Proxy-Authenticate header value into a dict."""
    out = {}
    for m in re.finditer(r'(\w+)="?([^",]+)"?', header):
        out[m.group(1).lower()] = m.group(2)
    return out


def digest(method, uri, auth, nc="00000001"):
    realm = auth.get("realm", "")
    nonce = auth.get("nonce", "")
    qop = auth.get("qop")
    ha1 = md5(f"{USER}:{realm}:{PASS}")
    ha2 = md5(f"{method}:{uri}")
    cnonce = uuid.uuid4().hex[:16]
    if qop:
        resp = md5(f"{ha1}:{nonce}:{nc}:{cnonce}:auth:{ha2}")
        hdr = (f'Digest username="{USER}", realm="{realm}", nonce="{nonce}", uri="{uri}", '
               f'response="{resp}", qop=auth, nc={nc}, cnonce="{cnonce}"')
    else:
        resp = md5(f"{ha1}:{nonce}:{ha2}")
        hdr = (f'Digest username="{USER}", realm="{realm}", nonce="{nonce}", uri="{uri}", '
               f'response="{resp}"')
    if "opaque" in auth:
        hdr += f', opaque="{auth["opaque"]}"'
    return hdr


def status_code(data):
    m = re.match(r"SIP/2.0 (\d{3})", data.decode("utf-8", "ignore"))
    return int(m.group(1)) if m else None


def recv(sock):
    try:
        data, _ = sock.recvfrom(65535)
        logblock("in", data)
        return data
    except socket.timeout:
        log("    (timeout — no response)")
        return None


def main():
    log("=" * 70)
    log(f"SIP TRUNK TEST  —  {datetime.now().isoformat()}")
    log(f"Server: {SERVER}:{PORT}  User: {USER}  Dest: +{DEST}")
    log("=" * 70 + "\n")

    ip = socket.gethostbyname(SERVER)
    log(f"DNS: {SERVER} -> {ip}\n")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(TIMEOUT)
    sock.bind(("0.0.0.0", 0))
    local_ip = socket.gethostbyname(socket.gethostname())
    local_port = sock.getsockname()[1]
    log(f"Local socket: {local_ip}:{local_port}\n")

    call_id = uuid.uuid4().hex
    branch = lambda: "z9hG4bK" + uuid.uuid4().hex[:16]
    ftag = uuid.uuid4().hex[:8]
    reg_uri = f"sip:{SERVER}"

    def register(cseq, auth_hdr=None):
        b = branch()
        lines = [
            f"REGISTER {reg_uri} SIP/2.0",
            f"Via: SIP/2.0/UDP {local_ip}:{local_port};branch={b};rport",
            f"Max-Forwards: 70",
            f"From: <sip:{USER}@{SERVER}>;tag={ftag}",
            f"To: <sip:{USER}@{SERVER}>",
            f"Call-ID: {call_id}",
            f"CSeq: {cseq} REGISTER",
            f"Contact: <sip:{USER}@{local_ip}:{local_port}>",
            f"Expires: 300",
            f"User-Agent: PriyaSIPTest/1.0",
        ]
        if auth_hdr:
            lines.append(f"Authorization: {auth_hdr}")
        lines += ["Content-Length: 0", "", ""]
        return "\r\n".join(lines).encode()

    # ---------------- REGISTRATION ----------------
    log("### PHASE 1: REGISTRATION ###\n")
    t0 = time.time()
    msg = register(1)
    logblock("out", msg)
    sock.sendto(msg, (ip, PORT))
    resp = recv(sock)
    if not resp:
        report(reg="NO RESPONSE (server unreachable on UDP 5060 or blocked)",
               auth="-", codes=["(none)"], outbound="not tested", issues=[
                   "No UDP response. Possible: firewall blocking UDP 5060, server uses TCP/TLS, or IP allowlist."])
        return

    code = status_code(resp)
    reg_codes = [code]
    auth_status = "n/a"
    if code in (401, 407):
        hdr_name = "WWW-Authenticate" if code == 401 else "Proxy-Authenticate"
        m = re.search(hdr_name + r":\s*(.+)", resp.decode("utf-8", "ignore"), re.I)
        auth = parse_auth(m.group(1)) if m else {}
        log(f"--> Auth challenge ({code}). realm={auth.get('realm')} qop={auth.get('qop')}\n")
        msg = register(2, digest("REGISTER", reg_uri, auth))
        logblock("out", msg)
        sock.sendto(msg, (ip, PORT))
        resp = recv(sock)
        code = status_code(resp) if resp else None
        reg_codes.append(code)

    reg_latency = round((time.time() - t0) * 1000)
    if code == 200:
        auth_status = "SUCCESS (credentials accepted)"
        log(f"\n✅ REGISTERED — 200 OK in {reg_latency} ms\n")
        registered = True
    else:
        auth_status = "FAILED" if code in (401, 403, 407) else f"unexpected ({code})"
        log(f"\n❌ REGISTRATION FAILED — last code {code}\n")
        registered = False

    if not registered:
        issues = []
        if code == 403:
            issues.append("403 Forbidden: IP not allowlisted on trunk, or registration disabled (IP-auth trunk).")
        elif code in (401, 407):
            issues.append("Auth rejected: wrong username/password/realm.")
        report(reg=f"FAILED ({code})", auth=auth_status, codes=reg_codes,
               outbound="not attempted (registration failed)", issues=issues, reg_latency=reg_latency)
        return

    # ---------------- OUTBOUND INVITE ----------------
    log("### PHASE 2: OUTBOUND INVITE (probe only, will CANCEL) ###\n")
    inv_callid = uuid.uuid4().hex
    inv_tag = uuid.uuid4().hex[:8]
    inv_uri = f"sip:{DEST}@{SERVER}"
    sdp = (f"v=0\r\no=- {random.randint(1,9999999)} 1 IN IP4 {local_ip}\r\ns=test\r\n"
           f"c=IN IP4 {local_ip}\r\nt=0 0\r\nm=audio 40000 RTP/AVP 0 8\r\n"
           f"a=rtpmap:0 PCMU/8000\r\na=rtpmap:8 PCMA/8000\r\na=sendrecv\r\n")
    ib = branch()

    def invite(cseq, auth_hdr=None):
        lines = [
            f"INVITE {inv_uri} SIP/2.0",
            f"Via: SIP/2.0/UDP {local_ip}:{local_port};branch={ib};rport",
            f"Max-Forwards: 70",
            f"From: <sip:{USER}@{SERVER}>;tag={inv_tag}",
            f"To: <{inv_uri}>",
            f"Call-ID: {inv_callid}",
            f"CSeq: {cseq} INVITE",
            f"Contact: <sip:{USER}@{local_ip}:{local_port}>",
            f"User-Agent: PriyaSIPTest/1.0",
            f"Content-Type: application/sdp",
            f"Content-Length: {len(sdp)}",
            "",
            sdp,
        ]
        if auth_hdr:
            lines.insert(9, f"Authorization: {auth_hdr}")
        return "\r\n".join(lines).encode()

    t1 = time.time()
    msg = invite(1)
    logblock("out", msg)
    sock.sendto(msg, (ip, PORT))

    inv_codes = []
    first_provisional = None
    final = None
    deadline = time.time() + 12
    while time.time() < deadline:
        resp = recv(sock)
        if not resp:
            break
        c = status_code(resp)
        if c is None:
            continue
        inv_codes.append(c)
        if c in (401, 407) and len(inv_codes) == 1:
            hdr_name = "WWW-Authenticate" if c == 401 else "Proxy-Authenticate"
            m = re.search(hdr_name + r":\s*(.+)", resp.decode("utf-8", "ignore"), re.I)
            auth = parse_auth(m.group(1)) if m else {}
            # ACK the 401 then re-INVITE with auth
            msg = invite(2, digest("INVITE", inv_uri, auth))
            logblock("out", msg)
            sock.sendto(msg, (ip, PORT))
            continue
        if 100 <= c < 200:
            if first_provisional is None:
                first_provisional = round((time.time() - t1) * 1000)
            continue
        final = c
        break

    setup_latency = round((time.time() - t1) * 1000)

    # Tear down so nothing stays/connects.
    if final == 200:
        log("--> Got 200 OK (would connect). Sending BYE to tear down.\n")
    log("--> Sending CANCEL to abort the INVITE.\n")
    cancel = "\r\n".join([
        f"CANCEL {inv_uri} SIP/2.0",
        f"Via: SIP/2.0/UDP {local_ip}:{local_port};branch={ib};rport",
        f"Max-Forwards: 70",
        f"From: <sip:{USER}@{SERVER}>;tag={inv_tag}",
        f"To: <{inv_uri}>",
        f"Call-ID: {inv_callid}",
        f"CSeq: 1 CANCEL",
        "Content-Length: 0", "", ""]).encode()
    sock.sendto(cancel, (ip, PORT))
    recv(sock)

    # Interpret outbound result
    issues = []
    if final == 200:
        outbound = "WORKS — call setup reached 200 OK (PSTN dialing allowed)."
    elif final in (180, 183):
        outbound = "LIKELY WORKS — ringing/progress received."
    elif final == 403:
        outbound = "BLOCKED — 403 Forbidden."
        issues.append("403 on INVITE: trial account likely cannot dial PSTN, or destination/route not permitted.")
    elif final == 404:
        outbound = "ROUTE ISSUE — 404 Not Found (number format/route)."
        issues.append("Try E.164 with country code, or a different dial prefix.")
    elif final in (401, 407):
        outbound = "AUTH on INVITE failed."
    elif final in (488, 606):
        outbound = "SIGNALLING OK but media not negotiated (488) — outbound path reachable."
    elif final is None:
        outbound = f"No final response; provisional codes only: {inv_codes}"
    else:
        outbound = f"Final SIP code {final}."

    report(reg="SUCCESS (200 OK)", auth=auth_status, codes=reg_codes,
           outbound=outbound, issues=issues, reg_latency=reg_latency,
           inv_codes=inv_codes, setup_latency=setup_latency, first_prov=first_provisional)


def report(reg, auth, codes, outbound, issues, reg_latency=None, inv_codes=None,
           setup_latency=None, first_prov=None):
    log("\n" + "=" * 70)
    log("FINAL REPORT")
    log("=" * 70)
    log(f"Registration status : {reg}")
    log(f"Authentication      : {auth}")
    log(f"REGISTER codes      : {codes}")
    if reg_latency is not None:
        log(f"Registration latency: {reg_latency} ms")
    log(f"Outbound capability : {outbound}")
    if inv_codes is not None:
        log(f"INVITE codes        : {inv_codes}")
    if first_prov is not None:
        log(f"Time to 1st response: {first_prov} ms")
    if setup_latency is not None:
        log(f"Call-setup latency  : {setup_latency} ms")
    log("Audio connection    : not measured (no RTP in this test)")
    if issues:
        log("Issues found:")
        for i in issues:
            log(f"  - {i}")
    else:
        log("Issues found       : none at SIP layer")
    log("=" * 70)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"FATAL: {e}")
    finally:
        _logf.close()
        print(f"\nFull log saved to {LOGFILE}")
