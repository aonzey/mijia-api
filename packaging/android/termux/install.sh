#!/usr/bin/env bash
# Android / Termux 一键安装：把 MijiaApiApp 安装为 Termux 内的本地 HTTP 服务。
# 用法：
#   pkg install -y git curl
#   curl -sL <raw-url>/install.sh -o install.sh && bash install.sh /path/to/MijiaApiApp
# 不带参数时默认使用当前目录作为源码目录。
set -euo pipefail

SRC="${1:-$PWD}"
PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
APP_DIR="$PREFIX/share/mijiaapiapp"
VENV="$PREFIX/var/mijiaapiapp/venv"

echo "==> [1/7] 检查源码目录: $SRC"
if [[ ! -f "$SRC/requirements.txt" || ! -d "$SRC/mijia_bridge" ]]; then
  echo "源码目录不正确：需要 requirements.txt / mijia_bridge / vendor" >&2
  exit 1
fi

echo "==> [2/7] 安装 Termux 系统依赖"
pkg update -y
pkg install -y python clang make libffi openssl libjpeg-turbo libpng openjpeg

echo "==> [3/7] 创建虚拟环境"
mkdir -p "$(dirname "$VENV")"
python -m venv "$VENV"
source "$VENV/bin/activate"

echo "==> [4/7] 安装 Python 依赖（首次可能需要编译，请耐心）"
python -m pip install --upgrade pip
python -m pip install -r "$SRC/requirements.txt"

echo "==> [5/7] 安装应用代码到 $APP_DIR"
mkdir -p "$APP_DIR"
cp -r "$SRC/mijia_bridge" "$APP_DIR/"
cp -r "$SRC/vendor" "$APP_DIR/"
cp "$SRC/NOTICE.md" "$APP_DIR/" 2>/dev/null || true

echo "==> [6/7] 创建命令与快捷启动"
cat > "$PREFIX/bin/mijiaapiapp" <<EOF
#!/usr/bin/env bash
source "$VENV/bin/activate"
cd "$APP_DIR"
exec python -m mijia_bridge "\$@"
EOF
chmod +x "$PREFIX/bin/mijiaapiapp"

mkdir -p "$HOME/.shortcuts"
cat > "$HOME/.shortcuts/MijiaApiApp" <<EOF
#!/usr/bin/env bash
source "$VENV/bin/activate"
cd "$APP_DIR"
termux-wake-lock
python -m mijia_bridge serve --host 0.0.0.0 --port 8787
EOF
chmod +x "$HOME/.shortcuts/MijiaApiApp"

mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/mijiaapiapp" <<EOF
#!/usr/bin/env bash
termux-wake-lock
source "$VENV/bin/activate"
cd "$APP_DIR"
python -m mijia_bridge serve --host 0.0.0.0 --port 8787 --no-browser
EOF
chmod +x "$HOME/.termux/boot/mijiaapiapp"

echo "==> [7/7] 完成"
echo "启动服务:  mijiaapiapp serve --host 0.0.0.0 --port 8787"
echo "接口文档:  http://127.0.0.1:8787/docs"
echo "局域网调用: http://<手机IP>:8787/api/v1"
echo "可选: 安装 Termux:Widget 添加桌面快捷方式；安装 Termux:Boot 实现开机自启。"
