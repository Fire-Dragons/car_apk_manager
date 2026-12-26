# https://github.com/jpillora/docker-dnsmasq/tree/master
# git@github.com:jpillora/docker-dnsmasq.git

cache-size=10000
log-queries
log-facility=/var/log/dnsmasq.log
local-ttl=600
strict-order
no-resolv
server=114.114.114.114
address=/dzsms.gwm.com.cn/${ENTRY_IP}
address=/hzsms.gwm.com.cn/${ENTRY_IP}
address=/ottupdate.api.mgtv.com/${ENTRY_IP}
address=/mgtv.com/${ENTRY_IP}
address=/nunaios.com/${ENTRY_IP}

# 系统连通性探测：指向本机由 Nginx 返回 204。
# 否则车机探测公网失败会把热点标记为「无网络」，从而不使用该 Wi-Fi。
address=/connectivitycheck.gstatic.com/${ENTRY_IP}
address=/connectivitycheck.android.com/${ENTRY_IP}
address=/connectivitycheck.platform.hicloud.com/${ENTRY_IP}
address=/connect.rom.miui.com/${ENTRY_IP}
address=/captive.apple.com/${ENTRY_IP}
