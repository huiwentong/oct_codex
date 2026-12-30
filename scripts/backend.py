"""Local installation and the OCT gateway protocol. No Qt or OpenAI dependency."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile

import requests

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
ARCHIVE = ROOT / "installer" / "Codex-Win64.zip"
SHARED_ARCHIVE = Path("Z:/pipeline_log/resource/codex_install/Codex-Win64.zip")
DEFAULT = "TokenSwitch/gpt-6.3-astra"
ENDPOINT = "http://192.168.16.66/v1/models"
EFFORTS = ("low", "medium", "high")
MODEL = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./:+@-]*")
REQUIRED = ("app/ChatGPT.exe", "app/resources/codex.exe", "app/resources/app.asar", "app/resources/rg.exe",
            "runtime/dependencies/native/git/cmd/git.exe", "runtime/dependencies/python/python.exe",
            "runtime/dependencies/node/bin/node.exe", "runtime/dependencies/native/powershell/pwsh.exe")


class LaunchError(Exception):
    pass


def local_path(path):
    p = Path(path)
    if not p.is_absolute() or ".." in p.parts or p.drive.upper() in ("I:", "W:") or len(p.drive) != 2:
        raise LaunchError("目标必须是本地固定盘，禁止写入网络路径、I 盘和 W 盘。")
    if ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) != 3:
        raise LaunchError("无法确认目标为本地固定盘。")
    for item in [*reversed(p.parents), p]:
        try:
            if item.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise LaunchError("安装或配置目录存在链接，请选择本地真实路径。")
        except FileNotFoundError:
            break
    return p


def ps(script, args=(), payload=None, timeout=60, home=None):
    system = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0"
    env = os.environ.copy()
    env.pop("OCT_CODEX_API_KEY", None)
    if home:
        env["CODEX_HOME"] = home
    env["PSMODULEPATH"] = str(system / "Modules")
    proc = subprocess.run(
        [str(system / "powershell.exe"), "-NoLogo", "-NoProfile", "-NonInteractive",
         "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
        input=json.dumps(payload).encode("ascii") if payload is not None else b"",
        env=env, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout)
    if proc.returncode:
        # Never pass PowerShell source, credential values or remote error bodies to logs.
        for line in proc.stdout.decode("utf-8", "replace").splitlines():
            if line.startswith("OCT_ERROR "):
                raise LaunchError(line[10:])
        raise LaunchError(f"{Path(script).stem} 执行失败，请检查本机目录、权限及配置。")
    # InstallMD uses the Windows console code page. Only the two query scripts return UTF-8 data.
    if script.name == "InstallMD.ps1" or script.name == "Gateway.ps1":
        return ""
    return proc.stdout.decode("utf-8-sig").strip()


def release_id():
    checksum = ARCHIVE.with_suffix(".zip.sha256")
    try:
        value = checksum.read_text("ascii").strip().lower()
    except (OSError, UnicodeError) as exc:
        raise LaunchError(f"无法读取离线版本校验文件：{checksum}") from exc
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise LaunchError("离线版本 SHA-256 格式无效。")
    return value


def current(dest, expected):
    try:
        stamp = json.loads(local_path(dest / "version.json").read_text("utf8"))
        if stamp["archive"] != expected:
            return False
        for name in REQUIRED:
            digest = hashlib.sha256()
            with local_path(dest / name).open("rb") as handle:
                while chunk := handle.read(4 << 20):
                    digest.update(chunk)
            if digest.hexdigest() != stamp["files"][name]:
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def activate(stage, dest, expected):
    if release_id() != expected:
        raise LaunchError("安装期间发行版本已变化，请重试。")
    previous = local_path(dest.with_name(dest.name + ".previous"))
    had_old = dest.exists()
    if had_old:
        if previous.exists():
            # Keep older backups outside the active program and never delete user files.
            folder = Path(tempfile.mkdtemp(prefix="oct-backup-", dir=dest.parent))
            previous.rename(folder / "Program")
        try:
            dest.rename(previous)
        except OSError as exc:
            raise LaunchError("无法切换程序目录，请完全退出 OCT Codex 后重试。") from exc
    try:
        stage.rename(dest)
        if not current(dest, expected):
            raise LaunchError("安装后版本校验失败。")
    except Exception:
        if dest.exists() and not stage.exists():
            dest.rename(stage)
        if had_old:
            previous.rename(dest)
        raise


def install(dest, progress):
    """Only materialize the runtime. Never write configuration or launch the desktop."""
    dest = local_path(dest)
    expected = release_id()
    local = ARCHIVE
    archive = local
    if not local.is_file():
        progress(3, "本地未找到安装包，正在检查 Z 盘")
        archive = SHARED_ARCHIVE
        try:
            if not archive.is_file():
                raise LaunchError(f"未找到安装包：installer/{local.name} 或 {archive.as_posix()}")
        except OSError as exc:
            raise LaunchError(f"本地未找到安装包，无法访问 {archive.as_posix()}") from exc
    dest.parent.mkdir(parents=True, exist_ok=True)
    with archive.open("rb") as stream:
        digest = hashlib.sha256()
        size = archive.stat().st_size
        while chunk := stream.read(4 << 20):
            digest.update(chunk)
            progress(4 + int(stream.tell() * 16 / size), "正在校验离线安装包")
        if digest.hexdigest() != expected:
            raise LaunchError("安装包 SHA-256 校验不通过，请更换完整的安装包。")
        with zipfile.ZipFile(stream) as z:
            files = z.infolist()
            total = sum(i.file_size for i in files)
            if shutil.disk_usage(dest.parent).free < total + (256 << 20):
                raise LaunchError(f"磁盘空间不足，请预留至少 {total / 2**30 + .25:.1f} GB。")
            manifest = dict(reversed(line.split("  ", 1)) for line in
                            z.read("payload.sha256").decode("utf-8").splitlines())
            if not all(name in manifest for name in REQUIRED):
                raise LaunchError("离线包缺少必需程序。")
            stamp = {"archive": expected, "files": {name: manifest[name] for name in REQUIRED}}
            with tempfile.TemporaryDirectory(prefix=".oct-install-", dir=dest.parent) as tmp:
                stage = Path(tmp) / "program"
                done = 0
                last = -1
                for item in files:
                    name = item.filename
                    if name == "payload.sha256":
                        continue
                    if (not name.startswith(("app/", "runtime/")) or name not in manifest
                            or "\\" in name or ":" in name or ".." in name.split("/")):
                        raise LaunchError("安装包包含非法路径或重复文件。")
                    target = stage / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    h = hashlib.sha256()
                    with z.open(item) as src, target.open("xb") as out:
                        while block := src.read(1 << 20):
                            h.update(block)
                            out.write(block)
                            done += len(block)
                            percent = 20 + int(done * 76 / total)
                            if percent != last:
                                progress(percent, "正在安装 Codex 和本地运行环境")
                                last = percent
                    if h.hexdigest() != manifest.pop(name):
                        raise LaunchError("安装文件校验失败。")
                if manifest or not all((stage / f).is_file() for f in REQUIRED):
                    raise LaunchError("安装文件缺失，已取消安装。")
                (stage / "version.json").write_text(json.dumps(stamp), "utf8")
                activate(stage, dest, expected)
    return dest


def sync_knowledge(home):
    guide = Path(home) / "AGENTS.md"
    try:
        ps(ROOT / "Knowledge" / "InstallMD.ps1",
           ["-Target", "Current", "-PrimaryHome", str(home)], timeout=60)
        expected = (ROOT / "Knowledge/AGENTS.md").read_text("utf-8-sig").strip()
        if not expected or expected not in guide.read_text("utf-8-sig"):
            raise LaunchError(f"全局规则校验失败：{guide}")
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
        raise LaunchError(f"知识库同步或校验失败，请检查目标文件和写入权限：{guide}") from exc


def prepare(progress):
    progress(2, "校验 OCT 离线发行版本和程序文件")
    data = local_path(Path(os.environ["LOCALAPPDATA"]) / "OCT-Codex")
    home = local_path(data / "home")
    dest = local_path(data / "Program")
    app = {"home": str(home), "root": str(dest)}
    app["personal"] = local_path(home / "oct-personal.mode").is_file()
    for path in (home / "config.toml", home / "oct.key", home / "oct-gateway-history",
                 data / "Work", data / "Profile"):
        local_path(path)
    if not current(dest, release_id()):
        progress(3, "正在安装或更新 OCT 离线版")
        install(dest, progress)
        app["installed"] = True
    progress(96, "同步十月文化全局规则和知识库")
    sync_knowledge(home)
    progress(98, "读取本地设置")
    if (home / "config.toml").is_file():
        config = (home / "config.toml").read_text("utf-8-sig")
        top = re.split(r"(?m)^[ \t]*\[", config, maxsplit=1)[0]
        for field in ("model", "model_reasoning_effort"):
            m = re.search(rf"""(?m)^\s*{field}\s*=\s*['"]([^'"\r\n]+)['"]""", top)
            if m:
                app[field] = m[1]
    return app


MISSING = "需要联系管理员配置apikey"


def clear_credentials(home):
    home = local_path(home)
    local_path(home / "oct.key").unlink(missing_ok=True)
    path = local_path(home / "config.toml")
    if not path.is_file():
        return
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    # Only touch gateway credentials, preserving other providers and project settings.
    section = ""
    provider = "model_providers.oct_tokenswitch"
    keep = []
    for line in text.splitlines(keepends=True):
        header = re.match(r"^\s*\[+([^\]]+)\]+", line)
        if header:
            section = re.sub(r"""[\s'"]""", "", header[1])
        if section in {provider + "." + name for name in ("auth", "http_headers", "env_http_headers")}:
            continue
        field = line.partition("=")[0].strip().strip("'\"").lower()
        if section in ("", provider) and field in ("api_key", "apikey", "sg_api_key",
                                                   "experimental_bearer_token", "bearer_token"):
            continue
        if section == provider and field.split(".")[0] in (
                "env_key", "auth", "http_headers", "env_http_headers", "authorization"):
            continue
        keep.append(line)
    cleaned = "".join(keep)
    if cleaned != text:
        with tempfile.NamedTemporaryFile(dir=home, delete=False) as tmp:
            tmp.write(cleaned.encode("utf-8"))
        try:
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def lookup_key(home):
    login = os.environ.get("USERNAME", "").strip()
    key = None
    if login:
        try:
            from oct.data.shotgun.fast_sg import FastSg
            sg = FastSg().client
            user = sg.find_one("HumanUser", [["login", "is", login]], ["sg_api_key"])
            key = (user or {}).get("sg_api_key")
        except Exception:
            raise LaunchError("ShotGrid 查询失败，请检查内网连接和字段读取权限后刷新模型。") from None
    if isinstance(key, str) and re.fullmatch(r"[!-~]+", key.strip()):
        return key.strip()
    try:
        clear_credentials(home)
    except (OSError, ValueError, LaunchError):
        raise LaunchError(MISSING + "。旧密钥清理未完成，请检查本地配置目录权限。") from None
    raise LaunchError(MISSING)


def authorized_models(app):
    return models(lookup_key(app["home"]))


def models(key):
    if not key or not re.fullmatch(r"[\x21-\x7e]+", key):
        raise LaunchError("请联系管理员检查网关密钥格式。")
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.get(ENDPOINT, headers={"Authorization": f"Bearer {key}"},
                                   timeout=10, allow_redirects=False)
            if response.status_code != 200:
                raise LaunchError(f"获取模型失败（HTTP {response.status_code}），请检查密钥与模型权限。")
            data = response.json()["data"]
            if not isinstance(data, list):
                raise ValueError()
    except requests.exceptions.RequestException:
        raise LaunchError("网关连接失败或超时，请确认已连接公司内网。") from None
    except (ValueError, KeyError, TypeError):
        raise LaunchError("网关没有返回有效的 data 模型列表。") from None
    ids = list(dict.fromkeys(row["id"] for row in data if isinstance(row, dict)
                             and isinstance(row.get("id"), str) and MODEL.fullmatch(row["id"])))
    if not ids:
        raise LaunchError("当前密钥没有可选模型，请联系管理员检查授权。")
    return ids


def checked_home(app, progress):
    home = str(local_path(app["home"]))
    for name in ("config.toml", "oct.key", "oct-gateway-history", "oct-personal.mode"):
        local_path(Path(home) / name)
    progress(3, "复核离线发行版本")
    if not current(local_path(app["root"]), release_id()):
        raise LaunchError("发行版本或程序文件已变化，请重开启动器完成更新。")
    return home


def launch_personal(app, progress):
    home = checked_home(app, progress)
    progress(35, "清理公司网关配置并校验全局规则")
    ps(SCRIPTS / "Gateway.ps1", ["-Action", "Personal", "-HomeDir", home],
       {"root": app["root"]}, timeout=90)
    progress(100, "已启动 Codex，请使用个人订阅登录")


def launch(app, model, effort, progress):
    if not MODEL.fullmatch(model) or effort not in EFFORTS:
        raise LaunchError("请选择有效模型和思考等级。")
    home = checked_home(app, progress)
    progress(5, "正在复核 ShotGrid 账户和模型权限")
    key = lookup_key(home)
    if model not in models(key):
        raise LaunchError("该模型已不可用，请刷新模型后重新选择。")
    progress(12, "同步十月文化知识库")
    sync_knowledge(home)
    progress(42, "备份配置并验证 Codex 已加载全局规则")
    ps(SCRIPTS / "Gateway.ps1", ["-Action", "Launch", "-HomeDir", home],
       {"key":key, "id":model, "effort":effort, "root":app["root"]},
       timeout=90)
    progress(100, "已启动 Codex")
