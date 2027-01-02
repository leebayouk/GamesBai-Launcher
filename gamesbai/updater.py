"""Built-in GitHub Releases auto-updater with web fallback, SHA-256 verification, and silent Inno Setup launch."""
import ctypes
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

from .artwork import validate_image_url
from .constants import APP_NAME, APP_VERSION, GITHUB_REPO
from .win32_api import build_clean_game_env, clean_win32_dll_search_dir, open_path_in_os

_GH_API_ETAG_CACHE = {}
_GH_API_ETAG_LOCK = threading.Lock()

SILENT_UPDATE_INSTALLER_FLAGS = (
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    "/SP-",
    "/CLOSEAPPLICATIONS",
    "/FORCECLOSEAPPLICATIONS",
)


def parse_semver(tag: str) -> tuple:
    """Parse version string like 'v5.4.1' or '5.4' into a 3-tuple of ints."""
    nums = [int(x) for x in re.findall(r"\d+", str(tag or ""))[:3]]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def is_newer_version(latest_tag: str, current_ver: str = APP_VERSION) -> bool:
    return parse_semver(latest_tag) > parse_semver(current_ver)


def _select_best_release_asset(assets: list) -> tuple:
    """Pick Setup.exe first, then any .exe, then Portable .zip from a list of (name, url) pairs."""
    for pred in (
        lambda n: n.lower().endswith(".exe") and "setup" in n.lower(),
        lambda n: n.lower().endswith(".exe"),
        lambda n: n.lower().endswith(".zip"),
    ):
        for aname, aurl in assets:
            if aname and aurl.startswith(("http://", "https://")) and pred(aname):
                return aname, aurl
    return "", ""


def _find_checksums_asset(assets: list) -> str:
    """Locate a SHA256SUMS.txt / checksums.txt release asset URL if published alongside the installer."""
    for aname, aurl in (assets or ()):
        low = (aname or "").strip().lower()
        if low in ("sha256sums.txt", "checksums.txt", "sha256.txt") and aurl.startswith(("http://", "https://")):
            return aurl
    return ""


def compute_file_sha256(file_path: Path) -> str:
    """Stream a file in 64 KB chunks and return its lowercase hex SHA-256 digest."""
    h = hashlib.sha256()
    with open(file_path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def parse_sha256sums_text(text: str) -> dict:
    """Parse standard `sha256sum` or PowerShell checksum manifest lines into {filename_lower: hex_digest}."""
    out = {}
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", s)
        if not m:
            continue
        digest = m.group(1).lower()
        fname = os.path.basename(m.group(2).strip().strip('"').replace("\\", "/")).lower()
        if fname:
            out[fname] = digest
    return out


def fetch_expected_sha256(checksums_url: str, asset_name: str, timeout: int = 10) -> str:
    """Download a SHA256SUMS.txt manifest and return the expected 64-hex digest for `asset_name` (or '')."""
    if not (checksums_url or "").strip() or not (asset_name or "").strip():
        return ""
    import urllib.request
    cleaned = validate_image_url(checksums_url)
    req = urllib.request.Request(cleaned, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(256 * 1024).decode("utf-8", errors="ignore")
    sums = parse_sha256sums_text(raw)
    return sums.get(os.path.basename(asset_name).lower(), "")


def format_release_notes_html(notes: str, accent_hex: str = "#a855f7") -> str:
    """Convert GitHub Release Markdown notes into clean, XSS-safe rich HTML showing added features."""
    raw = (notes or "").strip()
    if not raw:
        return "<p style='color:#9ea0b8;'>A new release of GamesBai Launcher is available on GitHub.</p>"
    trimmed = raw[:6000] + ("\n..." if len(raw) > 6000 else "")
    acc = accent_hex if re.match(r"^#[0-9a-fA-F]{6}$", accent_hex or "") else "#a855f7"

    def _inline_md(text: str) -> str:
        esc = html.escape(text)
        # Inline code `...`
        esc = re.sub(
            r"`([^`]+)`",
            r"<span style='background:#1d1b31; color:#f1f5f9; padding:1px 4px; font-family:Consolas;'>\1</span>",
            esc,
        )
        # Bold **...**
        esc = re.sub(r"\*\*([^*]+)\*\*", r"<b style='color:#ffffff;'>\1</b>", esc)
        # Markdown links [label](url) -> label (safe display)
        esc = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"<span style='color:#93c5fd;'>\1</span>", esc)
        return esc

    blocks = []
    for line in trimmed.splitlines():
        s = line.strip()
        if not s:
            continue
        if re.match(r"^#{1,3}\s+", s):
            hdr_txt = re.sub(r"^#{1,3}\s+", "", s)
            blocks.append(
                f"<div style='color:{acc}; font-size:13px; font-weight:800; margin-top:8px; margin-bottom:4px;'>"
                f"{_inline_md(hdr_txt)}</div>"
            )
        elif re.match(r"^[-*•]\s+", s):
            item_txt = re.sub(r"^[-*•]\s+", "", s)
            blocks.append(
                f"<div style='margin-left:6px; margin-bottom:4px; color:#e2e8f0; line-height:1.4;'>"
                f"<span style='color:{acc}; font-weight:800;'>●</span>&nbsp;&nbsp;{_inline_md(item_txt)}</div>"
            )
        else:
            blocks.append(
                f"<div style='margin-bottom:4px; color:#cbd5e1; line-height:1.4;'>{_inline_md(s)}</div>"
            )
    return "".join(blocks)


def _extract_web_release_notes(html_text: str) -> str:
    m = re.search(r'<div[^>]*class="[^"]*markdown-body[^"]*"[^>]*>(.*?)</div>', html_text or "", re.S | re.I)
    if not m:
        return ""
    body = m.group(1)
    body = re.sub(r"<h[1-6][^>]*>\s*", "\n### ", body, flags=re.I)
    body = re.sub(r"</h[1-6]>", "\n", body, flags=re.I)
    body = re.sub(r"<li[^>]*>\s*", "\n- ", body, flags=re.I)
    body = re.sub(r"<(br|p|/p|/li)[^>]*>", "\n", body, flags=re.I)
    body = re.sub(r"<strong[^>]*>(.*?)</strong>", r"**\1**", body, flags=re.I | re.S)
    body = re.sub(r"<code[^>]*>(.*?)</code>", r"`\1`", body, flags=re.I | re.S)
    body = re.sub(r"<[^>]+>", "", body)
    body = html.unescape(body)
    lines_clean = [ln.strip() for ln in body.splitlines() if ln.strip()]
    return "\n".join(lines_clean)[:4000]


def check_github_latest_release_web(
    repo: str = GITHUB_REPO,
    current_ver: str = APP_VERSION,
    web_url: str = "",
    timeout: int = 8,
) -> dict:
    """Rate-limit-free fallback using GitHub web /releases/latest redirect + /releases/expanded_assets/{tag}."""
    import urllib.error
    import urllib.request
    url = web_url.strip() if web_url else f"https://github.com/{repo}/releases/latest"
    headers = {
        "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {APP_NAME}/{current_ver}",
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            page_html = resp.read(512 * 1024).decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {
                "available": False,
                "current_version": current_ver,
                "latest_version": current_ver,
                "tag": f"v{current_ver}",
                "download_url": f"https://github.com/{repo}/releases",
                "release_url": f"https://github.com/{repo}/releases",
                "asset_name": "",
                "checksums_url": "",
                "notes": "No GitHub releases published yet.",
            }
        raise RuntimeError(f"GitHub web release check returned HTTP {exc.code}.")

    m_tag = re.search(r"/releases/tag/([^/?#]+)", final_url or "")
    if not m_tag:
        return {
            "available": False,
            "current_version": current_ver,
            "latest_version": current_ver,
            "tag": f"v{current_ver}",
            "download_url": final_url or f"https://github.com/{repo}/releases",
            "release_url": final_url or f"https://github.com/{repo}/releases",
            "asset_name": "",
            "checksums_url": "",
            "notes": "No GitHub releases published yet.",
        }

    tag = urllib.parse.unquote(m_tag.group(1)).strip()
    latest_ver = tag.lstrip("vV")
    parsed_u = urllib.parse.urlparse(final_url)
    origin = f"{parsed_u.scheme}://{parsed_u.netloc}" if parsed_u.scheme and parsed_u.netloc else "https://github.com"
    release_url = final_url

    # Discover release asset download links from expanded_assets fragment (no REST API rate limit)
    assets_pairs = []
    expanded_html = ""
    exp_path = re.sub(r"/releases/tag/[^/?#]+.*$", f"/releases/expanded_assets/{urllib.parse.quote(tag)}", parsed_u.path)
    if exp_path and exp_path != parsed_u.path:
        try:
            exp_req = urllib.request.Request(f"{origin}{exp_path}", headers=headers)
            with urllib.request.urlopen(exp_req, timeout=timeout) as eresp:
                expanded_html = eresp.read(256 * 1024).decode("utf-8", errors="ignore")
        except Exception:
            expanded_html = ""

    for html_chunk in (expanded_html, page_html):
        if not html_chunk:
            continue
        for href in re.findall(r'href="([^"]*/releases/download/[^"]+)"', html_chunk):
            full_href = href if href.startswith(("http://", "https://")) else f"{origin}{href}"
            fname = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(full_href).path))
            if fname:
                assets_pairs.append((fname, full_href))
        if assets_pairs:
            break

    asset_name, download_url = _select_best_release_asset(assets_pairs)
    checksums_url = _find_checksums_asset(assets_pairs)
    notes = _extract_web_release_notes(page_html) or f"Release {tag} is available on GitHub."

    return {
        "available": is_newer_version(tag, current_ver),
        "current_version": current_ver,
        "latest_version": latest_ver,
        "tag": tag,
        "download_url": download_url or release_url,
        "release_url": release_url,
        "asset_name": asset_name,
        "checksums_url": checksums_url,
        "notes": notes,
    }


def check_github_latest_release(
    repo: str = GITHUB_REPO,
    current_ver: str = APP_VERSION,
    api_url: str = "",
    web_url: str = "",
    timeout: int = 8,
) -> dict:
    """Query GitHub Releases API (with ETag caching) and seamlessly fall back to web redirect on 403/429 rate limits."""
    import urllib.error
    import urllib.request
    url = api_url.strip() if api_url else f"https://api.github.com/repos/{repo}/releases/latest"
    fallback_web_url = web_url.strip() if web_url else ("" if api_url.strip() else f"https://github.com/{repo}/releases/latest")

    headers = {
        "User-Agent": f"{APP_NAME}/{current_ver}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    with _GH_API_ETAG_LOCK:
        cached_entry = _GH_API_ETAG_CACHE.get(url)
    if cached_entry and cached_entry.get("etag"):
        headers["If-None-Match"] = cached_entry["etag"]

    req = urllib.request.Request(url, headers=headers)
    payload = None
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
            etag = (resp.headers.get("ETag") or "").strip()
            if etag and isinstance(payload, dict):
                with _GH_API_ETAG_LOCK:
                    _GH_API_ETAG_CACHE[url] = {"etag": etag, "payload": payload}
    except urllib.error.HTTPError as exc:
        if exc.code == 304 and cached_entry and isinstance(cached_entry.get("payload"), dict):
            payload = cached_entry["payload"]
        elif exc.code == 404:
            return {
                "available": False,
                "current_version": current_ver,
                "latest_version": current_ver,
                "tag": f"v{current_ver}",
                "download_url": f"https://github.com/{repo}/releases",
                "release_url": f"https://github.com/{repo}/releases",
                "asset_name": "",
                "checksums_url": "",
                "notes": "No GitHub releases published yet.",
            }
        elif exc.code in (403, 429):
            if fallback_web_url:
                return check_github_latest_release_web(
                    repo=repo, current_ver=current_ver, web_url=fallback_web_url, timeout=timeout
                )
            raise RuntimeError("GitHub API rate limit reached (60/hr). Try again in a few minutes.")
        else:
            raise RuntimeError(f"GitHub API returned HTTP {exc.code}.")

    if not isinstance(payload, dict) or not payload.get("tag_name"):
        raise RuntimeError("Invalid response from GitHub Releases API.")

    tag = str(payload.get("tag_name", "")).strip()
    latest_ver = tag.lstrip("vV")
    release_url = str(payload.get("html_url") or f"https://github.com/{repo}/releases/latest")
    notes = str(payload.get("body") or "").strip()
    assets = [
        (str(a.get("name") or ""), str(a.get("browser_download_url") or ""))
        for a in (payload.get("assets") or [])
    ]
    asset_name, download_url = _select_best_release_asset(assets)
    checksums_url = _find_checksums_asset(assets)

    return {
        "available": is_newer_version(tag, current_ver),
        "current_version": current_ver,
        "latest_version": latest_ver,
        "tag": tag,
        "download_url": download_url or release_url,
        "release_url": release_url,
        "asset_name": asset_name,
        "checksums_url": checksums_url,
        "notes": notes,
    }


def download_update_installer(
    url: str,
    asset_name: str = "GamesBaiLauncher_Setup.exe",
    dest_dir: Path = None,
    timeout: int = 45,
    on_progress=None,
    expected_sha256: str = "",
    checksums_url: str = "",
) -> str:
    """Download a GitHub release installer in 64 KB chunks with live progress callbacks, MZ check, and SHA-256 verification."""
    cleaned = validate_image_url(url)
    safe_name = re.sub(r"[^a-zA-Z0-9._\-]", "_", os.path.basename(asset_name or "GamesBaiLauncher_Setup.exe"))
    out_dir = Path(dest_dir) if dest_dir is not None else (Path(tempfile.gettempdir()) / f"{APP_NAME}_Updates")
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / safe_name

    want_sha = (expected_sha256 or "").strip().lower()
    if not want_sha and (checksums_url or "").strip():
        want_sha = fetch_expected_sha256(checksums_url, safe_name, timeout=min(15, int(timeout)))
    if want_sha and not re.fullmatch(r"[0-9a-f]{64}", want_sha):
        raise ValueError("Invalid expected SHA-256 checksum format.")

    import urllib.request
    max_bytes = 250 * 1024 * 1024
    req = urllib.request.Request(cleaned, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    tmp = dest.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
    written = 0
    magic = bytearray()
    hasher = hashlib.sha256()
    total_bytes = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as fh:
            cl_hdr = (resp.headers.get("Content-Length") or "").strip()
            total_bytes = int(cl_hdr) if cl_hdr.isdigit() else 0
            if total_bytes > max_bytes:
                raise ValueError("Downloaded installer exceeds 250 MB safety limit.")
            if callable(on_progress):
                try:
                    on_progress(0, total_bytes)
                except Exception:
                    pass
            last_emit = 0.0
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                if len(magic) < 2:
                    magic.extend(chunk[: 2 - len(magic)])
                hasher.update(chunk)
                written += len(chunk)
                if written > max_bytes:
                    raise ValueError("Downloaded installer exceeds 250 MB safety limit.")
                fh.write(chunk)
                now_t = time.monotonic()
                if callable(on_progress) and ((now_t - last_emit) >= 0.05 or (total_bytes > 0 and written >= total_bytes)):
                    last_emit = now_t
                    try:
                        on_progress(written, total_bytes)
                    except Exception:
                        pass

        if written < 64:
            raise ValueError("Downloaded file is unexpectedly empty.")
        if safe_name.lower().endswith(".exe") and bytes(magic[:2]) != b"MZ":
            raise ValueError("Downloaded file is not a valid Windows installer (.exe).")
        if want_sha:
            actual_sha = hasher.hexdigest().lower()
            if actual_sha != want_sha:
                raise ValueError(f"SHA-256 verification failed for {safe_name} (expected {want_sha[:12]}..., got {actual_sha[:12]}...).")
        if callable(on_progress):
            try:
                on_progress(written, total_bytes if total_bytes >= written else written)
            except Exception:
                pass
        os.replace(tmp, dest)
        return str(dest)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def build_silent_update_installer_cmd(installer_path: str) -> list:
    """Build zero-click Inno Setup silent install command line for seamless auto-updates."""
    cleaned = (str(installer_path or "")).strip().strip('"')
    if not cleaned or not cleaned.lower().endswith(".exe"):
        return []
    return [os.path.normpath(cleaned)] + list(SILENT_UPDATE_INSTALLER_FLAGS)


def launch_silent_update_installer(installer_path: str) -> bool:
    """Launch downloaded Setup.exe completely silently (zero clicks) and auto-relaunch GamesBai after install."""
    cleaned = (str(installer_path or "")).strip().strip('"')
    if not cleaned or not os.path.isfile(cleaned):
        return False
    norm_p = os.path.normpath(cleaned)
    if not norm_p.lower().endswith(".exe"):
        return open_path_in_os(norm_p)

    cmd = build_silent_update_installer_cmd(norm_p)
    work_dir = os.path.dirname(norm_p) or None
    if sys.platform != "win32":
        return False

    cflags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    try:
        with clean_win32_dll_search_dir():
            subprocess.Popen(cmd, cwd=work_dir, env=build_clean_game_env(), creationflags=cflags)
        return True
    except OSError as exc:
        # WinError 740: previous All-Users install requires UAC elevation — preserve silent flags via runas
        if getattr(exc, "winerror", None) == 740:
            params = " ".join(cmd[1:])
            s32 = ctypes.windll.shell32
            s32.ShellExecuteW.argtypes = [
                ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int,
            ]
            s32.ShellExecuteW.restype = ctypes.c_void_p
            with clean_win32_dll_search_dir():
                rc = s32.ShellExecuteW(None, "runas", norm_p, params, work_dir, 1)
            return int(rc or 0) > 32
        raise

