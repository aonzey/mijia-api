"""Thread-safe bridge between the HTTP layer and the vendored mijiaAPI library.

Design notes
------------
* ``mijiaAPI`` performs blocking network I/O.  FastAPI sync endpoints already run
  in a worker thread, and every bridge method is additionally guarded by an
  ``RLock`` so a single authenticated session is shared safely.
* Device lists, home lists and MIoT specs are cached in memory and on disk.  A
  naive ``mijiaDevice`` construction re-fetches the full device list for every
  property read, which is far too slow for an HTTP service.  ``DeviceHandle``
  below resolves a device once and then calls the low-level prop/action APIs.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Optional, Union

from vendor.mijiaAPI import mijiaAPI
from vendor.mijiaAPI.devices import DevProp, get_device_info
from vendor.mijiaAPI.errors import LoginError

from .config import ServerConfig


class NotAuthenticated(RuntimeError):
    """Raised when no usable auth.json is available."""


class DeviceNotFound(RuntimeError):
    """Raised when did/dev_name cannot be resolved."""


class SpecNotFound(RuntimeError):
    """Raised when a device has no spec_type / MIoT spec."""


class DeviceHandle:
    """A resolved device with cached spec, offering get/set/action."""

    def __init__(self, api: mijiaAPI, entry: dict, spec: dict, delay: float = 0.2):
        self.api = api
        self.did = entry["did"]
        self.name = entry.get("name", self.did)
        self.model = entry.get("model", "")
        self.spec_type = entry.get("spec_type")
        self.online = entry.get("isOnline")
        self.delay = delay

        self._props: dict[str, dict] = {}
        for prop in spec.get("properties", []):
            self._props[prop["name"]] = prop
            if "-" in prop["name"]:
                self._props[prop["name"].replace("-", "_")] = prop
        self._actions: dict[str, dict] = {
            act["name"]: act for act in spec.get("actions", [])
        }
        self.spec = spec

    @property
    def property_names(self) -> list[str]:
        return [name for name in self._props if "_" not in name]

    @property
    def action_names(self) -> list[str]:
        return list(self._actions)

    def describe(self) -> dict[str, Any]:
        return {
            "did": self.did,
            "name": self.name,
            "model": self.model,
            "spec_type": self.spec_type,
            "online": self.online,
            "properties": [
                {
                    "name": p["name"],
                    "description": p.get("description"),
                    "type": p.get("type"),
                    "rw": p.get("rw"),
                    "range": p.get("range"),
                    "value_list": p.get("value-list"),
                }
                for p in self.spec.get("properties", [])
            ],
            "actions": [
                {"name": a["name"], "description": a.get("description")}
                for a in self.spec.get("actions", [])
            ],
        }

    def get(self, name: str) -> Any:
        prop = self._props.get(name)
        if prop is None:
            raise ValueError(
                f"不支持的属性: {name}, 可用属性: {self.property_names}"
            )
        if "r" not in prop.get("rw", ""):
            raise ValueError(f"属性 {name} 不可读取")
        method = dict(prop["method"])
        method["did"] = self.did
        result = self.api.get_devices_prop(method)
        if isinstance(result, list):
            result = result[0] if result else {}
        if result.get("code", 0) != 0:
            raise RuntimeError(
                f"读取 {self.name}.{name} 失败, code={result.get('code')}"
            )
        if self.delay:
            time.sleep(self.delay)
        return result.get("value")

    def get_many(self, names: Optional[list[str]] = None) -> dict[str, Any]:
        names = names or self.property_names
        output: dict[str, Any] = {}
        for name in names:
            try:
                output[name] = self.get(name)
            except Exception as exc:  # keep partial results useful for callers
                output[name] = f"<读取失败: {exc}>"
        return output

    def set(self, name: str, value: Any) -> dict[str, Any]:
        prop = self._props.get(name)
        if prop is None:
            raise ValueError(
                f"不支持的属性: {name}, 可用属性: {self.property_names}"
            )
        if "w" not in prop.get("rw", ""):
            raise ValueError(f"属性 {name} 不可写入")
        coerced = _coerce_value(prop, value)
        method = dict(prop["method"])
        method["did"] = self.did
        method["value"] = coerced
        result = self.api.set_devices_prop(method)
        if isinstance(result, list):
            result = result[0] if result else {}
        code = result.get("code", 0)
        if code not in (0, 1):
            raise RuntimeError(
                f"设置 {self.name}.{name} 失败, code={code}: "
                f"{result.get('message', '未知错误')}"
            )
        if self.delay:
            time.sleep(self.delay)
        return {**result, "accepted": code == 1}

    def action(
        self,
        name: str,
        value: Optional[list] = None,
        inputs: Optional[list] = None,
        extra: Optional[dict] = None,
    ) -> dict[str, Any]:
        act = self._actions.get(name)
        if act is None:
            raise ValueError(
                f"不支持的动作: {name}, 可用动作: {self.action_names}"
            )
        method = dict(act["method"])
        method["did"] = self.did
        if value is not None:
            method["value"] = value
        # mijiaDevice's ``_in=...`` kwarg maps to the raw MIoT key ``in``.
        if inputs is not None:
            method["in"] = inputs
        if extra:
            for key, item in extra.items():
                if key in method:
                    raise ValueError(f"无效的动作参数: {key}")
                method[key] = item
        result = self.api.run_action(method)
        if isinstance(result, list):
            result = result[0] if result else {}
        code = result.get("code", 0)
        if code not in (0, 1):
            raise RuntimeError(
                f"执行 {self.name}.{name} 失败, code={code}: "
                f"{result.get('message', '未知错误')}"
            )
        if self.delay:
            time.sleep(self.delay)
        return {**result, "accepted": code == 1}

    # --------------------------------------------------------------- long TTS
    def speak_text(
        self,
        text: str,
        *,
        max_chars: int = 400,
        max_bytes: int = 1100,
        gap_sec: float = 0.35,
        chars_per_sec: float = 4.5,
        max_chunks: int = 100,
        split_enabled: bool = True,
    ) -> dict[str, Any]:
        """Read text aloud, splitting long input into MIoT-safe chunks.

        MIoT ``play-text`` rejects payloads above ~3900 UTF-8 bytes with
        ``code=-704002000``.  Splitting at sentence/clause boundaries keeps
        each request small, and pacing between chunks lets the speaker finish
        one sentence before the next one is pushed (otherwise a new ``in``
        command interrupts whatever is currently playing).

        Returns a summary dict: chunk count, per-chunk results and whether all
        chunks were accepted.
        """
        chunks = split_text(
            text,
            max_chars=max_chars,
            max_bytes=max_bytes,
            max_chunks=max_chunks,
        ) if split_enabled else [text]

        results: list[dict[str, Any]] = []
        last_sent_at: float | None = None
        for idx, chunk in enumerate(chunks):
            wait_sec = 0.0
            if idx > 0 and last_sent_at is not None:
                # Wait for the PREVIOUS chunk (the one currently being spoken)
                # to finish before pushing this one.  MIoT ``play-text``
                # interrupts whatever is playing, so sending too early drops
                # the tail of the previous chunk (heard as "missing content"),
                # while waiting for the wrong chunk idles the speaker for ages
                # (heard as a long pause).  Base the estimate on chunks[idx-1]
                # and subtract time already elapsed since it was sent -- the
                # HTTP round-trip itself counts as speaking time.
                prev = chunks[idx - 1]
                prev_duration = len(prev) / max(chars_per_sec, 0.1)
                wake_at = last_sent_at + prev_duration + gap_sec
                wait_sec = max(0.0, wake_at - time.monotonic())
                if wait_sec > 0:
                    time.sleep(wait_sec)
            # Capture the send instant *before* the HTTP call: the speaker
            # starts talking as soon as the command is dispatched, so the
            # round-trip time counts toward this chunk's speaking duration.
            last_sent_at = time.monotonic()
            res = self.action("play-text", inputs=[chunk])
            # MIoT uses code 0 = done, 1 = accepted/queued; both mean success.
            chunk_ok = res.get("code") in (0, 1)
            results.append(
                {
                    "index": idx,
                    "chars": len(chunk),
                    "ok": chunk_ok,
                    "wait_sec": round(wait_sec, 2),
                    "text": chunk,
                    "result": res,
                }
            )

        failed = [r for r in results if not r["ok"]]
        return {
            "chunks": len(chunks),
            "chars": len(text),
            "bytes": len(text.encode("utf-8")),
            "all_ok": not failed,
            "results": results,
        }


# Characters that end a sentence/clause.  We prefer to break after one of
# these so each chunk sounds natural when read aloud.  Newlines are handled
# separately below: they are a *hard* chunk boundary, not a soft preference.
_CLAUSE_BREAKS = "。！？!?；;"
_SOFT_BREAKS = "，,、：: "
_LINE_BREAKS = "\r\n"


def split_text(
    text: str,
    *,
    max_chars: int = 400,
    max_bytes: int = 1100,
    max_chunks: int = 100,
) -> list[str]:
    """Split *text* into chunks bounded by both character and UTF-8 byte size.

    Boundary priority (highest first):
      1. newline (``\\n``, ``\\r\\n`` or a lone ``\\r``) -- a **hard** chunk
         boundary, so every line / paragraph is spoken on its own with a
         natural pause between them (blank lines never produce empty chunks).
      2. clause break (。！？；!?;) -- preferred, but may be packed together.
      3. soft break (，,、：: space) -- used deeper inside longer sentences.

    Algorithm (two stages):
      1. Break the text into natural units, tagging each unit with whether it
         ends on a newline.  A unit longer than the limit is hard-split while
         preserving that tag on its final piece.
      2. Pack units into chunks without exceeding either limit, but always
         flush the buffer when a newline-terminated unit is seen.  Text with
         no newlines therefore keeps the exact previous behaviour.

    ``max_chunks`` bounds very long requests: once reached, all remaining
    units are folded into the final chunk (which may then exceed the soft
    limits, but content is never silently dropped).
    """
    if not text:
        return [""]

    def fits(s: str) -> bool:
        return len(s) <= max_chars and len(s.encode("utf-8")) <= max_bytes

    # ---- stage 1: natural units -------------------------------------------
    # Each unit is (text, ends_with_newline).  CRLF is kept as two characters
    # in the text so joining all chunks always reproduces the input exactly.
    units: list[tuple[str, bool]] = []
    cur = ""
    i = 0
    size = len(text)
    while i < size:
        ch = text[i]
        cur += ch
        i += 1
        if ch == "\r" and i < size and text[i] == "\n":
            # CRLF: defer the boundary to the following \n so both characters
            # stay inside the same unit (and therefore the same chunk).
            continue
        if ch in _LINE_BREAKS:
            if not cur.strip() and units:
                # Blank line: append the newline to the previous unit instead
                # of emitting an empty chunk.  Still lossless.
                prev, _ = units[-1]
                units[-1] = (prev + cur, True)
            else:
                units.append((cur, True))
            cur = ""
        elif ch in _CLAUSE_BREAKS:
            units.append((cur, False))
            cur = ""
        elif ch in _SOFT_BREAKS and len(cur) >= max_chars // 3:
            # Only treat soft breaks as boundaries deeper into a sentence so
            # we do not split after every comma.
            units.append((cur, False))
            cur = ""
    if cur:
        units.append((cur, False))

    # A leading blank line would otherwise become a newline-only chunk.
    while len(units) > 1 and not units[0][0].strip() and units[0][1]:
        head, _ = units.pop(0)
        nxt, nxt_line = units[0]
        units[0] = (head + nxt, nxt_line)

    # Hard-split any oversized unit so every unit fits on its own.  The
    # newline tag stays on the final piece of that line.
    small: list[tuple[str, bool]] = []
    for unit, line_end in units:
        if fits(unit):
            small.append((unit, line_end))
            continue
        piece = ""
        for ch in unit:
            if piece and not fits(piece + ch):
                small.append((piece, False))
                piece = ch
            else:
                piece += ch
        if piece:
            small.append((piece, line_end))

    # ---- stage 2: pack units into chunks ----------------------------------
    chunks: list[str] = []
    buf = ""
    for unit, line_end in small:
        if not buf:
            buf = unit
        elif fits(buf + unit):
            buf += unit
        else:
            chunks.append(buf)
            buf = unit
        if line_end and buf:
            # Newlines are hard boundaries: never merge the next line here.
            chunks.append(buf)
            buf = ""
        if len(chunks) >= max_chunks:
            break
    if buf and len(chunks) < max_chunks:
        chunks.append(buf)
    elif buf and chunks:
        chunks[-1] += buf  # fold remainder into last chunk at the cap

    return chunks or [""]


def _coerce_value(prop: dict, value: Any) -> Any:
    """Mirror upstream ``mijiaDevice.set`` validation using the cached spec."""
    p = DevProp(prop)
    ptype = p.type
    if ptype == "bool":
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"true", "1", "on", "yes"}:
                value = True
            elif lowered in {"false", "0", "off", "no"}:
                value = False
            else:
                raise ValueError(f"无效布尔值: {value}")
        elif isinstance(value, int) and not isinstance(value, bool):
            if value not in (0, 1):
                raise ValueError(f"无效布尔值: {value}")
            value = bool(value)
        elif not isinstance(value, bool):
            raise ValueError(f"无效布尔值: {value}")
    elif ptype in ("int", "uint"):
        value = int(value)
        if p.range:
            low, high = p.range[0], p.range[1]
            if value < low or value > high:
                raise ValueError(f"{value} 超出范围 {p.range[:2]}")
            if len(p.range) >= 3 and p.range[2] != 1:
                if (value - low) % p.range[2] != 0:
                    raise ValueError(f"{value} 不符合步长 {p.range[2]}")
    elif ptype == "float":
        value = float(value)
        if p.range:
            if value < p.range[0] or value > p.range[1]:
                raise ValueError(f"{value} 超出范围 {p.range[:2]}")
    elif ptype == "string":
        if not isinstance(value, str):
            value = str(value)
    else:
        raise ValueError(f"不支持的属性类型: {ptype}")
    if p.value_list and value not in [item["value"] for item in p.value_list]:
        raise ValueError(f"无效值 {value}, 可选值: {p.value_list}")
    return value


class MijiaBridge:
    """Shared service state: auth, caches, login coordination."""

    def __init__(self, config: ServerConfig):
        self.cfg = config
        self.started_at = time.time()
        self._lock = threading.RLock()
        self._api: Optional[mijiaAPI] = None
        self._homes: list[dict] = []
        self._homes_ts = 0.0
        self._devices: list[dict] = []
        self._devices_ts = 0.0
        self._specs: dict[str, dict] = {}
        self._handles: dict[str, DeviceHandle] = {}
        self._login_manager = None
        self.cfg.data_dir.mkdir(parents=True, exist_ok=True)
        self._restore_session()

    # ------------------------------------------------------------------ auth
    def _restore_session(self) -> None:
        path = Path(self.cfg.auth_path)
        if not path.exists():
            return
        try:
            api = mijiaAPI(auth_data_path=str(path))
            if not api.available:
                api._refresh_token()
            self._api = api
        except Exception as exc:  # a stale file must not prevent startup
            print(f"[mijia] 认证文件暂不可用 ({exc}); 可通过 /auth/login/start 重新登录")
            self._api = None

    def authenticated(self) -> bool:
        with self._lock:
            return self._api is not None and bool(self._api.available)

    def auth_info(self) -> dict[str, Any]:
        with self._lock:
            data: dict[str, Any] = {
                "authenticated": self._api is not None and bool(self._api.available),
                "auth_path": str(self.cfg.auth_path),
                "auth_file_exists": Path(self.cfg.auth_path).exists(),
            }
            if self._api is not None:
                auth = getattr(self._api, "auth_data", {}) or {}
                data["userId"] = auth.get("userId")
                data["expireTime"] = auth.get("expireTime")
                data["saveTime"] = auth.get("saveTime")
            return data

    def api(self, refresh: bool = True) -> mijiaAPI:
        with self._lock:
            if self._api is None:
                if not Path(self.cfg.auth_path).exists():
                    raise NotAuthenticated(
                        "尚未登录，请调用 POST /api/v1/auth/login/start 扫码"
                    )
                self._api = mijiaAPI(auth_data_path=str(self.cfg.auth_path))
            if refresh:
                try:
                    if not self._api.available:
                        self._api._refresh_token()
                except LoginError as exc:
                    raise NotAuthenticated(f"认证已失效，请重新登录: {exc}") from exc
                except Exception as exc:
                    raise NotAuthenticated(f"认证检查失败: {exc}") from exc
            return self._api

    def adopt_api(self, api: mijiaAPI) -> None:
        """Called by the login manager after a successful QR login."""
        with self._lock:
            self._api = api
            self._invalidate_caches()

    def refresh_token(self) -> dict[str, Any]:
        with self._lock:
            api = self.api(refresh=False)
            api._refresh_token()
            return self.auth_info()

    def _invalidate_caches(self) -> None:
        self._devices.clear()
        self._devices_ts = 0.0
        self._homes.clear()
        self._homes_ts = 0.0
        self._specs.clear()
        self._handles.clear()

    # --------------------------------------------------------------- devices
    def homes(self, force: bool = False) -> list[dict]:
        with self._lock:
            now = time.time()
            if not force and self._homes and now - self._homes_ts < self.cfg.devices_cache_ttl:
                return list(self._homes)
            self._homes = self.api().get_homes_list()
            self._homes_ts = now
            return list(self._homes)

    def devices(
        self,
        home_id: Optional[str] = None,
        include_shared: bool = True,
        force: bool = False,
    ) -> list[dict]:
        with self._lock:
            now = time.time()
            if not force and self._devices and now - self._devices_ts < self.cfg.devices_cache_ttl:
                devices = list(self._devices)
            else:
                api = self.api()
                devices = api.get_devices_list()
                if include_shared:
                    try:
                        devices = devices + api.get_shared_devices_list()
                    except Exception:
                        pass
                self._devices = devices
                self._devices_ts = now

            if home_id is not None:
                devices = [d for d in devices if str(d.get("home_id")) == str(home_id)]

            location = self._location_map()
            enriched: list[dict] = []
            for device in devices:
                home_name, room_name = location.get(device.get("did"), ("未知", "未知"))
                item = dict(device)
                item["home"] = home_name
                item["room"] = room_name
                enriched.append(item)
            return enriched

    def _location_map(self) -> dict[str, tuple[str, str]]:
        mapping: dict[str, tuple[str, str]] = {}
        try:
            for home in self.homes():
                for room in home.get("roomlist", []) or []:
                    for did in room.get("dids", []) or []:
                        mapping[did] = (home.get("name", ""), room.get("name", ""))
        except Exception:
            pass
        return mapping

    def resolve_device(
        self, did: Optional[str] = None, dev_name: Optional[str] = None
    ) -> dict:
        if not did and not dev_name:
            raise ValueError("必须提供 did 或 dev_name 之一")
        devices = self.devices()
        if did:
            matches = [d for d in devices if str(d.get("did")) == str(did)]
            # Allow the path segment to be a device name too, which keeps the
            # API convenient for scripts that only know the MI Home name.
            if not matches:
                matches = [d for d in devices if d.get("name") == did]
        else:
            matches = [d for d in devices if d.get("name") == dev_name]
        if not matches:
            raise DeviceNotFound(f"未找到设备: {did or dev_name}")
        return matches[0]

    def device(
        self, did: Optional[str] = None, dev_name: Optional[str] = None
    ) -> DeviceHandle:
        entry = self.resolve_device(did, dev_name)
        did = str(entry["did"])
        with self._lock:
            if did in self._handles:
                return self._handles[did]
            spec_type = entry.get("spec_type")
            if not spec_type:
                raise SpecNotFound(
                    f"设备 {entry.get('name')} 缺少 spec_type，请升级 mijiaAPI 或重新登录"
                )
            spec = self.spec(spec_type)
            handle = DeviceHandle(
                self.api(refresh=False), entry, spec, delay=self.cfg.action_delay
            )
            self._handles[did] = handle
            return handle

    def spec(self, spec_type: str) -> dict:
        with self._lock:
            if spec_type in self._specs:
                return self._specs[spec_type]
            spec = get_device_info(spec_type, cache_path=self.cfg.data_dir)
            self._specs[spec_type] = spec
            return spec

    def scenes(self, home_id: Optional[str] = None) -> list[dict]:
        with self._lock:
            return self.api().get_scenes_list(home_id)

    def run_scene(self, scene_id_or_name: str) -> dict[str, Any]:
        scenes = self.scenes()
        target = scene_id_or_name
        if target not in {s["scene_id"] for s in scenes}:
            found = [s for s in scenes if s.get("name") == target]
            if not found:
                raise ValueError(f"场景不存在: {scene_id_or_name}")
            if len(found) > 1:
                raise ValueError(f"存在多个名为 {target} 的场景，请使用 scene_id")
            target = found[0]["scene_id"]
        scene = next(s for s in scenes if s["scene_id"] == target)
        result = self.api().run_scene(target, str(scene["home_id"]))
        return {"scene_id": target, "name": scene.get("name"), "success": bool(result)}

    def consumables(self, home_id: Optional[str] = None) -> list[dict]:
        with self._lock:
            return self.api().get_consumable_items(home_id)

    def raw(self, method: str, payload: Union[dict, list]) -> Any:
        api = self.api()
        with self._lock:
            if method == "props_get":
                return api.get_devices_prop(payload)
            if method == "props_set":
                return api.set_devices_prop(payload)
            if method == "action":
                return api.run_action(payload)
            if method == "statistics":
                return api.get_statistics(payload)
        raise ValueError(f"未知的底层方法: {method}")

    # ------------------------------------------------------------ misc state
    @property
    def login_manager(self):
        return self._login_manager

    @login_manager.setter
    def login_manager(self, manager) -> None:
        self._login_manager = manager
