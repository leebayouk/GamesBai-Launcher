"""Native zero-login storefront importers (Epic, GOG, Riot, Xbox, Ubisoft, EA, Battle.net) and Steam playtime sync."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from .constants import GACHA_LAUNCHER_PROFILES

from .constants import RIOT_PRODUCT_WATCH_MAP, winreg
from .win32_api import get_steam_path, norm_path_key


def _core():
    # Deferred import avoids circular initialization while preserving core helpers
    from . import core
    return core


def parse_epic_item_manifest(raw_text: str):
    """Parse a legacy Epic Games Launcher .item JSON manifest into a normalized dict (or None if non-game/DLC)."""
    try:
        obj = json.loads(raw_text or "{}")
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    if obj.get("bIsIncompleteInstall"):
        return None
    app_name = str(obj.get("AppName") or "").strip()
    main_app = str(obj.get("MainGameAppName") or "").strip()
    if main_app and app_name and main_app != app_name:
        return None  # Skip DLC / add-on manifest
    display_name = str(obj.get("DisplayName") or "").strip()
    install_loc = str(obj.get("InstallLocation") or "").strip()
    if not display_name or not install_loc or not app_name:
        return None
    cats = [str(c).lower() for c in (obj.get("AppCategories") or [])]
    if cats and not any("game" in c for c in cats):
        if any(c in ("engines", "plugins", "editors", "public/engines") for c in cats):
            return None
    if app_name.upper().startswith("UE_"):
        return None
    launch_rel = str(obj.get("LaunchExecutable") or "").strip()
    ns = str(obj.get("CatalogNamespace") or "").strip()
    cid = str(obj.get("CatalogItemId") or "").strip()
    if ns and cid:
        uri = f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app_name}?action=launch&silent=true"
    else:
        uri = f"com.epicgames.launcher://apps/{app_name}?action=launch&silent=true"
    return {
        "name": display_name,
        "install_dir": os.path.normpath(install_loc),
        "launch_executable": launch_rel,
        "app_name": app_name,
        "launch_uri": uri,
    }


def parse_epic_v2_installations_jsonl(raw_text: str) -> list:
    """Parse Epic Games Launcher v2 (com.epicgames.eglv2) installations.jsonl lines into normalized dicts."""
    items = []
    for line in (raw_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if obj.get("isIncomplete") or obj.get("bIsIncompleteInstall"):
            continue
        install_loc = str(
            obj.get("installLocation") or obj.get("InstallLocation") or obj.get("installPath") or ""
        ).strip()
        app_name = str(obj.get("appName") or obj.get("AppName") or obj.get("artifactId") or "").strip()
        display_name = str(obj.get("displayName") or obj.get("DisplayName") or obj.get("title") or "").strip()
        if not install_loc or not app_name:
            continue
        if not display_name:
            display_name = Path(install_loc).name
        if app_name.upper().startswith("UE_"):
            continue
        ns = str(obj.get("namespace") or obj.get("CatalogNamespace") or "").strip()
        cid = str(obj.get("catalogItemId") or obj.get("CatalogItemId") or "").strip()
        launch_rel = str(obj.get("launchExecutable") or obj.get("LaunchExecutable") or "").strip()
        if ns and cid:
            uri = f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app_name}?action=launch&silent=true"
        else:
            uri = f"com.epicgames.launcher://apps/{app_name}?action=launch&silent=true"
        items.append({
            "name": display_name,
            "install_dir": os.path.normpath(install_loc),
            "launch_executable": launch_rel,
            "app_name": app_name,
            "launch_uri": uri,
        })
    return items


def _discover_epic_manifest_paths() -> tuple:
    """Return (item_dirs, jsonl_files) discovered from Windows Registry and standard Epic paths."""
    item_dirs = []
    jsonl_files = []
    seen_d = set()
    seen_j = set()

    def _add_dir(p: Path):
        k = norm_path_key(str(p))
        if k and k not in seen_d and p.is_dir():
            seen_d.add(k)
            item_dirs.append(p)

    def _add_jsonl(p: Path):
        k = norm_path_key(str(p))
        if k and k not in seen_j and p.is_file():
            seen_j.add(k)
            jsonl_files.append(p)

    if winreg is not None:
        for hive, sub in (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Epic Games\EpicGamesLauncher"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Epic Games\EpicGamesLauncher"),
            (winreg.HKEY_CURRENT_USER, r"Software\Epic Games\EpicGamesLauncher"),
        ):
            try:
                with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ) as key:
                    val, _ = winreg.QueryValueEx(key, "AppDataPath")
                if val:
                    ap = Path(str(val).strip().strip('"'))
                    _add_dir(ap / "Manifests")
                    _add_jsonl(ap / "installations.jsonl")
            except OSError:
                pass

    p_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    _add_dir(p_data / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests")
    loc_app = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    _add_jsonl(loc_app / "com.epicgames.eglv2" / "installations.jsonl")
    return item_dirs, jsonl_files


def scan_epic_games(manifests_dir: Path = None, v2_jsonl_path: Path = None) -> list:
    """Scan installed Epic Games titles from legacy .item manifests and Epic Launcher v2 installations.jsonl."""
    raw_entries = []
    if manifests_dir is not None or v2_jsonl_path is not None:
        item_dirs = [Path(manifests_dir)] if (manifests_dir and Path(manifests_dir).is_dir()) else []
        jsonl_files = [Path(v2_jsonl_path)] if (v2_jsonl_path and Path(v2_jsonl_path).is_file()) else []
    else:
        item_dirs, jsonl_files = _discover_epic_manifest_paths()

    for mdir in item_dirs:
        try:
            for item_f in sorted(mdir.glob("*.item"), key=lambda p: p.name.lower()):
                try:
                    parsed = parse_epic_item_manifest(item_f.read_text(encoding="utf-8", errors="ignore"))
                    if parsed:
                        raw_entries.append(parsed)
                except OSError:
                    continue
        except OSError:
            continue

    for jf in jsonl_files:
        try:
            raw_entries.extend(parse_epic_v2_installations_jsonl(jf.read_text(encoding="utf-8", errors="ignore")))
        except OSError:
            continue

    records = []
    for ent in raw_entries:
        idir = ent["install_dir"]
        if not os.path.isdir(idir):
            continue
        exe_path = ""
        rel = ent.get("launch_executable", "")
        if rel:
            cand = Path(idir) / Path(rel.replace("\\", "/"))
            if cand.is_file():
                exe_path = os.path.normpath(str(cand))
        if not exe_path:
            exe_path = _core().find_main_exe(Path(idir))
        rec = _core().make_game_record(
            name=ent["name"],
            exe_path=exe_path,
            source="epic",
            install_dir=idir,
        )
        rec["launch_uri"] = ent["launch_uri"]
        if exe_path:
            rec["watch_exe"] = os.path.basename(exe_path)
        _core().enrich_new_game_record(rec)
        if not _core().is_duplicate_game(records, rec["exe_path"], launch_uri=rec["launch_uri"]):
            rec["_platform_tag"] = "Epic Games"
            records.append(rec)
    return records


def _read_gog_registry_entries() -> list:
    r"""Enumerate installed GOG games from HKLM\SOFTWARE\(WOW6432Node\)GOG.com\Games."""
    out = []
    if winreg is None:
        return out
    seen_ids = set()
    for sub in (r"SOFTWARE\WOW6432Node\GOG.com\Games", r"SOFTWARE\GOG.com\Games"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub, 0, winreg.KEY_READ) as root_k:
                idx = 0
                while True:
                    try:
                        gid_name = winreg.EnumKey(root_k, idx)
                        idx += 1
                    except OSError:
                        break
                    if gid_name in seen_ids:
                        continue
                    try:
                        with winreg.OpenKey(root_k, gid_name, 0, winreg.KEY_READ) as gk:
                            row = {"game_id": gid_name}
                            for kname in ("gameName", "path", "exe", "launchParam", "dependsOn"):
                                try:
                                    val, _ = winreg.QueryValueEx(gk, kname)
                                    row[kname] = str(val or "").strip()
                                except OSError:
                                    row[kname] = ""
                            seen_ids.add(gid_name)
                            out.append(row)
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def scan_gog_games(reg_entries: list = None) -> list:
    """Scan installed DRM-free GOG / GOG Galaxy games from Windows Registry."""
    entries = list(reg_entries) if reg_entries is not None else _read_gog_registry_entries()
    records = []
    for row in entries:
        if (row.get("dependsOn") or "").strip():
            continue  # Skip GOG DLC packages
        name = (row.get("gameName") or "").strip()
        idir = (row.get("path") or "").strip()
        exe_p = (row.get("exe") or "").strip()
        args = (row.get("launchParam") or "").strip()
        if idir and not os.path.isdir(idir):
            continue
        if exe_p and not os.path.isfile(exe_p):
            cand = Path(idir) / exe_p if idir else Path(exe_p)
            exe_p = str(cand) if cand.is_file() else ""
        if not exe_p and idir:
            exe_p = _core().find_main_exe(Path(idir))
        if not exe_p or not os.path.isfile(exe_p):
            continue
        rec = _core().make_game_record(
            name=name or _core().pretty_name_from_exe(exe_p),
            exe_path=exe_p,
            source="gog",
            install_dir=idir or os.path.dirname(exe_p),
        )
        if args:
            rec["launch_args"] = args
        _core().enrich_new_game_record(rec)
        if not _core().is_duplicate_game(records, rec["exe_path"]):
            rec["_platform_tag"] = "GOG"
            records.append(rec)
    return records


def scan_riot_games(programdata_dir: Path = None, riot_client_override: str = "") -> list:
    r"""Scan installed Riot Games titles from %PROGRAMDATA%\Riot Games\Metadata\*.product_settings.yaml."""
    pdir = Path(programdata_dir) if programdata_dir is not None else Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    meta_dir = pdir / "Riot Games" / "Metadata"
    if not meta_dir.is_dir():
        return []
    riot_exe = riot_client_override or _core().find_riot_client_exe(programdata_dir=pdir)
    if not riot_exe or not os.path.isfile(riot_exe):
        return []

    records = []
    try:
        subdirs = sorted(meta_dir.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []

    for sub in subdirs:
        if not sub.is_dir():
            continue
        yaml_file = sub / f"{sub.name}.product_settings.yaml"
        if not yaml_file.is_file():
            yamls = list(sub.glob("*.product_settings.yaml"))
            if not yamls:
                continue
            yaml_file = yamls[0]
        try:
            txt = yaml_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        m_path = re.search(r'product_install_full_path:\s*"?([^"\r\n]+)"?', txt)
        if not m_path:
            continue  # Uninstalled / leftover metadata folder
        install_dir = os.path.normpath(m_path.group(1).strip())
        if not os.path.isdir(install_dir):
            continue
        parts = sub.name.split(".", 1)
        prod = parts[0].strip().lower()
        patchline = parts[1].strip().lower() if len(parts) > 1 and parts[1].strip() else "live"
        if not prod or prod in ("riot_client", "riotclient"):
            continue
        nice_name, watch_exe = RIOT_PRODUCT_WATCH_MAP.get(prod, (prod.replace("_", " ").title(), ""))
        args = f"--launch-product={prod} --launch-patchline={patchline}"
        rec = _core().make_game_record(
            name=nice_name,
            exe_path=riot_exe,
            source="riot",
            install_dir=install_dir,
        )
        rec["launch_args"] = args
        rec["riot_product"] = prod
        if watch_exe:
            rec["watch_exe"] = watch_exe
        _core().enrich_new_game_record(rec, riot_client_override=riot_exe, programdata_dir=pdir)
        if not _core().is_duplicate_game(records, rec["exe_path"], launch_args=rec["launch_args"], riot_product=prod):
            rec["_platform_tag"] = "Riot Games"
            records.append(rec)
    return records


def parse_xbox_gaming_root(raw_bytes: bytes, drive_root: str) -> str:
    """Parse a Windows .GamingRoot marker file (RGBX header + UTF-16LE folder path) into an install root path."""
    if not raw_bytes or len(raw_bytes) < 10:
        return ""
    body = raw_bytes[8:] if raw_bytes.startswith(b"RGBX") else raw_bytes
    try:
        decoded = body.decode("utf-16-le", errors="ignore")
    except Exception:
        return ""
    cleaned = decoded.replace("\x00", "").strip().strip("\\/")
    if not cleaned:
        return ""
    return os.path.normpath(os.path.join(drive_root, cleaned))


def parse_xbox_game_manifest(xml_text: str) -> dict:
    """Extract display name, executable relative path, identity name, and app id from MicrosoftGame.config or AppxManifest.xml."""
    out = {"name": "", "executable": "", "identity_name": "", "app_id": ""}
    if not xml_text:
        return out
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out

    def _local(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    for elem in root.iter():
        ltag = _local(elem.tag)
        if ltag == "Identity":
            if not out["identity_name"]:
                out["identity_name"] = (elem.attrib.get("Name") or "").strip()
        elif ltag == "ShellVisuals":
            dn = (elem.attrib.get("DefaultDisplayName") or "").strip()
            if dn and not dn.lower().startswith("ms-resource:"):
                out["name"] = dn
        elif ltag == "DisplayName" and not out["name"]:
            dn = (elem.text or "").strip()
            if dn and not dn.lower().startswith("ms-resource:"):
                out["name"] = dn
        elif ltag == "Executable" and not out["executable"]:
            ex = (elem.attrib.get("Name") or "").strip()
            if ex:
                out["executable"] = ex
            aid = (elem.attrib.get("Id") or "").strip()
            if aid and not out["app_id"]:
                out["app_id"] = aid
        elif ltag == "Application":
            aid = (elem.attrib.get("Id") or "").strip()
            if aid and not out["app_id"]:
                out["app_id"] = aid
            ex = (elem.attrib.get("Executable") or "").strip()
            if ex and not out["executable"]:
                out["executable"] = ex
    return out


def _get_windows_appx_family_map() -> dict:
    """Query {IdentityName_lower: PackageFamilyName} once via PowerShell on Windows for Xbox shell:AppsFolder URIs."""
    if sys.platform != "win32":
        return {}
    try:
        out = subprocess.check_output(
            [
                "powershell", "-NoProfile", "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Get-AppxPackage | Select-Object Name,PackageFamilyName | ConvertTo-Json -Compress",
            ],
            encoding="utf-8",
            errors="ignore",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=6,
        ).strip()
        if not out:
            return {}
        rows = json.loads(out)
        if isinstance(rows, dict):
            rows = [rows]
        return {
            str(r.get("Name") or "").strip().lower(): str(r.get("PackageFamilyName") or "").strip()
            for r in rows
            if r.get("Name") and r.get("PackageFamilyName")
        }
    except Exception:
        return {}


def _discover_xbox_roots() -> list:
    roots = []
    seen = set()
    if sys.platform != "win32":
        return roots
    for drv_letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        drv = f"{drv_letter}:\\"
        if not os.path.isdir(drv):
            continue
        gr = Path(drv) / ".GamingRoot"
        if gr.is_file():
            try:
                parsed_root = parse_xbox_gaming_root(gr.read_bytes(), drv)
                if parsed_root and os.path.isdir(parsed_root):
                    k = norm_path_key(parsed_root)
                    if k not in seen:
                        seen.add(k)
                        roots.append(Path(parsed_root))
            except OSError:
                pass
        default_xb = Path(drv) / "XboxGames"
        if default_xb.is_dir():
            k = norm_path_key(str(default_xb))
            if k not in seen:
                seen.add(k)
                roots.append(default_xb)
    return roots


def scan_xbox_games(xbox_roots: list = None, appx_family_map: dict = None) -> list:
    """Scan installed Xbox / Microsoft Store PC games from .GamingRoot / XboxGames folders."""
    roots = [Path(r) for r in xbox_roots] if xbox_roots is not None else _discover_xbox_roots()
    if not roots:
        return []
    pfn_map = (
        {k.lower(): v for k, v in appx_family_map.items()}
        if appx_family_map is not None
        else _get_windows_appx_family_map()
    )
    records = []
    for root in roots:
        if not root.is_dir():
            continue
        try:
            game_dirs = sorted(root.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for gdir in game_dirs:
            if not gdir.is_dir():
                continue
            content_dir = gdir / "Content" if (gdir / "Content").is_dir() else gdir
            meta = {"name": "", "executable": "", "identity_name": "", "app_id": ""}
            for mf_name in ("MicrosoftGame.config", "AppxManifest.xml"):
                mf = content_dir / mf_name
                if mf.is_file():
                    try:
                        parsed = parse_xbox_game_manifest(mf.read_text(encoding="utf-8", errors="ignore"))
                        for k, v in parsed.items():
                            if v and not meta[k]:
                                meta[k] = v
                    except OSError:
                        pass
            if not meta["executable"] and not meta["identity_name"]:
                continue
            exe_path = ""
            if meta["executable"]:
                cand = content_dir / Path(meta["executable"].replace("\\", "/"))
                if cand.is_file():
                    exe_path = os.path.normpath(str(cand))
            if not exe_path:
                exe_path = _core().find_main_exe(content_dir)

            pfn = pfn_map.get(meta["identity_name"].lower(), "") if meta["identity_name"] else ""
            launch_uri = f"shell:AppsFolder\\{pfn}!{meta['app_id'] or 'App'}" if pfn else ""
            if not launch_uri and not exe_path:
                continue

            rec = _core().make_game_record(
                name=meta["name"] or gdir.name,
                exe_path=exe_path,
                source="xbox",
                install_dir=str(content_dir),
            )
            if launch_uri:
                rec["launch_uri"] = launch_uri
            if exe_path:
                rec["watch_exe"] = os.path.basename(exe_path)
            _core().enrich_new_game_record(rec)
            if not _core().is_duplicate_game(records, rec["exe_path"], launch_uri=rec["launch_uri"]):
                rec["_platform_tag"] = "Xbox"
                records.append(rec)
    return records


def _read_ubisoft_registry_entries() -> list:
    r"""Enumerate installed Ubisoft Connect games from HKLM\SOFTWARE\(WOW6432Node\)Ubisoft\Launcher\Installs."""
    out = []
    if winreg is None:
        return out
    seen_ids = set()
    for sub in (r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs", r"SOFTWARE\Ubisoft\Launcher\Installs"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub, 0, winreg.KEY_READ) as root_k:
                idx = 0
                while True:
                    try:
                        uid = winreg.EnumKey(root_k, idx)
                        idx += 1
                    except OSError:
                        break
                    if uid in seen_ids:
                        continue
                    try:
                        with winreg.OpenKey(root_k, uid, 0, winreg.KEY_READ) as gk:
                            idir, _ = winreg.QueryValueEx(gk, "InstallDir")
                        idir_s = str(idir or "").strip().strip('"')
                        if idir_s:
                            seen_ids.add(uid)
                            out.append({"install_id": uid, "install_dir": idir_s, "name": ""})
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def scan_ubisoft_games(reg_entries: list = None) -> list:
    """Scan installed Ubisoft Connect PC games from local Windows Registry entries (zero login)."""
    entries = list(reg_entries) if reg_entries is not None else _read_ubisoft_registry_entries()
    records = []
    for row in entries:
        uid = str(row.get("install_id") or "").strip()
        idir = os.path.normpath(str(row.get("install_dir") or "").strip().strip('"'))
        if not idir or not os.path.isdir(idir):
            continue
        exe_p = _core().find_main_exe(Path(idir))
        name = (row.get("name") or "").strip() or Path(idir).name
        if not name:
            continue
        rec = _core().make_game_record(name=name, exe_path=exe_p, source="ubisoft", install_dir=idir)
        if uid.isdigit():
            rec["launch_uri"] = f"uplay://launch/{uid}/0"
        if exe_p:
            rec["watch_exe"] = os.path.basename(exe_p)
        _core().enrich_new_game_record(rec)
        if not _core().is_duplicate_game(records, rec["exe_path"], launch_uri=rec["launch_uri"]):
            rec["_platform_tag"] = "Ubisoft"
            records.append(rec)
    return records


def _read_ea_registry_entries() -> list:
    r"""Enumerate installed EA App / Origin games from HKLM\SOFTWARE\(WOW6432Node\)EA Games & Uninstall keys."""
    out = []
    if winreg is None:
        return out
    seen_dirs = set()
    for sub in (r"SOFTWARE\WOW6432Node\EA Games", r"SOFTWARE\EA Games", r"SOFTWARE\WOW6432Node\Origin Games", r"SOFTWARE\Origin Games"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub, 0, winreg.KEY_READ) as root_k:
                idx = 0
                while True:
                    try:
                        gkey = winreg.EnumKey(root_k, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(root_k, gkey, 0, winreg.KEY_READ) as gk:
                            idir = ""
                            dname = gkey
                            for vname in ("Install Dir", "InstallLocation", "InstallDir"):
                                try:
                                    v, _ = winreg.QueryValueEx(gk, vname)
                                    if v:
                                        idir = str(v).strip().strip('"')
                                        break
                                except OSError:
                                    pass
                            try:
                                dn, _ = winreg.QueryValueEx(gk, "DisplayName")
                                if dn:
                                    dname = str(dn).strip()
                            except OSError:
                                pass
                            if idir:
                                dk = norm_path_key(idir)
                                if dk and dk not in seen_dirs:
                                    seen_dirs.add(dk)
                                    out.append({"name": dname, "install_dir": idir})
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def scan_ea_games(reg_entries: list = None) -> list:
    """Scan installed EA App / Origin games from local Windows Registry entries (zero login)."""
    entries = list(reg_entries) if reg_entries is not None else _read_ea_registry_entries()
    records = []
    for row in entries:
        idir = os.path.normpath(str(row.get("install_dir") or "").strip().strip('"'))
        if not idir or not os.path.isdir(idir):
            continue
        exe_p = _core().find_main_exe(Path(idir))
        if not exe_p or not os.path.isfile(exe_p):
            continue
        name = (row.get("name") or "").strip() or Path(idir).name
        if "ea app" in name.lower() or name.lower() == "origin":
            continue
        rec = _core().make_game_record(name=name, exe_path=exe_p, source="ea", install_dir=idir)
        rec["watch_exe"] = os.path.basename(exe_p)
        _core().enrich_new_game_record(rec)
        if not _core().is_duplicate_game(records, rec["exe_path"]):
            rec["_platform_tag"] = "EA App"
            records.append(rec)
    return records


def _read_battlenet_uninstall_entries() -> list:
    """Enumerate installed Battle.net / Blizzard games from Windows Uninstall Registry entries."""
    out = []
    if winreg is None:
        return out
    seen_dirs = set()
    for hive, sub in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    ):
        try:
            with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ) as root_k:
                idx = 0
                while True:
                    try:
                        kname = winreg.EnumKey(root_k, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(root_k, kname, 0, winreg.KEY_READ) as gk:
                            pub = ""
                            dname = ""
                            iloc = ""
                            unins = ""
                            for rn, attr in (("Publisher", "pub"), ("DisplayName", "dname"), ("InstallLocation", "iloc"), ("UninstallString", "unins")):
                                try:
                                    v, _ = winreg.QueryValueEx(gk, rn)
                                    val_s = str(v or "").strip()
                                    if attr == "pub": pub = val_s
                                    elif attr == "dname": dname = val_s
                                    elif attr == "iloc": iloc = val_s.strip('"')
                                    elif attr == "unins": unins = val_s
                                except OSError:
                                    pass
                            is_bnet = ("blizzard" in pub.lower()) or ("battle.net" in unins.lower() and "--uid=" in unins.lower())
                            if not is_bnet or not iloc or not dname or dname.lower() == "battle.net":
                                continue
                            uid_m = re.search(r"--uid=([a-zA-Z0-9_]+)", unins)
                            dk = norm_path_key(iloc)
                            if dk and dk not in seen_dirs:
                                seen_dirs.add(dk)
                                out.append({
                                    "name": dname,
                                    "install_dir": iloc,
                                    "product_code": uid_m.group(1) if uid_m else "",
                                })
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def scan_battlenet_games(uninstall_entries: list = None) -> list:
    """Scan installed Battle.net / Blizzard PC games from local Registry entries (zero login)."""
    entries = list(uninstall_entries) if uninstall_entries is not None else _read_battlenet_uninstall_entries()
    records = []
    for row in entries:
        idir = os.path.normpath(str(row.get("install_dir") or "").strip().strip('"'))
        if not idir or not os.path.isdir(idir):
            continue
        exe_p = _core().find_main_exe(Path(idir))
        if not exe_p or not os.path.isfile(exe_p):
            continue
        name = (row.get("name") or "").strip() or Path(idir).name
        if name.lower() == "battle.net":
            continue
        rec = _core().make_game_record(name=name, exe_path=exe_p, source="battlenet", install_dir=idir)
        pcode = str(row.get("product_code") or "").strip()
        if pcode:
            rec["launch_uri"] = f"battlenet://{pcode}"
        rec["watch_exe"] = os.path.basename(exe_p)
        _core().enrich_new_game_record(rec)
        if not _core().is_duplicate_game(records, rec["exe_path"], launch_uri=rec["launch_uri"]):
            rec["_platform_tag"] = "Battle.net"
            records.append(rec)
    return records


def scan_all_storefront_games(
    stores=("epic", "gog", "riot", "xbox", "ubisoft", "ea", "battlenet"),
    epic_manifests_dir: Path = None,
    epic_v2_jsonl: Path = None,
    gog_reg_entries: list = None,
    riot_programdata_dir: Path = None,
    riot_client_override: str = "",
    xbox_roots: list = None,
    xbox_appx_map: dict = None,
    ubisoft_reg_entries: list = None,
    ea_reg_entries: list = None,
    battlenet_entries: list = None,
) -> list:
    """Run all selected native zero-login storefront scanners and return a deduplicated list of game records."""
    wanted = {s.lower() for s in (stores or ())}
    combined = []

    def _extend_unique(items: list):
        for rec in items:
            if not _core().is_duplicate_game(
                combined,
                rec.get("exe_path", ""),
                rec.get("steam_appid"),
                launch_args=rec.get("launch_args", ""),
                launch_uri=rec.get("launch_uri", ""),
                riot_product=rec.get("riot_product", ""),
                gacha_profile=rec.get("gacha_profile", ""),
            ):
                combined.append(rec)

    tasks = []
    if "epic" in wanted:
        tasks.append(("epic", lambda: scan_epic_games(manifests_dir=epic_manifests_dir, v2_jsonl_path=epic_v2_jsonl)))
    if "gog" in wanted:
        tasks.append(("gog", lambda: scan_gog_games(reg_entries=gog_reg_entries)))
    if "riot" in wanted:
        tasks.append(("riot", lambda: scan_riot_games(programdata_dir=riot_programdata_dir, riot_client_override=riot_client_override)))
    if "xbox" in wanted:
        tasks.append(("xbox", lambda: scan_xbox_games(xbox_roots=xbox_roots, appx_family_map=xbox_appx_map)))
    if "ubisoft" in wanted:
        tasks.append(("ubisoft", lambda: scan_ubisoft_games(reg_entries=ubisoft_reg_entries)))
    if "ea" in wanted:
        tasks.append(("ea", lambda: scan_ea_games(reg_entries=ea_reg_entries)))
    if "battlenet" in wanted:
        tasks.append(("battlenet", lambda: scan_battlenet_games(uninstall_entries=battlenet_entries)))

    if len(tasks) <= 1:
        for _name, fn in tasks:
            try:
                _extend_unique(fn())
            except Exception:
                continue
    else:
        results = {}
        with ThreadPoolExecutor(max_workers=min(4, len(tasks)), thread_name_prefix="gb_store") as pool:
            futs = {name: pool.submit(fn) for name, fn in tasks}
            for name, _fn in tasks:
                try:
                    results[name] = futs[name].result()
                except Exception:
                    results[name] = []
        for name, _fn in tasks:
            _extend_unique(results.get(name) or ())
    return combined


def compute_store_manifest_fingerprint(
    steam_dir: Path = None,
    epic_manifests_dir: Path = None,
    epic_v2_jsonl: Path = None,
) -> str:
    """Fast low-overhead mtime+filename fingerprint across Steam ACFs and Epic manifests for startup sync."""
    core_m = _core()
    entries = []
    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if sdir is not None and Path(sdir).exists():
        for lib in core_m.parse_steam_libraries(Path(sdir)):
            sapps = Path(lib) / "steamapps"
            if not sapps.is_dir():
                continue
            try:
                with os.scandir(sapps) as it:
                    for ent in it:
                        nl = ent.name.lower()
                        if nl.startswith("appmanifest_") and nl.endswith(".acf"):
                            try:
                                st = ent.stat()
                                entries.append(f"s:{nl}:{int(st.st_mtime_ns)}:{int(st.st_size)}")
                            except OSError:
                                continue
            except OSError:
                continue

    if epic_manifests_dir is not None or epic_v2_jsonl is not None:
        mdirs = [Path(epic_manifests_dir)] if (epic_manifests_dir and Path(epic_manifests_dir).is_dir()) else []
        v2ps = [Path(epic_v2_jsonl)] if (epic_v2_jsonl and Path(epic_v2_jsonl).is_file()) else []
    else:
        mdirs, v2ps = _discover_epic_manifest_paths()

    for mdir in mdirs:
        if mdir is not None and Path(mdir).is_dir():
            try:
                with os.scandir(mdir) as it:
                    for ent in it:
                        nl = ent.name.lower()
                        if nl.endswith(".item"):
                            try:
                                st = ent.stat()
                                entries.append(f"e:{nl}:{int(st.st_mtime_ns)}:{int(st.st_size)}")
                            except OSError:
                                continue
            except OSError:
                pass
    for v2p in v2ps:
        if v2p is not None and Path(v2p).is_file():
            try:
                st = Path(v2p).stat()
                entries.append(f"ev2:{v2p.name.lower()}:{int(st.st_mtime_ns)}:{int(st.st_size)}")
            except OSError:
                pass

    entries.sort()
    return hashlib.sha1("\n".join(entries).encode("utf-8")).hexdigest()


def get_store_watch_dirs(steam_dir: Path = None, epic_manifests_dir: Path = None) -> list:
    """Return existing Steam steamapps and Epic Manifests directories suitable for QFileSystemWatcher."""
    core_m = _core()
    dirs = []
    seen = set()

    def _add(p: Path):
        if p and p.is_dir():
            k = norm_path_key(str(p))
            if k and k not in seen:
                seen.add(k)
                dirs.append(str(p))

    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if sdir is not None and Path(sdir).exists():
        for lib in core_m.parse_steam_libraries(Path(sdir)):
            _add(Path(lib) / "steamapps")
    if epic_manifests_dir is not None:
        _add(Path(epic_manifests_dir))
    else:
        item_dirs, jsonl_files = _discover_epic_manifest_paths()
        for d in item_dirs:
            _add(d)
        for jf in jsonl_files:
            _add(jf.parent)
    return dirs


def sync_installed_store_games(
    existing_games: list,
    dismissed_keys: set = None,
    steam_dir: Path = None,
    epic_manifests_dir: Path = None,
    epic_v2_jsonl: Path = None,
) -> dict:
    """Scan Steam + Epic manifests and return newly installed game records and uninstalled tracked game IDs."""
    core_m = _core()
    dismissed = set(dismissed_keys or ())
    discovered = []
    installed_steam_ids = set()
    installed_epic_uris = set()

    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if sdir is not None and Path(sdir).exists():
        playtimes = read_steam_local_playtimes(Path(sdir))
        for lib in core_m.parse_steam_libraries(Path(sdir)):
            sapps = Path(lib) / "steamapps"
            if not sapps.is_dir():
                continue
            for acf in sapps.glob("appmanifest_*.acf"):
                try:
                    parsed = core_m.parse_steam_acf(acf.read_text(encoding="utf-8", errors="ignore"))
                except OSError:
                    continue
                if not parsed:
                    continue
                appid, name, installdir = parsed
                installed_steam_ids.add(str(appid))
                install_path = (sapps / "common" / installdir) if installdir else None
                known_exe, _ = core_m.resolve_known_steam_exe(appid, str(install_path) if install_path else "")
                exe_path = known_exe or (core_m.find_main_exe(install_path) if (install_path and install_path.exists()) else "")
                rec = core_m.make_game_record(
                    name=name,
                    exe_path=exe_path,
                    source="steam",
                    steam_appid=appid,
                    install_dir=str(install_path) if install_path else "",
                    cover_path=core_m.find_local_steam_cover(appid, steam_dir=Path(sdir)),
                )
                core_m.enrich_new_game_record(rec, steam_dir=Path(sdir))
                discovered.append(rec)
        apply_steam_playtime_map(discovered, playtimes)

    epic_recs = scan_epic_games(manifests_dir=epic_manifests_dir, v2_jsonl_path=epic_v2_jsonl)
    for rec in epic_recs:
        uri = (rec.get("launch_uri") or "").strip().lower()
        if uri:
            installed_epic_uris.add(uri)
        discovered.append(rec)

    new_records = []
    probe_list = list(existing_games or ())
    for rec in discovered:
        dkey = core_m.make_desktop_game_key(rec)
        if dkey and dkey in dismissed:
            continue
        if not core_m.is_duplicate_game(
            probe_list,
            rec.get("exe_path", ""),
            rec.get("steam_appid"),
            launch_args=rec.get("launch_args", ""),
            launch_uri=rec.get("launch_uri", ""),
            riot_product=rec.get("riot_product", ""),
            gacha_profile=rec.get("gacha_profile", ""),
        ):
            probe_list.append(rec)
            new_records.append(rec)

    uninstalled_ids = []
    steam_scanned = bool(sdir is not None and Path(sdir).exists())
    epic_scanned = bool(
        (epic_manifests_dir is not None and Path(epic_manifests_dir).is_dir())
        or (epic_v2_jsonl is not None and Path(epic_v2_jsonl).is_file())
        or bool(installed_epic_uris)
    )
    for g in (existing_games or ()):
        if g.get("hidden"):
            continue
        src = (g.get("source") or "").lower()
        if src == "steam" and steam_scanned and g.get("steam_appid"):
            if str(g["steam_appid"]) not in installed_steam_ids:
                uninstalled_ids.append(g["id"])
        elif src == "epic" and epic_scanned:
            uri = (g.get("launch_uri") or "").strip().lower()
            if uri and uri not in installed_epic_uris:
                uninstalled_ids.append(g["id"])
            elif not uri and core_m.is_game_missing(g):
                uninstalled_ids.append(g["id"])

    fp = compute_store_manifest_fingerprint(
        steam_dir=steam_dir,
        epic_manifests_dir=epic_manifests_dir,
        epic_v2_jsonl=epic_v2_jsonl,
    )
    return {
        "new_records": new_records,
        "uninstalled_ids": uninstalled_ids,
        "fingerprint": fp,
    }


def parse_steam_localconfig_playtime(vdf_text: str) -> dict:
    """Parse Steam userdata/<id>/config/localconfig.vdf to extract {appid: {'playtime_sec', 'last_played'}}."""
    if not vdf_text:
        return {}
    tokens = re.findall(r'"([^"]*)"|(\{)|(\})', vdf_text)
    stack = []
    pending_key = None
    out = {}
    apps_depth = None
    cur_appid = ""
    cur_pt_sec = 0
    cur_last = 0

    for qstr, lbrace, rbrace in tokens:
        if lbrace:
            blk_name = (pending_key or "").strip()
            stack.append(blk_name)
            depth = len(stack)
            if apps_depth is None and blk_name.lower() == "apps":
                # Guard: localconfig.vdf nests Software -> Valve -> Steam -> apps
                if any(s.lower() == "steam" for s in stack[:-1]):
                    apps_depth = depth
            elif apps_depth is not None and depth == apps_depth + 1 and blk_name.isdigit():
                cur_appid = blk_name
                cur_pt_sec = 0
                cur_last = 0
            pending_key = None
        elif rbrace:
            depth = len(stack)
            if apps_depth is not None and depth == apps_depth + 1 and cur_appid:
                if cur_pt_sec > 0 or cur_last > 0:
                    prev = out.get(cur_appid)
                    if prev is None:
                        out[cur_appid] = {"playtime_sec": cur_pt_sec, "last_played": cur_last}
                    else:
                        prev["playtime_sec"] = max(prev["playtime_sec"], cur_pt_sec)
                        prev["last_played"] = max(prev["last_played"], cur_last)
                cur_appid = ""
                cur_pt_sec = 0
                cur_last = 0
            elif apps_depth is not None and depth == apps_depth:
                apps_depth = None
            if stack:
                stack.pop()
            pending_key = None
        else:
            if apps_depth is not None and len(stack) == apps_depth + 1 and cur_appid:
                if pending_key is None:
                    pending_key = qstr
                else:
                    kl = pending_key.lower()
                    val_s = qstr.strip()
                    if kl == "playtime" and val_s.isdigit():
                        cur_pt_sec = max(cur_pt_sec, int(val_s) * 60)
                    elif kl == "lastplayed" and val_s.isdigit():
                        cur_last = max(cur_last, int(val_s))
                    pending_key = None
            else:
                pending_key = qstr
    return out


def read_steam_local_playtimes(steam_dir: Path = None) -> dict:
    """Read and merge Steam historical playtime from all local userdata/*/config/localconfig.vdf files."""
    sdir = steam_dir if steam_dir is not None else get_steam_path()
    if not sdir:
        return {}
    udir = Path(sdir) / "userdata"
    if not udir.is_dir():
        return {}
    merged = {}
    try:
        for cfg in udir.glob("*/config/localconfig.vdf"):
            try:
                parsed = parse_steam_localconfig_playtime(cfg.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
            for appid, info in parsed.items():
                prev = merged.get(appid)
                if prev is None:
                    merged[appid] = dict(info)
                else:
                    prev["playtime_sec"] = max(prev["playtime_sec"], info["playtime_sec"])
                    prev["last_played"] = max(prev["last_played"], info["last_played"])
    except OSError:
        pass
    return merged


def apply_steam_playtime_map(games: list, playtime_map: dict) -> int:
    """Apply Steam historical playtime & last_played to matching Steam games without lowering local values."""
    if not games or not playtime_map:
        return 0
    updated = 0
    for g in games:
        sid = str(g.get("steam_appid") or "").strip()
        if not sid or sid not in playtime_map:
            continue
        info = playtime_map[sid]
        changed = False
        st_sec = int(info.get("playtime_sec") or 0)
        if st_sec > int(g.get("playtime_sec") or 0):
            g["playtime_sec"] = st_sec
            changed = True
        st_lp = int(info.get("last_played") or 0)
        if st_lp > int(g.get("last_played") or 0):
            g["last_played"] = st_lp
            changed = True
        if changed:
            updated += 1
    return updated


def _find_case_insensitive_file(directory: Path, lower_names: tuple) -> str:
    """Find a file matching any lowercase name in `lower_names` case-insensitively."""
    if not directory.is_dir():
        return ""
    try:
        entries = {p.name.lower(): p for p in directory.iterdir() if p.is_file()}
    except OSError:
        return ""
    for lname in lower_names:
        hit = entries.get(lname)
        if hit is not None:
            return os.path.normpath(str(hit))
    return ""


def detect_gacha_profile(exe_path: str = "", game_name: str = "", install_dir: str = "") -> str:
    """Identify a known gacha game profile (Silver Palace, Wuthering Waves, Arknights: Endfield, HoYoPlay titles).
    Requires path/name keyword confirmation for generic binaries like launcher.exe or Client-Win64-Shipping.exe
    to guarantee zero false positives on unrelated UE4/UE5 titles.
    """
    exe_s = str(exe_path or "").replace("\\", "/")
    base = os.path.basename(exe_s).lower()
    ctx = f"{exe_s} {install_dir or ''} {game_name or ''}".replace("\\", "/").lower()
    for pkey, cfg in GACHA_LAUNCHER_PROFILES.items():
        if base in cfg.get("unique_launcher_exes", ()):
            return pkey
        unique_g = cfg.get("unique_game_exes")
        if unique_g is None:
            unique_g = tuple(e for e in cfg.get("game_exes", ()) if e != "client-win64-shipping.exe")
        if base in unique_g:
            return pkey
    for pkey, cfg in GACHA_LAUNCHER_PROFILES.items():
        kws = cfg.get("path_keywords", ())
        if not any(kw in ctx for kw in kws):
            continue
        if base in cfg.get("game_exes", ()) or base in cfg.get("launcher_exes", ()):
            return pkey
    return ""


def find_gacha_install_dir(profile_key: str, hint_exe_path: str = "", install_dir: str = "") -> str:
    """Resolve the game's root installation directory for a gacha profile."""
    cfg = GACHA_LAUNCHER_PROFILES.get(profile_key)
    if not cfg:
        return ""
    if hint_exe_path:
        try:
            p = Path(os.path.abspath(hint_exe_path))
            for par in (p.parent, *p.parents[:5]):
                for rel in cfg.get("shipping_rel_paths", ()):
                    if (par / Path(rel)).is_file():
                        return str(par)
                if _find_case_insensitive_file(par, cfg.get("launcher_exes", ())):
                    return str(par)
            return str(p.parent)
        except Exception:
            pass
    if install_dir and os.path.isdir(install_dir):
        return os.path.normpath(install_dir)
    return ""


def find_gacha_shipping_exe(profile_key: str, install_dir: str = "", hint_exe_path: str = "") -> str:
    """Locate the true game rendering/shipping executable for GPU rules and crisp icon extraction."""
    cfg = GACHA_LAUNCHER_PROFILES.get(profile_key)
    if not cfg:
        return ""
    game_exes = set(cfg.get("game_exes", ()))
    watch_low = (cfg.get("watch_exe") or "").strip().lower()
    hint_is_game = False
    if hint_exe_path and os.path.isfile(hint_exe_path):
        h_base = os.path.basename(hint_exe_path.replace("\\", "/")).lower()
        if watch_low and h_base == watch_low:
            return os.path.normpath(hint_exe_path)
        hint_is_game = h_base in game_exes
    roots = []
    if install_dir and os.path.isdir(install_dir):
        roots.append(Path(install_dir))
    if hint_exe_path:
        try:
            hp = Path(os.path.abspath(hint_exe_path)).parent
            roots.extend([hp, *hp.parents[:4]])
        except Exception:
            pass
    seen = set()
    for root in roots:
        rk = norm_path_key(str(root))
        if not rk or rk in seen:
            continue
        seen.add(rk)
        for rel in cfg.get("shipping_rel_paths", ()):
            cand = root / Path(rel)
            if cand.is_file():
                return os.path.normpath(str(cand))
    if hint_is_game:
        return os.path.normpath(hint_exe_path)
    return ""


def _scan_versioned_launcher_in_dir(root: Path, launcher_names: tuple) -> str:
    """Check root and versioned subdirectories (e.g. 1.2.8.2345/) for an official gacha launcher executable."""
    if not root.is_dir():
        return ""
    direct = _find_case_insensitive_file(root, launcher_names)
    if direct:
        return direct
    try:
        subdirs = [d for d in root.iterdir() if d.is_dir() and re.match(r"^\d+\.\d+", d.name)]
    except OSError:
        subdirs = []
    def _ver_key(d: Path):
        return tuple(int(x) for x in re.findall(r"\d+", d.name))
    for sub in sorted(subdirs, key=_ver_key, reverse=True):
        found = _find_case_insensitive_file(sub, launcher_names)
        if found:
            return found
    return ""


def find_gacha_launcher_exe(
    profile_key: str,
    hint_exe_path: str = "",
    install_dir: str = "",
    extra_search_roots: list = None,
) -> str:
    """Locate the official launcher executable for a gacha game (Silver Palace, Wuthering Waves, Endfield, HoYoPlay)."""
    cfg = GACHA_LAUNCHER_PROFILES.get(profile_key)
    if not cfg:
        return ""
    launcher_names = cfg.get("launcher_exes", ())
    subfolders = cfg.get("launcher_subfolders", ())

    if hint_exe_path and os.path.isfile(hint_exe_path):
        if os.path.basename(hint_exe_path.replace("\\", "/")).lower() in launcher_names:
            return os.path.normpath(hint_exe_path)

    search_dirs = []
    seen = set()

    def _push_dir(d: Path):
        try:
            s = os.path.normpath(str(d))
            k = norm_path_key(s)
            if k and k not in seen:
                seen.add(k)
                search_dirs.append(Path(s))
        except Exception:
            pass

    if hint_exe_path:
        try:
            cur = Path(os.path.abspath(hint_exe_path)).parent
            for _ in range(6):
                _push_dir(cur)
                for sf in subfolders:
                    _push_dir(cur / sf)
                if cur.parent == cur:
                    break
                cur = cur.parent
        except Exception:
            pass

    if install_dir:
        try:
            cur = Path(os.path.abspath(install_dir))
            for _ in range(4):
                _push_dir(cur)
                for sf in subfolders:
                    _push_dir(cur / sf)
                if cur.parent == cur:
                    break
                cur = cur.parent
        except Exception:
            pass

    for root in (extra_search_roots or ()):
        r = Path(root)
        _push_dir(r)
        for sf in subfolders:
            _push_dir(r / sf)

    if extra_search_roots is None and sys.platform == "win32":
        for drv in ("C:", "D:", "E:", "F:", "G:"):
            for rel_root in cfg.get("common_roots", ()):
                _push_dir(Path(f"{drv}\\{rel_root}"))

    unique_launchers = tuple(cfg.get("unique_launcher_exes", ()))
    generic_launchers = tuple(n for n in launcher_names if n not in unique_launchers)
    trusted_kws = tuple(k.lower() for k in cfg.get("path_keywords", ())) + tuple(
        sf.lower() for sf in subfolders
    )
    explicit_keys = {norm_path_key(os.path.normpath(str(r))) for r in (extra_search_roots or ())}

    def _dir_allows_generic(d: Path) -> bool:
        dk = norm_path_key(str(d))
        if dk in explicit_keys:
            return True
        if any(kw and kw in dk for kw in trusted_kws):
            return True
        return False

    for d in search_dirs:
        if unique_launchers:
            hit_u = _scan_versioned_launcher_in_dir(d, unique_launchers)
            if hit_u:
                return hit_u
        if generic_launchers and _dir_allows_generic(d):
            hit_g = _scan_versioned_launcher_in_dir(d, generic_launchers)
            if hit_g:
                return hit_g
    return ""


def configure_gacha_launcher_record(
    rec: dict,
    launcher_override: str = "",
    extra_search_roots: list = None,
) -> bool:
    """Detect gacha games (Silver Palace, Wuthering Waves, Arknights: Endfield, HoYoPlay titles),
    redirect launch to their official launcher when installed, preserve their real game icon and
    install folder, and configure watch_exe to track the true game binary.
    Returns True if the record was recognized and configured.
    """
    if not isinstance(rec, dict):
        return False
    if (rec.get("source") or "").strip().lower() in ("steam", "epic", "xbox"):
        return False
    exe_p = (rec.get("exe_path") or "").strip()
    idir = (rec.get("install_dir") or "").strip()
    pkey = (rec.get("gacha_profile") or "").strip().lower() or detect_gacha_profile(
        exe_p, game_name=rec.get("name", ""), install_dir=idir
    )
    if pkey not in GACHA_LAUNCHER_PROFILES:
        return False
    cfg = GACHA_LAUNCHER_PROFILES[pkey]

    orig_exe = exe_p
    root_dir = find_gacha_install_dir(pkey, orig_exe, install_dir=idir)
    if root_dir:
        rec["install_dir"] = root_dir
    ship_exe = find_gacha_shipping_exe(pkey, install_dir=root_dir or idir, hint_exe_path=orig_exe)

    if not rec.get("icon_path") or not os.path.isfile(rec["icon_path"]):
        icon_cands = []
        if ship_exe:
            icon_cands.append(ship_exe)
        if orig_exe and os.path.isfile(orig_exe):
            icon_cands.append(orig_exe)
        for ic in icon_cands:
            if os.path.isfile(ic):
                rec["icon_path"] = os.path.normpath(ic)
                break

    low_name = (rec.get("name") or "").strip().lower()
    if low_name in cfg.get("raw_names", ()):
        rec["name"] = cfg["display_name"]
        rec["_search_key"] = cfg["display_name"].lower()

    launcher_exe = launcher_override or find_gacha_launcher_exe(
        pkey, hint_exe_path=orig_exe, install_dir=root_dir or idir, extra_search_roots=extra_search_roots
    )
    if launcher_exe and os.path.isfile(launcher_exe):
        rec["exe_path"] = os.path.normpath(launcher_exe)

    rec["gacha_profile"] = pkey
    if not (rec.get("watch_exe") or "").strip():
        rec["watch_exe"] = cfg["watch_exe"]
    return True

def detect_riot_product_from_args(launch_args: str) -> str:
    m = re.search(r'--launch-product(?:=|\s+)"?([a-zA-Z0-9_\-]+)"?', launch_args or "", flags=re.I)
    return m.group(1).strip().lower() if m else ""


def detect_riot_product_from_name(name: str) -> str:
    """Infer a Riot product key from a Desktop shortcut name when launch args are omitted."""
    low = re.sub(r"\s+", " ", (name or "").strip().lower())
    if low in ("valorant", "valorant live"):
        return "valorant"
    if low in ("league of legends", "lol"):
        return "league_of_legends"
    if low == "legends of runeterra":
        return "bacon"
    if low == "2xko":
        return "lion"
    return ""
