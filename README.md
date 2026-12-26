# Open Car Apk Manager

这是一个集成Local DNS和web下载服务的工具集，提供给车友爱好者自行升级车机app的私有平台。

This is a toolkit that integrates Local DNS and web download services, providing a private platform for car enthusiasts to upgrade car machine apps on their own.

![Short](./screenshot.png)

## Support car models

* GWM
  * Haval H6
  * Haval Dargo Gen1 ?
  * Tank 300 ?

## Attention

注意：任何第三方apk安装办法均存在风险，该项目仅用于技术交流，请勿用于盈利。同时务必注意：当前所有升级地图的方法均存在各种BUG，社区并没有完美地图方案。

## How to Use

> 使用此方案可能有一定的技术要求：1). 会使用[docker](https://www.runoob.com/docker/docker-tutorial.html)。2). 有一台可以安装docker容器的闲置笔记本或者临时购买一台云主机(操作系统最好是Linux)

### Step1：本地构建镜像并部署服务端

> 本目录已内置芒果 TV 通道（DNS 劫持、接口响应与证书 SAN），必须先用当前源码本地构建镜像再运行；直接拉取 `carfactory/car_apk_manager` 原始镜像不含这些改动，芒果 TV 升级不会生效。

```sh
# 在本项目根目录执行，构建带芒果 TV 通道的本地镜像
$ docker build --no-cache -t car_apk_manager:local --build-arg DJANGO_ENV=product .
```

> 使用前说明：
> 1. `ENTRY_IP` 填车机实际能访问到的主机 IP（云服务器填公网 IP，本地部署填电脑局域网 IP，不要填 `127.0.0.1`），且必须是主机网卡上真实存在的地址。
> 2. `-v` 仅在 APK 使用本地存储时需要；点击 "Find Local APP" 按钮可一键导入挂载目录内的 APK。
> 3. 服务端需开放 `tcp/80,443` 与 `udp/53`。

按运行平台选择启动方式：

**Linux 主机（云服务器或 Linux 笔记本）**：容器直接共享宿主机网络栈，无需任何 Docker Desktop 开关。

```sh
$ export ENTRY_IP="10.10.100.100"
$ docker run -d -it --name car_apk_manager \
    --log-opt "max-size=100m" \
    --network host \
    -e ENTRY_IP=$ENTRY_IP \
    -e DJANGO_ENV=product \
    -v /etc/localtime:/etc/localtime:ro \
    -v /path/to/apk:/opt/apk \
    --restart always \
    car_apk_manager:local
```

也可不用 host 网络，改用 `-p 80:80 -p 443:443 -p 53:53/udp`；Linux 上默认绑定 `0.0.0.0`，对车机同样可达。

**macOS / Windows（Docker Desktop）**：容器运行在 Linux 虚拟机内，`-p` 默认只暴露给 `localhost`，必须按 `$ENTRY_IP` 绑定到具体网卡 IP：

- **macOS**：Docker Desktop 4.97 及以上默认只允许特权端口（1–1024）通过回环地址访问；需先在 **Settings → Advanced** 勾选 **Allow privileged port forwarding to external machines**（仅限 Mac，无需密码），否则 `80/443/53` 绑定到非 loopback 地址会报 `Cannot bind privileged port`。4.88 及更早版本对应安装时的 privileged port mapping 选项。
- **Windows**：无此限制，`-p` 默认监听所有网卡；只需在 Windows 防火墙放行 `com.docker.backend.exe` 的入站 `tcp/80,443` 与 `udp/53`。

```sh
$ export ENTRY_IP="192.168.1.100"   # 本机局域网 IP，车机需能访问
$ docker run -d -it --name car_apk_manager \
    --log-opt "max-size=100m" \
    -p $ENTRY_IP:80:80 -p $ENTRY_IP:443:443 -p $ENTRY_IP:53:53/udp \
    -e ENTRY_IP=$ENTRY_IP \
    -e DJANGO_ENV=product \
    -e TZ=Asia/Shanghai \
    -v /path/to/apk:/opt/apk \
    --restart always \
    car_apk_manager:local
```

> 时区：镜像内置 `tzdata`，默认 `Asia/Shanghai`（`-e TZ` 可改为宿主机所在时区）；Linux / macOS 也可把 `-e TZ=...` 换成 `-v /etc/localtime:/etc/localtime:ro` 直接跟随宿主机时区。三处日志（dnsmasq / Nginx / Django）与监控面板均统一为本地时间 `YYYY-MM-DD HH:MM:SS`。

> 仅在本机调试时，Docker Desktop 可用 `-p 80:80 -p 443:443 -p 53:53/udp`，此时只有 `127.0.0.1` 可达，车机无法连接。

```sh
# 命令行创建后台管理员
$ docker exec -it car_apk_manager \
    sh -c ". /opt/car_apk_manager/.py3/bin/activate;python manage.py createsuperuser"
```

### Step1.1：验证服务端环境配置是否正确

  > 验证前确保服务器防火墙已开放`tcp/80,443`，`udp/53`端口。

  1. 验证DNS解析是否生效。

  ```sh
  # 验证通过再进行下一步
  $ dig dzsms.gwm.com.cn @$ENTRY_IP +short

  输出ENTRY_IP值
  ```

  2. 验证API接口是否可访问。浏览器或者`curl`命令行访问车机的API版本更新接口是否能正常获取数据，出现以下类似请求结果说明设置正确：

  ```sh
  # 若本机设置了 HTTP(S)_PROXY，需加 --noproxy '*'，否则 --resolve 会被代理绕过
  $ curl -k --noproxy '*' --resolve dzsms.gwm.com.cn:443:$ENTRY_IP \
      https://dzsms.gwm.com.cn/apiv2/car_apk_update

  {
    "code": 200,
    "message": "Query OK. APK download url unconfigured or unlocked.",
    "data": ""
  }
  ```

### Step2：访问web服务(http://<ENTRY_IP>:80)，上传Apk文件

  1. 使用本地存储作为apk存储媒介：
     1. 执行如上docker run命令时，通过`-v`参数将本地的apk存放目录挂载到docker容器；
     2. 点击"Find Local APP"按钮，可以一键导入本地所有app信息。

  2. 使用云端对象存储作为apk存储媒介：
     1. 首先将apk文件上传到云端存储服务
     2. 点击"Add New APP"按钮，将app信息录入系统中。

  首次上传完apk文件后，需要管理员登陆后台手动锁定一个车机系统更新的app，才可接下来的车机联网配置。因为车机接口限制问题，每次更新同时只允许一个app包升级/安装。

### Step3：配置车机联网相关的操作步骤(待完善)

  1. 安装`工程模式.apk`前需要确认主机厂商：华阳、安波福；
  2. 手机启用热点并将DNS设置为`$ENTRY_IP`（车机无法修改 WiFi DNS 时改用 Step5 的电脑热点模式）；笔记本无线建议关闭ipv6服务；
  3. 车机暂时关闭移动数据流量，连接手机热点，然后点击中控屏桌面的"智慧手册App"，此时会有弹窗提醒，核实确认是自己需要安装的APP，点击"升级"即可安装；
  4. 安装完成，手关闭热点，笔记本电脑DNS、ipv6改回原有设置；

### Step4：芒果 TV 模式

在原有「智能手册」通道基础上，已内置芒果 TV 车机版（`com.mgtv.auto`）的更新响应，协议字段与模板还原自「热投 / TetherBridge 2.69」APK。两条通道使用不同域名与路径，互不冲突、无需切换模式，共用同一把 `locked` APK 锁：锁定一个 APK 后，车机打开「智能手册」或「芒果 TV」均可触发升级弹窗；部署命令与 Step1 完全一致，无需额外环境变量。

可选的内容覆盖变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `MANGO_DESC` |  APK 的 describe + comment | 覆盖 `data.desc` 升级内容描述 |
| `MANGO_VER` | `7.4.903.582.3.CHANGCHENG_AUTO_APK.0.0_Release` | 覆盖 `data.ver` |
| `MANGO_MSG` | `成功` | 覆盖 `msg` |

验证 DNS 与三个芒果接口（路径大小写不敏感，可带或不带 `/mgtv` 前缀）：

```sh
$ dig ottupdate.api.mgtv.com @$ENTRY_IP +short
  输出ENTRY_IP值

$ curl -k --resolve ottupdate.api.mgtv.com:443:$ENTRY_IP \
    https://ottupdate.api.mgtv.com/mgtv/appUpdate
$ curl -k --resolve ottupdate.api.mgtv.com:443:$ENTRY_IP \
    https://ottupdate.api.mgtv.com/mgtv/pluginUpdate
$ curl -k --resolve ottupdate.api.mgtv.com:443:$ENTRY_IP \
    https://ottupdate.api.mgtv.com/mgtv/patchUpdate
```

- `/mgtv/appUpdate`：返回 `errno`、`msg`、`serverTime`、`seqid` 及 `data{state,url,url_backup,type,desc,ver,operators,update_time,multicast_pid,multicast_url,upgrade_passage,apkmd5,up_silent,sizeKb}`，其中 `{{URL}}`、`{{MD5}}`、`{{SIZE_KB}}`、`{{NOW}}`、`{{RAND}}`、`{{TIME}}` 按锁定 APK 自动填充。
- `/mgtv/pluginUpdate`：返回 `code:0` 与 `data{state,version,url,md5,sizeKb}`。
- `/mgtv/patchUpdate`：返回 `data{patch:{},state:"1"}` 空补丁，避免芒果升级流程中断；无锁定 APK 时所有升级接口均返回该空响应。

车机侧：锁定芒果 TV 车机版官方 APK 后，关闭车机移动数据、连接指向本服务的热点，打开车机「芒果 TV」触发升级弹窗即可。DNS 常驻劫持 `ottupdate.api.mgtv.com`、`*.mgtv.com`、`*.nunaios.com`，仅上述三个升级接口由本机应答；其余芒果请求（如 `inott*.api.mgtv.com/v1/inott/start/getConfig`、`crash.data.v2.mgtv.com/dispatcher.do`）按热投行为透传至真实上游，上游不可达时返回热投同款空成功响应 `{"errno":"0","msg":"成功","serverTime":0,"seqid":"0","data":{}}`，避免芒果 TV 启动报「未知异常」。这类业务透传不写入 `hijack.log`，命中监控只展示真正的升级命中。装完 APK 后关闭热点或改回 DNS 即恢复正常访问。

### Step5：无局域网 / 车机不能改 WiFi DNS：电脑开热点模式

**可以劫持，且不需要在车机上改任何 WiFi 设置。** macOS「互联网共享」开启时，内建 DHCP 服务（`bootpd`）会把 `dhcp_domain_name_server` 与 `dhcp_router` 都下发为热点网关 `192.168.2.1`，车机连上热点后 DNS 查询自动发往该地址。只要电脑在该地址应答劫持域名，并在同一地址提供更新接口即可。

**可以只靠一个 Docker 容器完成，不需要宿主机 Nginx，也不需要 `pf`。** 关键在启动顺序：先让容器占住宿主机的 `80/443/53`，再打开 macOS「互联网共享」。

实测依据：Docker Desktop 的转发进程 `com.docke` 在 `-p 80:80 -p 443:443 -p 53:53/udp` 下监听的是 `*:80`、`*:443`、`*:53`（所有接口通配，不限于 `127.0.0.1`），且该端口映射不需要开启 Docker Desktop 的「Allow privileged port forwarding to external machines」。先占住 `udp/53` 后，再开启互联网共享时 `mDNSResponder` 无法绑定 `*:53` 而退让，下游 DNS 转交容器内的 dnsmasq；而 Mac 自身 DNS 解析走上游网卡（如 `192.168.31.1`），不依赖 `*:53` 监听，不受影响。若反过来先开共享再启容器，则 `mDNSResponder` 先占 `*:53`，容器 `-p 53:53/udp` 会报端口被占用。

操作步骤（macOS，全程不需要 `sudo` 或 `pfctl`）：

1. 先用热点网关 `192.168.2.1` 作为 `ENTRY_IP` 启动容器，映射 `80/443/53` 到宿主机通配地址（此时热点尚未开启，`192.168.2.1` 尚不存在也不影响启动）：

```sh
$ export ENTRY_IP="192.168.2.1"
$ docker rm -f car_apk_manager
$ docker run -d -it --name car_apk_manager \
    --log-opt "max-size=100m" \
    -p 80:80 -p 443:443 -p 53:53/udp \
    -e ENTRY_IP=$ENTRY_IP \
    -e DJANGO_ENV=product \
    -v /etc/localtime:/etc/localtime:ro \
    -v /path/to/apk:/opt/apk \
    --restart always \
    car_apk_manager:local
```

2. **之后**再打开「系统设置 → 通用 → 共享 → 互联网共享」，「共享以下来源的连接」选电脑实际的上网接口（有线网口或 USB 蜂窝），「用以下端口共享给电脑」选 Wi-Fi，设置热点名称后开启。确认网关为 `192.168.2.1`：

```sh
$ ifconfig bridge100 | grep 'inet '
    inet 192.168.2.1 netmask 0xffffff00 broadcast 192.168.2.255
```

3. 验证监听范围、DNS 解析与接口，然后让车机关闭移动数据、连上该热点，打开「智能手册」或「芒果 TV」：

```sh
$ lsof -nP -iUDP:53 | grep com.docke          # 应显示 UDP *:53
$ dig dzsms.gwm.com.cn @192.168.2.1 +short   # 应返回 192.168.2.1
$ curl -k --noproxy '*' --resolve dzsms.gwm.com.cn:443:192.168.2.1 \
    https://dzsms.gwm.com.cn/apiv2/car_apk_update
```

**备选（若开启共享后 `mDNSResponder` 仍抢占 `53`，或共享开关误先于容器执行）**：只把容器 DNS 映射到回环高端口 `15353`（**不要填 `5353`**，该端口为 mDNS 组播端口，常被占用），并追加一条 `pf` 规则；`80/443` 仍用通配映射，不需要 `pf`：

```sh
$ docker rm -f car_apk_manager
$ docker run -d -it --name car_apk_manager \
    --log-opt "max-size=100m" \
    -p 80:80 -p 443:443 -p 127.0.0.1:15353:53/udp \
    -e ENTRY_IP="192.168.2.1" -e DJANGO_ENV=product \
    -v /etc/localtime:/etc/localtime:ro \
    -v /path/to/apk:/opt/apk \
    --restart always \
    car_apk_manager:local

$ sudo cp /etc/pf.conf /etc/pf.conf.bak
$ sudo tee -a /etc/pf.conf <<'EOF'
rdr pass on bridge100 inet proto udp from 192.168.2.0/24 to any port 53 -> 127.0.0.1 port 15353
EOF
$ sudo pfctl -ef /etc/pf.conf
```

要点：

- `-p 80:80 -p 443:443 -p 53:53/udp` 不带 IP 前缀时，Docker Desktop 转发进程绑定 `*:80/443/53`，因此车机访问热点网关 `192.168.2.1` 的这三个端口均可直达容器；而 `-p 192.168.2.1:80:80` 这种写法在热点网关尚未创建时会直接失败，必须先开共享再启容器，反而会撞上 `53` 冲突。
- 上述 `*:80/443/53` 通配监听、容器内外 DNS 与接口可达、宿主机自身 DNS 不受影响均已实测；「先占 `53` 再开互联网共享」这一步涉及 macOS 系统服务的启动顺序，需在实机按顺序执行确认，若所用 macOS 版本仍让 `mDNSResponder` 抢占 `53`，直接采用备选方案即可。
- `172.20.10.4/28` 是 iPhone USB 给 Mac 分配的地址，与 macOS Wi-Fi 共享热点的 `192.168.2.1` 是两个不同网段；车机连的是共享热点时必须填 `192.168.2.1`，且电脑的热点上要关掉 IPv6。
- 若电脑本身没有第二块上网网卡（既无有线也无 USB 蜂窝），macOS 同一块 Wi-Fi 网卡不能同时连外网和开热点，需先解决电脑的上游联网。
- Windows 的「移动热点」与 Linux 的 `hostapd` 模式原理相同（DHCP 下发 DNS 指向热点网关）；Linux 主机可直接用 `--network host` 共享热点网关网络栈，无需 `pf`；Windows 的 Docker 端口映射默认监听所有网卡，也无需 `pf`，只需防火墙放行 `tcp/80,443` 与 `udp/53`。

### Step6：如何判断有没有劫持

管理页顶部的「劫持命中监控」每 3 秒自动刷新，把三层证据合并展示，状态依次为 **等待车机命中 → 已捕获 DNS 查询 → 已捕获接口请求 → 已下发 APK**：

| 层级 | 判定含义 | 日志文件 |
|---|---|---|
| DNS | 车机确实向本机查询了劫持域名 | `/var/log/dnsmasq.log`（`query[A]` 行） |
| Nginx | 车机 HTTP/HTTPS 请求命中了长城或芒果 server 块，含 `$host` 与状态码 | `/var/log/car-web/hijack.log` |
| APK | Django 响应了更新接口，并记录锁定的 APK 名称与 MD5 | `/var/log/car-web/hits.jsonl` |

命令行核对或取 JSON：

```sh
$ curl -s http://$ENTRY_IP/gwm/h6/hits
$ docker exec car_apk_manager sh -c 'tail -n 20 /var/log/dnsmasq.log; tail -n 20 /var/log/car-web/hijack.log; tail -n 20 /var/log/car-web/hits.jsonl'
```

只要 DNS 计数增长而接口计数不增长，说明 DNS 已劫持但车机的 HTTPS 请求未到达本机（检查端口映射、`pf` 规则或车机移动数据是否关闭）；接口计数增长而「已下发 APK」不增长，说明请求已命中但没有锁定 APK。使用 Docker 端口映射时 `pf` 与 vpnkit 会做一次地址转换，日志中的来源 IP 可能显示为 Docker 网关 `172.17.0.1`，不影响是否命中的判定；Linux 下用 `--network host` 可直接看到车机真实 IP。

## How to Build

**Pre-requisites**

In order to run the build environment, you will need to have the following tools installed:

* Docker - https://docs.docker.com/engine/install/

```sh
$ docker build --no-cache -t car_apk_manager:local --build-arg DJANGO_ENV=product .
```

修改源码后重新构建并替换容器：

```sh
$ docker build --no-cache -t car_apk_manager:local --build-arg DJANGO_ENV=product .
$ docker rm -f car_apk_manager
# 然后按 Step1 中对应平台（Linux / macOS / Windows）的 docker run 命令重新启动容器
```

## FAQ

1. 车机如何进入工程模式？

中控台车机系统点击进入【系统设置】，多次点击【版本号】，提示输入密码进入工程模式。

```txt
安波福主机密码: *#34434ab
华阳主机密码: adayo2002

如上面密码无法进入工程模式，可以尝试以下老版本的密码：

*#4435ab
*#1138ab
*#1831aa

```

2. 安波福主机和华阳主机的区别

安波福不能直接装软件，但安装后软件能显示；华阳可以直接装软件，但默认桌面不显示图标，需要使用第三方桌面。

3. 车机连上电脑热点后，命中监控为空 / 芒果 TV 无反应

先执行 `./scripts/diag.sh` 查看四层证据，按「DNS 查询来源统计」判断：

* 只有 `connectivitycheck.*`、`connect.rom.miui.com`、`captive.apple.com` 等连通性探测域名的查询，没有 `gwm.com.cn` / `mgtv.com` 查询，且车机 Wi-Fi 标注「无网络」：说明车机确实在用热点 DNS，但探测公网失败导致系统拒绝把该 Wi-Fi 当作可用网络。本容器已将这些探测域名解析到 `ENTRY_IP` 并由 Nginx 直接返回 `204`，重连热点即可让车机通过校验；若仍显示「无网络」，需排查热点上游联网或关闭车机移动数据。
* 完全没有来自车机 IP（热点网段）的 DNS 查询：车机根本没有把域名解析发到热点网关 `ENTRY_IP`。常见原因是车机内置 4G 车联网仍在联网并优先使用蜂窝数据，或 Android 判定该热点「无法访问互联网」后回退蜂窝；也可能是车机系统写死了公共 DNS。可先关闭车机移动数据 / 拔出车机 SIM 后重新连热点，或查看车机 Wi-Fi 详情页是否标注「无法访问互联网」。
* 有车机 IP 的 DNS 查询，但 `hijack.log` 无记录：说明解析命中了但 HTTPS 请求没到本机，通常是芒果 TV 使用 HttpDns / 硬编码 IP 绕过系统 DNS，或车机不信任自签证书导致 TLS 握手中止。此时纯 DNS 劫持无法覆盖，需要改为 TCP 443 透明重定向并让车机信任 `/etc/nginx/ssl/server.crt`，或在车机侧用 VpnService TUN 接管流量（例如「热投」APK 的方案）。
* 用另一台设备连同一热点，浏览器打开 `http://<ENTRY_IP>/gwm/h6` 可以打开但 `dnsmasq.log` 里没有该设备记录：说明 macOS 网关侧拦截了 53 端口，需检查是否有其他进程占用 53，或按 Step5 的 `pf` 备选规则把 53 重定向到容器。

4. 日志里来源 IP 为什么是 `192.168.65.1`，且时间比宿主机慢 8 小时？

`192.168.65.1` 是 Docker Desktop Linux 虚拟机的网关地址。通过 `-p` 发布端口时，宿主机连接先经 Docker 的用户态代理转发，真实源 IP 会被改写为该网关，容器内的 dnsmasq / Nginx / Django 都看不到车机真实 IP。判断命中请以「DNS 查询 → Nginx 请求 → 更新响应」的时间线为准，监控面板已按时间先后排列；需要真实源 IP 时在宿主机抓包，例如 `sudo tcpdump -i bridge100 -nn -c 20 'port 53 or port 80 or port 443'`。

时间差 8 小时是因为 Alpine 容器默认 UTC。镜像已内置 `tzdata` 并默认设为 `Asia/Shanghai`，按 Step1 命令挂载 `/etc/localtime`（或设置 `-e TZ`）后，三处日志时间即与宿主机一致，监控面板也已统一显示本地时间并按时序合并。

注意：重建镜像会重置容器内 SQLite 数据库，需重新执行「Find local app」并锁定要推送的 APK。

## Contributing

There are many ways to contribute to Car-Apk-Manager:

* Submit [bug reports](https://github.com/car-factory/car_apk_manager/issues) and [feature requests](https://github.com/car-factory/car_apk_manager/issues)
* Upvoting [popular feature requests](https://github.com/car-factory/car_apk_manager/issues?q=is%3Aissue+is%3Aopen+label%3A%22enhancement%22) to show your support

## Ref

* [【开源】第三代哈弗H6、哈弗大狗、坦克300，车机升级地图、安装软件全流程打通](https://90apt.com/5089)
* [各种车机升级软件分享](https://www.123pan.com/s/tinSVv-2aVsh.html)
* [在线生成文件MD5](https://tool.lu/filehash/)
