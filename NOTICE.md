# 第三方声明 / Third-party notices

## MijiaApiApp

MijiaApiApp 是 `aonzey/mijia-api` 的跨平台封装与再发布版本，在其基础上增加了
HTTP REST 服务层、缓存/鉴权/服务化能力以及 Windows / Linux / macOS / Android
的打包方案。

## 上游项目

- 项目：mijiaAPI — <https://github.com/aonzey/mijia-api>
- 作者：Do1e <i@do1e.cn>
- 许可：GPL-3.0-or-later（见 `LICENSE.upstream`）

本项目以源码形式 vendored 了上游 `mijiaAPI/` 包（位于 `vendor/mijiaAPI/`），
并根据 GPL-3.0 的要求随产品附带完整许可证文本与源码。

## 其他依赖

本项目运行时依赖以下开源组件，各自遵循其原许可证：

- FastAPI (MIT)
- Uvicorn (BSD-3-Clause)
- Pydantic (MIT)
- Pillow (HPND)
- PyCryptodome (Public Domain / BSD-style)
- qrcode (MIT)
- requests (Apache-2.0)
- tzlocal (MIT / Apache-2.0)

Android APK 方案使用 Chaquopy（Apache-2.0，商业项目需遵守其授权条款）。

## 合规提示

上游代码采用 **GPL-3.0 强传染性许可证**。根据许可证要求：

1. 分发本软件（包括打包后的二进制文件）时必须提供对应源码；
2. 任何基于本项目的修改或衍生作品必须以 GPL-3.0 或兼容许可证开源；
3. 不得移除本声明与上游许可证文本。

本软件仅供学习交流使用，使用米家账号与设备所产生的后果由使用者自行承担。
