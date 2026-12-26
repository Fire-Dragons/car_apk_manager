"""Aggregate hijack evidence from DNS, Nginx and the update views.

Three independent layers answer "did the car head unit hit us?":
  1. dnsmasq log  -> DNS query for a hijacked domain (car got our DNS)
  2. nginx log    -> HTTP(S) request to a hijacked server block
  3. hits.jsonl   -> Django served an update response from the locked APK

Timestamps from all three sources are normalized to local time
'YYYY-MM-DD HH:MM:SS' plus an epoch value for chronological ordering.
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

# Docker Desktop forwards published ports through a user-space proxy whose
# source address is the Linux VM gateway, hiding the real LAN client IP.
DOCKER_DESKTOP_GATEWAY = "192.168.65.1"
LOG_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def local_tzinfo():
    """Return the process's local fixed-offset timezone (respects container TZ)."""
    return datetime.now().astimezone().tzinfo


def parse_log_time(raw, now=None):
    """Normalize dnsmasq / nginx / hits.jsonl timestamps to (epoch, local string).

    Supported formats:
      * ISO 8601 with offset       2026-12-26T15:26:55+08:00  /  ...Z
      * Local timestamp           2026-12-26 15:27:10
      * dnsmasq syslog            Dec 26 15:26:55  (year inferred from `now`)
    """
    text = (raw or "").strip()
    tz = local_tzinfo()
    now = now or datetime.now()

    if "T" in text:
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=tz)
            local = dt.astimezone(tz)
            return local.timestamp(), local.strftime(LOG_TIME_FORMAT)
        except ValueError:
            pass

    for fmt in (LOG_TIME_FORMAT, "%b %d %H:%M:%S"):
        try:
            dt = datetime.strptime(text, fmt)
        except ValueError:
            continue
        if fmt == "%b %d %H:%M:%S":
            dt = dt.replace(year=now.year)
            # dnsmasq syslog omits the year; a timestamp >180 days ahead is last year
            if (dt - now.replace(tzinfo=None)).total_seconds() > 180 * 86400:
                dt = dt.replace(year=now.year - 1)
        local = dt.replace(tzinfo=tz)
        return local.timestamp(), local.strftime(LOG_TIME_FORMAT)

    return 0.0, text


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
        "time": datetime.now().strftime(LOG_TIME_FORMAT),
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
    """Return newest-first structured Django hit records with normalized time."""
    hits = []
    for line in _tail_lines(HIT_LOG):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            epoch, display = parse_log_time(entry.get("time"))
            entry["epoch"] = epoch
            entry["time"] = display
            hits.append(entry)
    return list(reversed(hits))[:limit]


def read_dns_hits(limit=50):
    """Return newest-first dnsmasq query lines for hijacked domains."""
    hits = []
    for line in _tail_lines(DNS_LOG):
        if "query[A]" not in line:
            continue
        parts = line.split()
        try:
            idx = parts.index("query[A]")
            domain = parts[idx + 1]
            src = parts[parts.index("from") + 1]
        except (ValueError, IndexError):
            continue
        if _is_hijacked(domain):
            epoch, display = parse_log_time(" ".join(parts[:3]))
            hits.append({
                "time": display,
                "epoch": epoch,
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
        epoch, display = parse_log_time(parts[0])
        hits.append({
            "time": display,
            "epoch": epoch,
            "remote_addr": parts[1],
            "host": parts[2],
            "request": parts[3],
            "status": parts[4],
        })
    return list(reversed(hits))[:limit]


def build_timeline(dns, nginx, api, limit=20):
    """Merge three layers into one chronological (oldest -> newest) event list."""
    events = []
    for h in dns:
        events.append({
            "time": h["time"],
            "epoch": h["epoch"],
            "layer": "DNS",
            "remote_addr": h["remote_addr"],
            "target": h["domain"],
            "detail": "解析到本机",
        })
    for h in nginx:
        events.append({
            "time": h["time"],
            "epoch": h["epoch"],
            "layer": "Nginx",
            "remote_addr": h["remote_addr"],
            "target": h["host"] + " " + h["request"],
            "detail": "HTTP " + h["status"],
        })
    for h in api:
        events.append({
            "time": h["time"],
            "epoch": h["epoch"],
            "layer": "APK",
            "remote_addr": h["remote_addr"],
            "target": h["channel"] + " " + h["path"],
            "detail": "下发 " + (h["apk"] or "") if h["result"] == "hit" else "未锁定 APK",
        })
    events.sort(key=lambda e: e["epoch"])
    return events[-limit:]


def collect_status(limit=20):
    """Build the combined status payload for the management page."""
    read_limit = max(limit * 5, 100)
    dns_all = read_dns_hits(read_limit)
    nginx_all = read_nginx_hits(read_limit)
    api_all = read_api_hits(read_limit)
    dns = dns_all[:limit]
    nginx = nginx_all[:limit]
    api = api_all[:limit]
    pushed = [h for h in api_all if h.get("result") == "hit"]
    if pushed:
        state = "pushed"
    elif nginx_all or api_all:
        state = "api_hit"
    elif dns_all:
        state = "dns_hit"
    else:
        state = "waiting"
    return {
        "code": 1000,
        "state": state,
        "counts": {
            "dns": len(dns_all),
            "nginx": len(nginx_all),
            "api": len(api_all),
            "pushed": len(pushed),
        },
        "timeline": build_timeline(dns_all, nginx_all, api_all, limit),
        "dns_hits": dns,
        "nginx_hits": nginx,
        "api_hits": api,
    }
