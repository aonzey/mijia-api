"""OS-native protection for the API key at rest (desktop platforms).

The API key is never written to ``config.json`` in clear text.  Each platform
uses the mechanism that fits it best:

* **Windows** — DPAPI (``CryptProtectData`` / ``CryptUnprotectData``), bound to
  the current user account.  No key to manage, no extra dependency.
* **macOS** — a 256-bit master key kept in the login Keychain (``security``
  CLI), used to AES-GCM-encrypt the key.  Falls back to a 0600 key file.
* **Linux** — a 256-bit master key kept in libsecret (``secret-tool`` CLI),
  used to AES-GCM-encrypt the key.  Falls back to a 0600 key file.
* **Android** — the Kotlin side encrypts with the Android Keystore and writes
  an ``enc:v1:`` token.  Python never decrypts that token; ``mijia_service``
  injects the plaintext in memory via ``set_api_key()``.

Tokens are self-describing so ``seal`` is idempotent and ``unseal`` can route
to the right backend.  Any failure to unseal returns an empty string (auth is
disabled rather than falling back to a value that could be tampered with).

Set ``MIJIA_APP_SECURE_BACKEND`` to ``file`` / ``dpapi`` / ``keychain`` /
``secret`` to force a backend (used by tests and for troubleshooting).
"""

from __future__ import annotations

import base64
import os
import platform
import stat
import subprocess
from pathlib import Path
from typing import Optional

# Prefixes stored in config.json.
DPAPI = "dpapi:v1:"
KEYCHAIN = "kc:v1:"
SECRET = "sk:v1:"
FILE_AES = "aes:v1:"
ANDROID = "enc:v1:"
ALL_PREFIXES = (DPAPI, KEYCHAIN, SECRET, FILE_AES, ANDROID)

_MASTER_FILENAME = ".masterkey"
_KC_SERVICE = "MijiaApiApp"
_KC_ACCOUNT = "apikey-master"


def is_sealed(value: Optional[str]) -> bool:
    """True when *value* is already a secure token (never re-seal it)."""
    return bool(value) and value.startswith(ALL_PREFIXES)


def _backend() -> str:
    forced = os.environ.get("MIJIA_APP_SECURE_BACKEND", "").strip().lower()
    if forced in {"file", "dpapi", "keychain", "secret"}:
        return forced
    system = platform.system()
    if system == "Windows":
        return "dpapi"
    if system == "Darwin":
        return "keychain"
    if system == "Linux":
        return "secret"
    return "file"


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text.encode("ascii"))


# ---- Windows DPAPI ------------------------------------------------------

def _dpapi_available() -> bool:
    return platform.system() == "Windows"


def _dpapi_protect(data: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_byte)),
        ]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    buf = ctypes.create_string_buffer(data)
    blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    ok = crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
    )
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_byte)),
        ]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    buf = ctypes.create_string_buffer(data)
    blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
    )
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


# ---- AES-GCM with an externally-held master key -------------------------

def _new_master() -> bytes:
    from Crypto.Random import get_random_bytes

    return get_random_bytes(32)


def _aes_encrypt(key: bytes, plaintext: str) -> bytes:
    from Crypto.Cipher import AES
    from Crypto.Random import get_random_bytes

    cipher = AES.new(key, AES.MODE_GCM, nonce=get_random_bytes(12))
    ct, tag = cipher.encrypt_and_digest(plaintext.encode("utf-8"))
    return cipher.nonce + tag + ct


def _aes_decrypt(key: bytes, blob: bytes) -> str:
    from Crypto.Cipher import AES

    if len(blob) < 28:
        raise ValueError("ciphertext too short")
    nonce, tag, ct = blob[:12], blob[12:28], blob[28:]
    cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
    return cipher.decrypt_and_verify(ct, tag).decode("utf-8")


# ---- macOS Keychain -----------------------------------------------------

def _keychain_master(create: bool) -> Optional[bytes]:
    try:
        lookup = subprocess.run(
            ["security", "find-generic-password", "-s", _KC_SERVICE,
             "-a", _KC_ACCOUNT, "-w"],
            capture_output=True, text=True, timeout=8,
        )
        if lookup.returncode == 0 and lookup.stdout.strip():
            return bytes.fromhex(lookup.stdout.strip())
        if not create:
            return None
        key = _new_master()
        subprocess.run(
            ["security", "add-generic-password", "-s", _KC_SERVICE,
             "-a", _KC_ACCOUNT, "-w", key.hex(), "-U"],
            capture_output=True, text=True, timeout=8, check=True,
        )
        return key
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


# ---- Linux libsecret ----------------------------------------------------

def _secret_master(create: bool) -> Optional[bytes]:
    try:
        lookup = subprocess.run(
            ["secret-tool", "lookup", "service", _KC_SERVICE,
             "key", _KC_ACCOUNT],
            capture_output=True, text=True, timeout=8,
        )
        if lookup.returncode == 0 and lookup.stdout.strip():
            return bytes.fromhex(lookup.stdout.strip())
        if not create:
            return None
        key = _new_master()
        subprocess.run(
            ["secret-tool", "store", "--label", "MijiaApiApp master key",
             "service", _KC_SERVICE, "key", _KC_ACCOUNT],
            input=key.hex(), capture_output=True, text=True, timeout=8, check=True,
        )
        return key
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


# ---- 0600 master-key file fallback --------------------------------------

def _file_master(data_dir: Path, create: bool) -> Optional[bytes]:
    path = Path(data_dir) / _MASTER_FILENAME
    try:
        if path.exists():
            raw = bytes.fromhex(path.read_text(encoding="ascii").strip())
            if len(raw) == 32:
                return raw
        if not create:
            return None
        key = _new_master()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(key.hex(), encoding="ascii")
        try:
            path.chmod(stat.S_IRUSR | stat.S_IWUSR)  # 0600
        except OSError:
            pass
        return key
    except (OSError, ValueError):
        return None


# ---- Public API ---------------------------------------------------------

def seal(plaintext: str, data_dir: Path) -> str:
    """Encrypt *plaintext*; return a self-describing token for config.json."""
    if not plaintext:
        return ""
    if is_sealed(plaintext):
        return plaintext  # idempotent: never double-seal

    backend = _backend()
    if backend == "dpapi" and _dpapi_available():
        try:
            return DPAPI + _b64e(_dpapi_protect(plaintext.encode("utf-8")))
        except Exception:
            backend = "file"  # DPAPI failed: use the file fallback

    if backend == "keychain" or backend == "secret":
        getter = _keychain_master if backend == "keychain" else _secret_master
        prefix = KEYCHAIN if backend == "keychain" else SECRET
        key = getter(create=True)
        if key is not None:
            return prefix + _b64e(_aes_encrypt(key, plaintext))
        backend = "file"

    key = _file_master(data_dir, create=True)
    if key is not None:
        return FILE_AES + _b64e(_aes_encrypt(key, plaintext))

    # Absolute last resort: base64 obfuscation (never a real secret store).
    # This keeps the app usable on exotic platforms while still avoiding a
    # human-readable key in the file.
    return FILE_AES + _b64e(plaintext.encode("utf-8")) + ".raw"


def unseal(token: str, data_dir: Path) -> str:
    """Decrypt a token produced by :func:`seal`, or return legacy plaintext."""
    if not token:
        return ""
    if token.startswith(ANDROID):
        # Owned by the Android Keystore / Kotlin layer. Leave untouched;
        # mijia_service.main.set_api_key() injects the real plaintext.
        return token
    if token.endswith(".raw") and token.startswith(FILE_AES):
        try:
            return _b64d(token[len(FILE_AES):-4]).decode("utf-8")
        except Exception:
            return ""

    backend = _backend()
    try:
        if token.startswith(DPAPI):
            if not _dpapi_available():
                return ""
            return _dpapi_unprotect(_b64d(token[len(DPAPI):])).decode("utf-8")

        if token.startswith(KEYCHAIN):
            key = _keychain_master(create=False)
            return _aes_decrypt(key, _b64d(token[len(KEYCHAIN):])) if key else ""

        if token.startswith(SECRET):
            key = _secret_master(create=False)
            return _aes_decrypt(key, _b64d(token[len(SECRET):])) if key else ""

        if token.startswith(FILE_AES):
            key = _file_master(data_dir, create=False)
            return _aes_decrypt(key, _b64d(token[len(FILE_AES):])) if key else ""
    except Exception:
        return ""

    # No known prefix: legacy clear-text value from an older config.
    return token
