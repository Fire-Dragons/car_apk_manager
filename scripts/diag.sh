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
echo "===== 4. DNS 查询来源统计（关键：是否有车机网段） ====="
docker exec "$CONTAINER" sh -c 'grep "query\[" /var/log/dnsmasq.log 2>/dev/null \
    | awk "{print \$NF}" | sort | uniq -c | sort -rn | head -20' || true
echo "命中域名的 DNS 查询："
docker exec "$CONTAINER" sh -c 'grep -E "query\[.*\].*(gwm\.com\.cn|mgtv\.com|nunaios\.com)" \
    /var/log/dnsmasq.log 2>/dev/null | tail -10' || true

echo
echo "===== 5. Nginx 劫持日志 / API 命中 ====="
docker exec "$CONTAINER" sh -c 'tail -8 /var/log/car-web/hijack.log 2>/dev/null' || true
echo "-- hits.jsonl --"
docker exec "$CONTAINER" sh -c 'tail -8 /var/log/car-web/hits.jsonl 2>/dev/null' || true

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
