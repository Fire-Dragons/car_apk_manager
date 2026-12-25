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
    -v /path/to/apk:/opt/apk \
    --restart always \
    car_apk_manager:local
```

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
  2. 手机启用热点并将DNS设置为`$ENTRY_IP`；笔记本无线建议关闭ipv6服务；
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
$ dig ottupdate.api.mgtv.com @10.10.100.100 +short
10.10.100.100

$ curl -k --resolve ottupdate.api.mgtv.com:443:10.10.100.100 \
    https://ottupdate.api.mgtv.com/mgtv/appUpdate
$ curl -k --resolve ottupdate.api.mgtv.com:443:10.10.100.100 \
    https://ottupdate.api.mgtv.com/mgtv/pluginUpdate
$ curl -k --resolve ottupdate.api.mgtv.com:443:10.10.100.100 \
    https://ottupdate.api.mgtv.com/mgtv/patchUpdate
```

- `/mgtv/appUpdate`：返回 `errno`、`msg`、`serverTime`、`seqid` 及 `data{state,url,url_backup,type,desc,ver,operators,update_time,multicast_pid,multicast_url,upgrade_passage,apkmd5,up_silent,sizeKb}`，其中 `{{URL}}`、`{{MD5}}`、`{{SIZE_KB}}`、`{{NOW}}`、`{{RAND}}`、`{{TIME}}` 按锁定 APK 自动填充。
- `/mgtv/pluginUpdate`：返回 `code:0` 与 `data{state,version,url,md5,sizeKb}`。
- `/mgtv/patchUpdate`：返回 `data{patch:{},state:"1"}` 空补丁，避免芒果升级流程中断；无锁定 APK 时所有升级接口均返回该空响应。

车机侧：锁定芒果 TV 车机版官方 APK 后，关闭车机移动数据、连接指向本服务的热点，打开车机「芒果 TV」触发升级弹窗即可。DNS 常驻劫持 `ottupdate.api.mgtv.com`、`*.mgtv.com`、`*.nunaios.com`，升级期间其他芒果请求由本机返回 404，装完 APK 后关闭热点或改回 DNS 即恢复正常访问。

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

## Contributing

There are many ways to contribute to Car-Apk-Manager:

* Submit [bug reports](https://github.com/car-factory/car_apk_manager/issues) and [feature requests](https://github.com/car-factory/car_apk_manager/issues)
* Upvoting [popular feature requests](https://github.com/car-factory/car_apk_manager/issues?q=is%3Aissue+is%3Aopen+label%3A%22enhancement%22) to show your support

## Ref

* [【开源】第三代哈弗H6、哈弗大狗、坦克300，车机升级地图、安装软件全流程打通](https://90apt.com/5089)
* [各种车机升级软件分享](https://www.123pan.com/s/tinSVv-2aVsh.html)
* [在线生成文件MD5](https://tool.lu/filehash/)
