# -*- coding: utf-8 -*-
"""
MangoTV car-head-unit update protocol.

Fields, paths and templates below are restored from the in-car "热投" (HotspotBridge /
TetherBridge 2.69) APK: libgojni.so + classes.dex.

Endpoints (case-insensitive, with or without the /mgtv prefix):
    /mgtv/appUpdate     -> full APK upgrade payload (errno / serverTime / seqid / data)
    /mgtv/pluginUpdate  -> plugin update payload (code / data)
    /mgtv/patchUpdate   -> empty patch payload (state=1), keeps the upgrade flow alive

Hosts hijacked by dnsmasq:
    ottupdate.api.mgtv.com, *.mgtv.com, *.nunaios.com
"""

import json
import os
import random
import re
import string
import time
from datetime import datetime, timezone

MANGO_APP_UPDATE_TEMPLATE = (
    '{"errno":"0","msg":"{{MSG}}","serverTime":{{NOW}},"seqid":"{{RAND}}",'
    '"data":{"state":"0","url":"{{URL}}","url_backup":"","type":"",'
    '"desc":"{{DESC}}","ver":"{{VER}}","operators":"","update_time":"{{TIME}}",'
    '"multicast_pid":"","multicast_url":"","upgrade_passage":"",'
    '"apkmd5":"{{MD5}}","up_silent":"","sizeKb":"{{SIZE_KB}}"}}'
)

MANGO_PLUGIN_UPDATE_TEMPLATE = (
    '{"code":0,"msg":"ok","data":{"state":"0","version":"9.9.9",'
    '"url":"{{URL}}","md5":"{{MD5}}","sizeKb":"{{SIZE_KB}}"}}'
)

MANGO_PATCH_UPDATE_TEMPLATE = (
    '{"errno":"0","msg":"成功","serverTime":{{NOW}},"seqid":"{{RAND}}",'
    '"data":{"patch":{},"state":"1"}}'
)

# 热投 APK 对芒果家族其余接口的兜底响应（libgojni.so 内嵌模板）
MANGO_EMPTY_TEMPLATE = (
    '{"errno":"0","msg":"成功","serverTime":{{NOW}},"seqid":"{{RAND}}",'
    '"data":{}}'
)
MANGO_PROGRAM_TEMPLATE = (
    '{"errno":"0","msg":"成功","serverTime":{{NOW}},"seqid":"{{RAND}}",'
    '"data":{"program":{},"plugins":[]}}'
)

DEFAULT_MANGO_MSG = "成功"
DEFAULT_MANGO_DESC = "升级内容描述:1、修复已知问题;2、优化播放体验"
DEFAULT_MANGO_VER = "7.4.903.582.3.CHANGCHENG_AUTO_APK.0.0_Release"

_SIZE_UNITS = {
    "B": 1.0 / 1024.0,
    "KB": 1.0,
    "MB": 1024.0,
    "GB": 1024.0 ** 2,
    "TB": 1024.0 ** 3,
}


def size_kb_from_human(value):
    """Convert a human size string such as '10.5MB' or '900.0KB' into integer KB."""
    if value is None:
        return 0
    text = str(value).strip().upper().replace(" ", "")
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(B|KB|MB|GB|TB)?", text)
    if not match:
        return 0
    number = float(match.group(1))
    unit = match.group(2) or "B"
    return int(round(number * _SIZE_UNITS[unit]))


def classify_mango_request(path):
    """Return app_update / plugin_update / patch_update or None for a request path."""
    cleaned = (path or "").split("?", 1)[0].strip().lower().rstrip("/")
    segment = cleaned.rsplit("/", 1)[-1]
    return {
        "appupdate": "app_update",
        "pluginupdate": "plugin_update",
        "patchupdate": "patch_update",
    }.get(segment)


def mango_desc(apk):
    override = os.environ.get("MANGO_DESC")
    if override:
        return override
    if apk is None:
        return DEFAULT_MANGO_DESC
    parts = [p.strip() for p in ((apk.describe or ""), (apk.comment or "")) if p and p.strip()]
    if not parts:
        return DEFAULT_MANGO_DESC
    return "升级内容描述:" + ";".join(parts)


def render_mango_template(template, apk=None, now_ms=None):
    """Render a MangoTV JSON template and parse it, escaping all injected strings."""
    timestamp = int(time.time() * 1000) if now_ms is None else int(now_ms)
    seqid = "".join(random.choices(string.ascii_lowercase + string.digits, k=16))
    update_time = datetime.fromtimestamp(timestamp / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    size_kb = size_kb_from_human(apk.file_size) if apk is not None else 0
    size_bytes = int(round(size_kb * 1024))
    replacements = {
        "{{MSG}}": os.environ.get("MANGO_MSG", DEFAULT_MANGO_MSG),
        "{{DESC}}": mango_desc(apk),
        "{{VER}}": os.environ.get("MANGO_VER", DEFAULT_MANGO_VER),
        "{{URL}}": (apk.file_url or "") if apk is not None else "",
        "{{MD5}}": (apk.file_md5 or "") if apk is not None else "",
        "{{SIZE_KB}}": str(size_kb),
        "{{SIZE}}": str(size_bytes),
        "{{SIZE_BYTES}}": str(size_bytes),
        "{{NOW}}": str(timestamp),
        "{{RAND}}": seqid,
        "{{TIME}}": update_time,
    }
    rendered = template
    for key, value in replacements.items():
        if key == "{{NOW}}":
            rendered = rendered.replace(key, value)
        else:
            escaped = json.dumps(str(value), ensure_ascii=False)[1:-1]
            rendered = rendered.replace(key, escaped)
    return json.loads(rendered)


def mango_response_body(kind, apk, now_ms=None):
    """Build the JSON body for a MangoTV request kind (None = hot-bridge fallback)."""
    if kind is None:
        return render_mango_template(MANGO_EMPTY_TEMPLATE, apk=None, now_ms=now_ms)
    if kind == "program":
        return render_mango_template(MANGO_PROGRAM_TEMPLATE, apk=None, now_ms=now_ms)
    if kind == "patch_update" or apk is None:
        return render_mango_template(MANGO_PATCH_UPDATE_TEMPLATE, apk=None, now_ms=now_ms)
    if kind == "plugin_update":
        return render_mango_template(MANGO_PLUGIN_UPDATE_TEMPLATE, apk=apk, now_ms=now_ms)
    return render_mango_template(MANGO_APP_UPDATE_TEMPLATE, apk=apk, now_ms=now_ms)
