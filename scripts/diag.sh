#!/usr/bin/env bash
# 热点 / DNS / Nginx / API 四层劫持诊断
# 用法：./scripts/diag.sh [容器名]
set -u

CONTAINER="${1:-${CONTAINER:-car_apk_manager}}"
ENTRY_IP="$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$CONTAINER" 2>/dev/null \
    | sed -n 's/^ENTRY_IP=//p' | head -1)"
ENTRY_IP="${ENTRY_IP:-192.168.2.1}"

echo "===== 1. 容器 ====="
docker ps --filter "name=^/${CONTAINER}$" --format '{{.Names}} {{.Status}} {{.Ports}}' || true
echo "ENTRY_IP=${ENTRY_IP}"

echo
echo "===== 2. 热点下发的 DNS ====="
if [ -f /etc/bootpd.plist ]; then
    # macOS Internet Sharing
    awk '/dhcp_domain_name_server/{flag=1;next}/<\/array>/{flag=0}flag' /etc/bootpd.plist \
        | grep '<string>' || true
    echo "当前热点在线设备（ARP）："
    arp -an 2>/dev/null | grep '192.168.2\.' || true
elif command -v nmcli >/dev/null 2>&1; then
    nmcli dev show | grep -i 'IP4.DNS' || true
else
    echo "未识别系统，请手动确认热点 DHCP 的 DNS 是否为 ${ENTRY_IP}"
fi

echo
echo "===== 3. 53 / 80 / 443 监听 ====="
if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iUDP:53 2>/dev/null | grep -E '\*:53|127\.0\.0\.1:53' || true
    lsof -nP -iTCP:80 -iTCP:443 2>/dev/null | grep LISTEN || true
elif command -v ss >/dev/null 2>&1; then
    ss -lunp '( sport = :53 )' ; ss -ltnp '( sport = :80 or sport = :443 )'
fi

echo
echo "===== 4. 全部 DNS 查询来源统计（判断车机是否使用热点 DNS） ====="
docker exec "$CONTAINER" sh -c 'grep "query\[" /var/log/dnsmasq.log 2>/dev/null \
    | awk "{print \$NF}" | sort | uniq -c | sort -rn | head -10' || true
echo "若仅见 192.168.65.1 / 192.168.65.x 而无热点网段设备，说明车机未把 DNS 发到热点网关。"
echo "命中域名的 DNS 查询（最新 10 条）："
echo "提示：Docker Desktop 端口转发会隐藏真实来源 IP，日志中显示 192.168.65.1 属正常现象。"
docker exec "$CONTAINER" sh -c 'grep -E "query\[.*\].*(gwm\.com\.cn|mgtv\.com|nunaios\.com)" \
    /var/log/dnsmasq.log 2>/dev/null | tail -10' || true
echo "如需查看车机真实 IP，在宿主机抓热点网卡：sudo tcpdump -i bridge100 -nn -c 20 'port 53 or port 80 or port 443'"
echo "交叉验证热点入站：同热点另一设备浏览器打开 http://ottupdate.api.mgtv.com/mgtv/appUpdate，再重跑本脚本看三层是否新增"

echo
echo "===== 5. Nginx 劫持日志 / API 命中 ====="
docker exec "$CONTAINER" sh -c 'tail -8 /var/log/car-web/hijack.log 2>/dev/null' || true
echo "-- hits.jsonl --"
docker exec "$CONTAINER" sh -c 'tail -8 /var/log/car-web/hits.jsonl 2>/dev/null' || true
echo "-- 合并时间线（早 → 晚） --"
if command -v python3 >/dev/null 2>&1; then
    curl -s --noproxy '*' --max-time 5 "http://127.0.0.1/gwm/h6/hits" \
        | python3 -c 'import json,sys
d=json.load(sys.stdin)
for e in d.get("timeline", []):
    print(e["time"], e["layer"], e["remote_addr"], e["target"], e["detail"])' 2>/dev/null || true
fi

echo
echo "===== 6. 服务端自测 ====="
if command -v dig >/dev/null 2>&1; then
    echo -n "dig ottupdate.api.mgtv.com @${ENTRY_IP} -> "
    dig "@${ENTRY_IP}" ottupdate.api.mgtv.com +short +time=2 +tries=1 | head -2
fi
echo -n "POST /mgtv/appUpdate -> "
curl -k -s --noproxy '*' --max-time 8 \
    --resolve "ottupdate.api.mgtv.com:443:${ENTRY_IP}" \
    -H 'Content-Type: application/json' -d '{}' \
    "https://ottupdate.api.mgtv.com/mgtv/appUpdate" | head -c 300
echo
echo -n "连通性探测 generate_204 -> "
curl -s -o /dev/null --noproxy '*' --max-time 5 \
    --resolve "connectivitycheck.platform.hicloud.com:80:${ENTRY_IP}" \
    -w '%{http_code}\n' \
    "http://connectivitycheck.platform.hicloud.com/generate_204"
