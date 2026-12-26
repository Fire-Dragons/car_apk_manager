"""Aggregate hijack evidence from DNS, Nginx and the update views.

Three independent layers answer "did the car head unit hit us?":
  1. dnsmasq log  -> DNS query for a hijacked domain (car got our DNS)
  2. nginx log    -> HTTP(S) request to a hijacked server block
  3. hits.jsonl   -> Django served an update response from the locked APK

All readers return newest-first lists and tolerate missing/partial log files.
"""
import json
import os
from datetime import datetime

HIT_LOG = os.environ.get("HIT_LOG", "/var/log/car-web/hits.jsonl")
DNS_LOG = os.environ.get("DNS_LOG", "/var/log/dnsmasq.log")
NGINX_HIJACK_LOG = os.environ.get("NGINX_HIJACK_LOG", "/var/log/car-web/hijack.log")

HIJACK_DOMAINS = (
    "dzsms.gwm.com.cn",
    "hzsms.gwm.com.cn",
    "ottupdate.api.mgtv.com",
    "mgtv.com",
    "nunaios.com",
)


def _tail_lines(path, max_lines=400):
    """Read last max_lines from a log file without loading the whole file."""
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            block = 8192
            chunks = []
            while size > 0 and sum(len(c) for c in chunks) < max_lines * 256:
                read_size = min(block, size)
                f.seek(size - read_size)
                chunks.append(f.read(read_size))
                size -= read_size
            data = b"".join(reversed(chunks))
        return data.decode("utf-8", "replace").splitlines()[-max_lines:]
    except OSError:
        return []


def _is_hijacked(host):
    host = (host or "").lower().strip().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in HIJACK_DOMAINS)


def record_hit(channel, path, remote_addr, apk=None, result="hit"):
    """Append one structured update-response event; never break the API on I/O errors."""
    entry = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "channel": channel,
        "path": path,
        "remote_addr": remote_addr or "",
        "apk": apk.name if apk else "",
        "md5": apk.file_md5 if apk else "",
        "result": result,
    }
    try:
        directory = os.path.dirname(HIT_LOG)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(HIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return entry


def read_api_hits(limit=50):
    """Return newest-first structured Django hit records."""
    hits = []
    for line in _tail_lines(HIT_LOG):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            hits.append(entry)
    return list(reversed(hits))[:limit]


def read_dns_hits(limit=50):
    """Return newest-first dnsmasq query lines for hijacked domains."""
    hits = []
    for line in _tail_lines(DNS_LOG):
        if "query[" not in line:
            continue
        parts = line.split()
        try:
            idx = parts.index("query[A]")
            domain = parts[idx + 1]
            src = parts[parts.index("from") + 1]
        except (ValueError, IndexError):
            continue
        if _is_hijacked(domain):
            hits.append({
                "time": " ".join(parts[:3]),
                "domain": domain,
                "remote_addr": src,
            })
    return list(reversed(hits))[:limit]


def read_nginx_hits(limit=50):
    """Return newest-first Nginx hijack log entries (time|ip|host|request|status|...)."""
    hits = []
    for line in _tail_lines(NGINX_HIJACK_LOG):
        parts = line.split("|")
        if len(parts) < 5:
            continue
        if not _is_hijacked(parts[2]):
            continue
        hits.append({
            "time": parts[0],
            "remote_addr": parts[1],
            "host": parts[2],
            "request": parts[3],
            "status": parts[4],
        })
    return list(reversed(hits))[:limit]


def collect_status(limit=20):
    """Build the combined status payload for the management page."""
    dns = read_dns_hits(limit)
    nginx = read_nginx_hits(limit)
    api = read_api_hits(limit)
    pushed = [h for h in api if h.get("result") == "hit"]
    if pushed:
        state = "pushed"
    elif nginx or api:
        state = "api_hit"
    elif dns:
        state = "dns_hit"
    else:
        state = "waiting"
    return {
        "code": 1000,
        "state": state,
        "counts": {
            "dns": len(read_dns_hits(500)),
            "nginx": len(read_nginx_hits(500)),
            "api": len(read_api_hits(500)),
            "pushed": len([h for h in read_api_hits(500) if h.get("result") == "hit"]),
        },
        "dns_hits": dns[:limit],
        "nginx_hits": nginx[:limit],
        "api_hits": api[:limit],
    }
