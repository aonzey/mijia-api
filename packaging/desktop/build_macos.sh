#!/usr/bin/env bash
# macOS 打包：PyInstaller .app + DMG 镜像
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/dist/macos"
SPEC="$ROOT/packaging/pyinstaller/mijia-api-app.spec"
VERSION="1.0.0"

mkdir -p "$OUT"
echo "[1/4] 安装 Python 依赖 ..."
python3 -m pip install -q -r "$ROOT/requirements.txt" pyinstaller

echo "[2/4] PyInstaller 构建 .app ..."
cd "$ROOT"
python3 -m PyInstaller --noconfirm --clean --distpath "$OUT" --workpath "$ROOT/build/macos" "$SPEC"

APP="$OUT/MijiaApiApp.app"
if [[ ! -d "$APP" ]]; then echo "未找到 $APP" >&2; exit 1; fi
cp "$ROOT/NOTICE.md" "$OUT/"
cp "$ROOT/LICENSE.upstream" "$OUT/"

echo "[3/4] 写入启动配置样例 ..."
cat > "$OUT/config.example.json" <<'EOF'
{
  "host": "127.0.0.1",
  "port": 8787,
  "api_key": "",
  "cors_origins": ["*"],
  "log_level": "INFO"
}
EOF

echo "[4/4] 生成 DMG ..."
DMG="$OUT/MijiaApiApp-${VERSION}.dmg"
rm -f "$DMG"
hdiutil create -volname "MijiaApiApp" -srcfolder "$APP" -ov -format UDZO "$DMG"

echo "完成：$OUT"
ls -lh "$OUT"
