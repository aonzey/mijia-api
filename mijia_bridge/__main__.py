"""CLI entry point: ``python -m mijia_bridge`` / frozen ``mijia-api-app``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

import uvicorn

from . import __version__
from .config import ServerConfig, load_config, platform_name
from .logconfig import plain_log_config
from .server import create_app

COMMANDS = {"serve", "login", "service", "config", "version"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mijia-api-app",
        description="米家设备跨平台 HTTP API 服务（Windows / Linux / macOS / Android）",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="启动 HTTP API 服务（默认命令）")
    serve.add_argument("--host", default=None, help="监听地址，默认 127.0.0.1；局域网调用用 0.0.0.0")
    serve.add_argument("--port", type=int, default=None, help="监听端口，默认 8787")
    serve.add_argument("--auth-path", default=None, help="auth.json 路径或其所在目录")
    serve.add_argument("--data-dir", default=None, help="缓存/配置目录")
    serve.add_argument("--config", default=None, help="配置文件路径")
    serve.add_argument("--api-key", default=None, help="接口访问密钥；设置后请求需带 X-API-Key")
    serve.add_argument("--cors", default=None, help="允许的来源，逗号分隔；默认 *")
    serve.add_argument("--log-level", default=None, help="DEBUG/INFO/WARNING/ERROR")
    serve.add_argument("--no-browser", action="store_true", help="不自动打开接口文档")

    login = sub.add_parser("login", help="命令行二维码登录（交互式）")
    login.add_argument("--auth-path", default=None)
    login.add_argument("--config", default=None)

    service = sub.add_parser("service", help="后台服务管理")
    service.add_argument("action", choices=["install", "uninstall", "start"])
    service.add_argument("--config", default=None)
    service.add_argument("--host", default=None)
    service.add_argument("--port", type=int, default=None)
    service.add_argument("--auth-path", default=None)
    service.add_argument("--data-dir", default=None)
    service.add_argument("--no-browser", action="store_true", help=argparse.SUPPRESS)

    config_cmd = sub.add_parser("config", help="查看/保存配置")
    config_cmd.add_argument("--config", default=None)
    config_cmd.add_argument("--save", action="store_true", help="写入配置文件")
    config_cmd.add_argument("--host", default=None)
    config_cmd.add_argument("--port", type=int, default=None)
    config_cmd.add_argument("--auth-path", default=None)
    config_cmd.add_argument("--data-dir", default=None)
    config_cmd.add_argument("--api-key", default=None)

    sub.add_parser("version", help="显示版本号")

    return parser


def _resolve(args: argparse.Namespace) -> ServerConfig:
    overrides: dict = {}
    for name in ("host", "port", "auth_path", "data_dir", "api_key", "log_level"):
        if hasattr(args, name) and getattr(args, name) is not None:
            overrides[name] = getattr(args, name)
    if hasattr(args, "cors") and args.cors is not None:
        overrides["cors_origins"] = [x.strip() for x in args.cors.split(",") if x.strip()]
    return load_config(config_file=getattr(args, "config", None), **overrides)


def _print_banner(config: ServerConfig) -> None:
    base = f"http://{config.host}:{config.port}"
    print("=" * 66)
    print(f"  MijiaApiApp v{__version__}  [{platform_name()}]")
    print(f"  API 文档   : {base}/docs")
    print(f" 健康检查   : {base}/api/v1/health")
    print(f" 扫码登录   : POST {base}/api/v1/auth/login/start")
    print(f" 数据目录   : {config.data_dir}")
    print(f" 认证文件   : {config.auth_path}")
    if config.api_key:
        print(" 接口鉴权   : 已开启 (X-API-Key)")
    else:
        print(" 接口鉴权   : 未开启 (仅建议本机使用)")
    if config.host in ("0.0.0.0", "::"):
        print(" 局域网访问 : http://<本机IP>:" + str(config.port))
    print("=" * 66, flush=True)


def cmd_serve(args: argparse.Namespace) -> None:
    config = _resolve(args)
    _print_banner(config)

    # Keep a handle to the live uvicorn.Server so the shutdown endpoint can
    # stop it gracefully (Ctrl+C remains available as a local fallback).
    server_holder: dict = {}

    def _shutdown() -> None:
        server = server_holder.get("server")
        if server is not None:
            server.should_exit = True

    app = create_app(config, shutdown_hook=_shutdown)
    if not args.no_browser:
        from .service import open_browser

        open_browser(f"http://127.0.0.1:{config.port}/docs")

    server_config = uvicorn.Config(
        app,
        host=config.host,
        port=config.port,
        log_level=config.log_level.lower(),
        access_log=True,
        log_config=plain_log_config(),  # plain text: no ANSI escapes on Windows CMD
    )
    server = uvicorn.Server(server_config)
    server_holder["server"] = server
    server.run()


def cmd_login(args: argparse.Namespace) -> None:
    from vendor.mijiaAPI import mijiaAPI

    config = _resolve(args)
    api = mijiaAPI(auth_data_path=str(config.auth_path))
    if api.available:
        print("当前认证仍然有效，无需重新登录。")
        return
    api.login()
    print(f"登录成功，认证已保存。")


def cmd_service(args: argparse.Namespace) -> None:
    from . import service

    config = _resolve(args)
    if args.action == "install":
        result = service.install(config)
    elif args.action == "uninstall":
        result = service.uninstall()
    else:
        result = service.start_now()
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_config(args: argparse.Namespace) -> None:
    config = _resolve(args)
    if args.save:
        path = config.save()
        print(f"配置已保存: {path}")
    print(json.dumps(config.public_dict(), ensure_ascii=False, indent=2))


def main(argv: Optional[list[str]] = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in COMMANDS:
        argv = ["serve", *argv]
    args = build_parser().parse_args(argv)
    {
        "serve": cmd_serve,
        "login": cmd_login,
        "service": cmd_service,
        "config": cmd_config,
        "version": lambda _: print(__version__),
    }[args.command](args)


if __name__ == "__main__":
    main()
