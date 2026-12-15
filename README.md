# MijiaApiApp — 米家设备跨平台 HTTP API 服务

把 [`aonzey/mijia-api`](https://github.com/aonzey/mijia-api) 封装成一个**安装即可用**的本地服务：
在 Windows / Linux / macOS / Android 上以**完全相同的 HTTP 接口**暴露米家设备能力，任何语言、任何本机应用都能直接调用。

```
 App / 脚本 / Home Assistant / 快捷指令 / Android App
                  │  HTTP + JSON
                  ▼
     MijiaApiApp  127.0.0.1:8787   (FastAPI)
                  │
      ┌───────────┼────────────┐
      ▼           ▼            ▼
   auth.json   MIoT 规格缓存   mijiaAPI → 米家云端
```

---

## 1. 目录结构

| 路径 | 说明 |
| --- | --- |
| `mijia_bridge/` | 跨平台核心：配置、设备桥接、登录管理、REST 路由、服务管理 |
| `vendor/mijiaAPI/` | 上游 mijiaAPI 源码（vendored，GPL-3.0） |
| `packaging/pyinstaller/` | 桌面三平台统一打包 spec |
| `packaging/desktop/` | Windows / Linux / macOS 安装包脚本 |
| `packaging/android/` | Android Termux 方案 + Chaquopy 原生 APK 工程 |
| `examples/` | curl / Python / JavaScript / Android 调用示例 |
| `scripts/smoke_test.py` | 离线集成测试（不接触真实米家账号） |

---

## 2. 源码直接运行

要求 Python ≥ 3.10（推荐 3.11/3.12）。

```bash
python -m pip install -r requirements.txt
python -m mijia_bridge serve
```

启动后：

- 接口文档：<http://127.0.0.1:8787/docs>
- 健康检查：<http://127.0.0.1:8787/api/v1/health>
- 扫码登录：`POST /api/v1/auth/login/start`

默认只监听 `127.0.0.1`，其他设备/应用要访问时用 `--host 0.0.0.0` 并务必设置 `--api-key`。

```bash
python -m mijia_bridge serve --host 0.0.0.0 --port 8787 --api-key my-secret --no-browser
```

---

## 3. 各平台安装

> **最新 Android 更新包（含停止服务 / 退出功能）**：
> <https://github.com/aonzey/mijia-api/releases/tag/v1.1.0-android-exit-20261215>
>
> **全平台初始发布**（Windows / Linux / macOS / Android）：
> <https://github.com/aonzey/mijia-api/releases/tag/v1.0.0-cross-platform-20261215>
>
> 所有资产均已通过 `python scripts/verify_artifacts.py` 校验，并附 `SHA256SUMS.txt`：
>
> | 平台 | Release 资产 | 说明 |
> | --- | --- | --- |
> | Windows | `mijia-api-app.exe` / `MijiaApiApp-windows-portable.zip` | 单文件可执行，双击即用 |
> | Linux x86_64 | `mijia-api-app_1.0.0_amd64.deb` + 便携 `tar.gz` | 内置 CPython |
> | Linux arm64 | `mijia-api-app_1.0.0_arm64.deb` + 便携 `tar.gz` | 内置 CPython |
> | macOS Intel | `MijiaApiApp-1.0.0-macos-x86_64.dmg` + `.app.zip` | 内置 Mach-O CPython |
> | macOS Apple Silicon | `MijiaApiApp-1.0.0-macos-arm64.dmg` + `.app.zip` | 内置 Mach-O CPython |
> | Android | `app-debug.apk` | Chaquopy 原生 APK，含 Python 运行时 |
>
> 全部产物默认监听 `127.0.0.1:8787`，接口文档 `/docs`；跨应用调用加 `--host 0.0.0.0 --api-key`。

### 3.1 Windows

```powershell
# 构建（需要 Python）
powershell -ExecutionPolicy Bypass -File packaging/desktop/build_windows.ps1
```

产物在 `dist/windows/`：

- `MijiaApiApp-windows-portable.zip`：解压后双击 `mijia-api-app.exe` 即用；
- `MijiaApiApp-setup-1.0.0.exe`：NSIS 安装包（需安装 `makensis`），装完在开始菜单启动。

注册开机自启（可选，需管理员权限时系统会提示）：

```powershell
.\dist\windows\mijia-api-app.exe service install
.\dist\windows\mijia-api-app.exe service start
```

### 3.2 Linux

自包含产物在 `dist/linux/`（**内置 CPython 与全部依赖，目标机无需 Python**）：

- `mijia-api-app_1.0.0_amd64.deb` / `..._arm64.deb`：`dpkg -i` 安装，自动注册 systemd 服务；
- `mijia-api-app-1.0.0-linux-x86_64-portable.tar.gz` / `...-aarch64-portable.tar.gz`：解压即用。

```bash
# Debian/Ubuntu x86_64
sudo dpkg -i dist/linux/mijia-api-app_1.0.0_amd64.deb
systemctl status mijia-api-app

# 便携包（任意 Linux）
tar xzf dist/linux/mijia-api-app-1.0.0-linux-x86_64-portable.tar.gz
cd mijia-api-app-1.0.0-linux-x86_64 && ./start.sh serve --no-browser
```

从源码重新构建（本脚本可在 Windows 上交叉产出 Linux ELF）：

```bash
python scripts/fetch_standalone_python.py   # 下载 manylinux CPython
python scripts/build_linux.py               # 生成 x86_64 + aarch64 的 .deb 与便携包
```

> 另附传统 `packaging/desktop/build_linux.sh`，可在真实 Linux 上用 `dpkg-deb`/`appimagetool` 生成 `.AppImage`。

### 3.3 macOS

自包含产物在 `dist/macos/`（内置 CPython Mach-O 与全部依赖）：

- `MijiaApiApp-1.0.0-macos-x86_64.dmg` / `...-arm64.dmg`：双击挂载后拖入 Applications；
- `MijiaApiApp-1.0.0-macos-x86_64.app.zip` / `...-arm64.app.zip`：解压得到 `.app`。

```bash
python scripts/fetch_standalone_python.py
python scripts/fetch_apfs_tool.py           # 下载 Go + 跨平台 DMG 构建器
python scripts/build_macos.py               # 生成 Intel/Apple Silicon 的 .app.zip 与 .dmg
```

启动后访问 <http://127.0.0.1:8787/docs>。亦可终端运行：
`MijiaApiApp.app/Contents/MacOS/mijia-api-app serve --host 0.0.0.0 --api-key my-secret`。

把 `MijiaApiApp.app` 拖进「应用程序」即可。双击启动后访问 <http://127.0.0.1:8787/docs>。
首次运行若被 Gatekeeper 拦截：`系统设置 → 隐私与安全性 → 仍要打开`。

### 3.4 Android

**方案 A（最稳，Termux）**

在 Termux 中：

```bash
pkg install -y git
git clone <你的仓库地址> MijiaApiApp
bash MijiaApiApp/packaging/android/termux/install.sh ~/MijiaApiApp
mijiaapiapp serve --host 0.0.0.0 --port 8787
```

- 桌面快捷方式安装 Termux:Widget 后可用 `~/.shortcuts/MijiaApiApp`；
- 开机自启安装 Termux:Boot 后自动执行 `~/.termux/boot/mijiaapiapp`；
- 本机其他 App 调 `http://127.0.0.1:8787/api/v1`，同一 WiFi 设备调 `http://<手机IP>:8787/api/v1`。

**方案 B（原生 APK，Chaquopy）**

构建产物在 `dist/android/app-debug.apk`，直接 `adb install` 或用蓝牙/文件管理器安装。
打开 App 后即在前台服务中运行 HTTP 服务；所有 Python 代码与依赖都打进 APK。

停止服务有三种方式：

1. App 界面点「停止服务 / 退出」；
2. 状态栏常驻通知点「退出」Action；
3. 设置 API Key 后，从 MacroDroid 等 App 调用 `POST /api/v1/system/shutdown`，并带 `X-API-Key` 请求头。

停止后需重新打开 App 才会再次启动服务；APK 不配置开机自启。

从源码重新构建（脚本自动下载 JDK 21 / Android SDK / Gradle，需 Java 与网络）：

```bash
python scripts/fetch_android_toolchain.py
python scripts/fetch_jdk21.py            # Gradle 8.9 需 JDK 21（Java 25 太新）
python scripts/build_android.py          # 产出 dist/android/app-debug.apk
```

> 注意：原生 APK 体积较大（内含 Python 解释器 + 依赖），且 Chaquopy 的商业授权条款请自行确认。个人/学习用途推荐使用 Termux 方案。

---

## 4. 首次登录

服务启动后执行：

```bash
curl -X POST http://127.0.0.1:8787/api/v1/auth/login/start
```

返回示例：

```json
{
  "ok": true,
  "data": {
    "status": "pending",
    "message": "等待米家 APP 扫码（2 分钟内有效）",
    "qr_url": "https://account.xiaomi.com/...",
    "expires_in": 120
  }
}
```

用米家 APP 扫描 `qr_url` 对应的二维码，然后轮询：

```bash
curl http://127.0.0.1:8787/api/v1/auth/login/status
```

`status` 变为 `success` 后即可调用设备接口。认证文件默认保存在
`~/.config/mijia-api/auth.json`，与上游 mijiaAPI 完全兼容（可直接复用已有登录）。

---

## 5. API 快速参考

所有响应统一为：

```json
{ "ok": true,  "data": ... }
{ "ok": false, "error": { "code": "NOT_FOUND", "message": "..." } }
```

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/health` | 健康检查（公开，无需 API Key） |
| GET | `/api/v1/config` | 查看当前配置（隐藏 API Key） |
| POST | `/api/v1/system/shutdown` | 停止服务（**强制要求 API Key**） |
| GET | `/api/v1/auth/status` | 认证状态 |
| POST | `/api/v1/auth/login/start` | 发起扫码登录 |
| GET | `/api/v1/auth/login/status` | 轮询登录结果 |
| POST | `/api/v1/auth/refresh` | 刷新 Token |
| GET | `/api/v1/homes` | 家庭/房间列表 |
| GET | `/api/v1/devices` | 设备列表（含共享设备与 home/room） |
| GET | `/api/v1/devices/{did}` | 设备详情 + 属性/动作定义 |
| GET | `/api/v1/devices/{did}/spec` | MIoT 原始规格 |
| GET | `/api/v1/devices/{did}/properties` | 读取全部可读属性 |
| GET | `/api/v1/devices/{did}/properties/{name}` | 读取单个属性 |
| PUT | `/api/v1/devices/{did}/properties/{name}` | 设置属性 `{"value": 60}` |
| POST | `/api/v1/devices/{did}/actions/{name}` | 执行动作 `{"value": [2]}` |
| POST | `/api/v1/devices/{did}/speaker/command` | 小爱音箱自然语言指令 |
| POST | `/api/v1/devices/{did}/speaker/play` | 小爱音箱朗读；长文本自动按标点/换行分块、顺序播报 |
| GET | `/api/v1/scenes` | 手动场景列表 |
| POST | `/api/v1/scenes/run` | 执行场景 `{"scene_id_or_name": "回家"}` |
| GET | `/api/v1/consumables` | 耗材列表 |
| POST | `/api/v1/raw/props/get` | 底层 MIoT 读属性 |
| POST | `/api/v1/raw/props/set` | 底层 MIoT 写属性 |
| POST | `/api/v1/raw/action` | 底层 MIoT 动作 |
| POST | `/api/v1/raw/statistics` | 设备统计数据 |

路径中的 `{did}` 也接受设备名称（米家 APP 中设定的名字）。

交互式完整文档（含参数 Schema）：`/docs`；OpenAPI JSON：`/openapi.json`。

---

## 6. 其他应用如何调用

### 6.1 curl

```bash
# 列出设备
curl http://127.0.0.1:8787/api/v1/devices

# 开灯（属性名可从设备详情获取）
curl -X PUT http://127.0.0.1:8787/api/v1/devices/123456/properties/on \
     -H "Content-Type: application/json" \
     -d '{"value": true}'

# 设置亮度
curl -X PUT http://127.0.0.1:8787/api/v1/devices/123456/properties/brightness \
     -H "Content-Type: application/json" -d '{"value": 60}'
```

### 6.2 Python

见 `examples/python_client.py`。

### 6.3 JavaScript / Node.js

见 `examples/js_client.js`（浏览器侧已开启 CORS）。

### 6.4 Android (Kotlin + OkHttp)

见 `examples/android_client.kt`。

### 6.5 开启鉴权后的调用

```bash
curl -H "X-API-Key: my-secret" http://127.0.0.1:8787/api/v1/devices
# 或 ?api_key=my-secret
```

---

## 7. 配置

支持三种方式（优先级递增）：

1. 配置文件：`<data_dir>/config.json`
2. 环境变量（前缀 `MIJIA_APP_`）：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `MIJIA_APP_HOST` | `127.0.0.1` | 监听地址 |
| `MIJIA_APP_PORT` | `8787` | 端口 |
| `MIJIA_APP_AUTH_PATH` | `~/.config/mijia-api/auth.json` | 认证文件 |
| `MIJIA_APP_DATA_DIR` | 各平台用户数据目录 | 缓存/配置目录 |
| `MIJIA_APP_API_KEY` | 空 | 访问密钥 |
| `MIJIA_APP_CORS` | `*` | 允许来源，逗号分隔 |
| `MIJIA_APP_LOG_LEVEL` | `INFO` | 日志级别 |

3. 命令行参数：`--host --port --auth-path --data-dir --api-key --cors --log-level`

> 服务日志统一输出为**纯文本**（已关闭 ANSI 颜色转义），在 Windows CMD / PowerShell 等控制台中不会出现 `←[32mINFO←[0m` 之类的乱码。

查看/保存配置：

```bash
python -m mijia_bridge config
python -m mijia_bridge config --save --api-key my-secret
```

### 7.1 API Key 怎么设置与携带

API Key 是可选的访问密钥；设置后，除 `/docs`、`/health` 等公开路径外，所有接口都必须携带它。

**Android APK：**

1. 打开 MijiaApiApp；
2. 在输入框里填入自定义密钥，例如 `my-secret`（默认掩码显示，点输入框右侧的眼睛图标切换明文/隐藏）；
3. 点「保存 API Key」；若之前已设置过 Key，需先输入原 Key 验证，随后可填写一段「密码提示」；
4. 点「停止服务 / 退出」，然后重新打开 App，使新配置生效。

界面只显示状态（`已设置 APIKey（您的密码提示:…）` 或 `请输入 APIKey（留空表示不启用）`），**不回填明文**；输入框留空表示不修改现有 Key。要清除 Key，点「清除 API Key」并验证原 Key。

> **Android 端安全存储**：API Key 使用 Android Keystore（硬件支持的 AES-GCM 密钥，不可导出）加密后存入 `config.json`，文件中只有密文，明文仅在服务运行时注入内存。升级时若检测到旧版明文 Key 会自动迁移为密文。

**桌面 / 服务器：**

```bash
# 命令行（最高优先级，仅运行时，不写盘）
python -m mijia_bridge serve --api-key my-secret

# 环境变量（仅运行时）
MIJIA_APP_API_KEY=my-secret python -m mijia_bridge serve

# 保存到配置文件（会按平台加密，明文不落盘）
python -m mijia_bridge config --save --api-key my-secret
```

> **桌面端安全存储（按平台原生方式）**：API Key 写入 `config.json` 前会加密——
> - **Windows**：DPAPI（`CryptProtectData`），密钥绑定当前 Windows 用户账户；
> - **macOS**：登录钥匙串保存 256 位主密钥，AES-GCM 加密 Key；
> - **Linux**：libsecret（`secret-tool`）保存主密钥，AES-GCM 加密 Key；
> - 若系统密钥环不可用，自动回退到数据目录内权限为 `0600` 的主密钥文件 + AES-GCM。
>
> 文件中只保存带前缀的密文（如 `dpapi:v1:` / `kc:v1:` / `sk:v1:` / `aes:v1:`），运行时解密到内存。旧版明文配置在首次保存时自动加密迁移。`MIJIA_APP_SECURE_BACKEND=file` 可强制回退后端。

**调用时如何携带：**

推荐用请求头：

```bash
curl -H "X-API-Key: my-secret" http://127.0.0.1:8787/api/v1/devices
```

也可以用查询参数（不如请求头安全，可能进入日志）：

```bash
curl "http://127.0.0.1:8787/api/v1/devices?api_key=my-secret"
```

MacroDroid 中在 HTTP 请求动作里添加 Header：

```text
Header name:  X-API-Key
Header value: my-secret
```

`/api/v1/system/shutdown` 比较特殊：**即使其它接口没有启用 API Key，这个接口也强制要求已设置并携带 API Key**，防止局域网内任意应用关闭服务。

### 7.2 退出服务（四平台一致）

- **Android**：点 App 内「停止服务 / 退出」、状态栏通知「退出」，或带 Key 调用 shutdown 接口。
- **Windows / Linux / macOS**：
  - 前台运行：按 `Ctrl+C` 优雅退出；
  - 后台服务 / 其它应用控制：带 Key 调用 shutdown 接口，服务端会优雅停止 uvicorn 并退出进程：

```bash
curl -X POST -H "X-API-Key: my-secret" http://127.0.0.1:8787/api/v1/system/shutdown
```

  - 以系统服务运行时也可用平台命令停止：`systemctl stop mijia-api-app`（Linux）、`launchctl` 卸载 LaunchAgent（macOS）、`schtasks /End /TN MijiaApiApp`（Windows）。

---

## 8. 安全建议

- 默认只绑定 `127.0.0.1`，仅本机应用可访问；
- 需要跨设备访问时：绑定 `0.0.0.0` + 设置 `api-key` + 防火墙限制来源网段；
- `auth.json` 等价于米家账号凭证，请勿提交到 Git 或发给他人；
- 本服务不对外网做鉴权穿透，请用反向代理/TLS 处理公网场景。

---

## 9. 开发与验证

```bash
python -m pip install -r requirements.txt httpx
python scripts/smoke_test.py       # 25 项离线断言，不接触真实账号
python -m compileall -q mijia_bridge vendor
```

一键构建当前平台：

```bash
python scripts/build.py
```

---

## 10. 许可

上游 `mijiaAPI` 为 **GPL-3.0-or-later**，本项目作为其衍生作品同样按 GPL-3.0 分发。
详见 `LICENSE.upstream` 与 `NOTICE.md`。本软件仅供学习交流，不得用于商业用途。
