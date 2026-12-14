#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 IPA / APK 安装包提取图标；支持 PNG 图标和 iOS Assets.car。"""
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile
import plistlib

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNER, REPO = os.environ.get("GITHUB_REPOSITORY", "/").split("/", 1)
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
ICON_DIR = os.path.join(ROOT, "icons")
MAX_PACKAGE_BYTES = 800 * 1024 * 1024
DOWNLOAD_TIMEOUT = 120


def is_direct_package_url(value, suffix):
    """允许 .ipa/.apk 后带查询参数；下载时由 HTTP 客户端跟随跳转。"""
    try:
        parsed = urllib.parse.urlparse(str(value or "").strip())
        path = urllib.parse.unquote(parsed.path).lower()
        return parsed.scheme in ("http", "https") and path.endswith(suffix)
    except Exception:
        return False


def download_package(url, destination):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; Xinyun-App-Icon-Bot/2.0)",
            "Accept": "*/*",
        },
    )
    with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT) as response, open(destination, "wb") as output:
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_PACKAGE_BYTES:
            raise ValueError("安装包超过 800 MB 限制")
        total = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_PACKAGE_BYTES:
                raise ValueError("安装包超过 800 MB 限制")
            output.write(chunk)
    if os.path.getsize(destination) < 1024:
        raise ValueError("下载结果太小，可能是网盘提示页而不是安装包")


def png_bytes(raw):
    with Image.open(io.BytesIO(raw)) as image:
        image.load()
        if image.width < 32 or image.height < 32:
            raise ValueError("图片尺寸过小")
        image = image.convert("RGBA")
        image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        image.save(output, format="PNG", optimize=True)
        return output.getvalue(), image.width * image.height


def collect_icon_names(info):
    names = []

    def add(value):
        if isinstance(value, str) and value.strip():
            value = os.path.basename(value.strip())
            value = re.sub(r"\.(png|jpg|jpeg)$", "", value, flags=re.I)
            if value and value.lower() not in [x.lower() for x in names]:
                names.append(value)

    add(info.get("CFBundleIconName"))
    for section_key in ("CFBundleIcons", "CFBundleIcons~ipad"):
        section = info.get(section_key) or {}
        primary = section.get("CFBundlePrimaryIcon") or {}
        add(primary.get("CFBundleIconName"))
        files = primary.get("CFBundleIconFiles") or []
        if isinstance(files, list):
            for item in files:
                add(item)
    files = info.get("CFBundleIconFiles") or []
    if isinstance(files, list):
        for item in files:
            add(item)
    return names


def image_candidate(raw, label):
    try:
        data, area = png_bytes(raw)
        return area, len(data), data, label
    except Exception:
        return None


def candidate_score(label, icon_names, width, height):
    lower = label.lower()
    score = 0
    for icon_name in icon_names:
        key = icon_name.lower()
        if lower == key or lower.startswith(key + ".") or (key and key in lower):
            score = max(score, 100)
    base = os.path.basename(lower)
    if "appicon" in base or "app_icon" in base or "app-icon" in base:
        score = max(score, 90)
    elif re.search(r"(^|[/_.-])icon([@_.-]|\.)", base):
        score = max(score, 70)
    # 没有可识别名称时，方形大图作为最后兜底，避免随便选中横幅/截图。
    square = 1 if 0.88 <= width / max(height, 1) <= 1.12 else 0
    if score == 0 and square and min(width, height) >= 256:
        score = 10
    return score, square, width * height


def best_image_from_paths(paths, icon_names, allow_square_fallback=True):
    candidates = []
    for path in paths:
        try:
            with Image.open(path) as image:
                width, height = image.size
            score, square, area = candidate_score(path, icon_names, width, height)
            if score <= 0 or (not allow_square_fallback and score < 70):
                continue
            with open(path, "rb") as source:
                converted = image_candidate(source.read(), path)
            if converted:
                candidates.append((score, square, area, converted[1], converted[2]))
        except Exception:
            continue
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]), reverse=True)
    return candidates[0][4]


def extract_assets_car_icon(zf, app_dir, icon_names):
    car_paths = [
        name for name in zf.namelist()
        if name.startswith(app_dir + "/") and os.path.basename(name).lower() == "assets.car"
    ]
    if not car_paths:
        raise ValueError("IPA 内没有找到 Assets.car，且没有可用的独立 PNG 图标")
    if not shutil_which("carfile"):
        raise ValueError("缺少 Assets.car 解码工具 carfile，自动提取未完成")

    with tempfile.TemporaryDirectory(prefix="xinyun-car-") as temp_dir:
        car_path = os.path.join(temp_dir, "Assets.car")
        output_dir = os.path.join(temp_dir, "extracted")
        os.makedirs(output_dir, exist_ok=True)
        with open(car_path, "wb") as output:
            output.write(zf.read(car_paths[0]))

        command = ["carfile", "-o", output_dir]
        # 先按 Info.plist 声明的图标名筛选，减少大型资源目录的解析量。
        for icon_name in icon_names:
            command.extend(["-i", icon_name, "-i", icon_name + "*", "-i", "*" + icon_name + "*"])
        command.append(car_path)
        result = subprocess.run(command, capture_output=True, text=True, timeout=240)
        paths = []
        for root, _, files in os.walk(output_dir):
            for filename in files:
                if filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    paths.append(os.path.join(root, filename))

        # 某些 App 的 Info.plist 没有图标名称，或名称与资源名不一致，再完整扫描一次。
        if not paths or not best_image_from_paths(paths, icon_names, allow_square_fallback=False):
            if icon_names:
                fallback_dir = os.path.join(temp_dir, "all-assets")
                os.makedirs(fallback_dir, exist_ok=True)
                fallback = subprocess.run(
                    ["carfile", "-o", fallback_dir, car_path],
                    capture_output=True, text=True, timeout=240
                )
                if fallback.returncode == 0:
                    paths = []
                    for root, _, files in os.walk(fallback_dir):
                        for filename in files:
                            if filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                                paths.append(os.path.join(root, filename))

        selected = best_image_from_paths(paths, icon_names, allow_square_fallback=True)
        if selected:
            return selected

        details = (result.stderr or result.stdout or "").strip()
        if result.returncode != 0:
            details = details or f"carfile 退出码 {result.returncode}"
        raise ValueError("Assets.car 中未能识别应用图标" + (f"：{details[-500:]}" if details else ""))


def shutil_which(command):
    """避免额外依赖 shutil 的全局导入，仅检查 PATH 中的可执行文件。"""
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        candidate = os.path.join(folder, command)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def extract_ipa_metadata(package_path):
    """读取 IPA 的主应用 Info.plist 元数据。"""
    with zipfile.ZipFile(package_path, "r") as zf:
        for name in zf.namelist():
            if re.match(r"Payload/[^/]+\.app/Info\.plist$", name):
                info = plistlib.loads(zf.read(name))
                return {
                    "bundleID": str(info.get("CFBundleIdentifier") or "").strip(),
                    "version": str(info.get("CFBundleShortVersionString") or "").strip(),
                }
    raise ValueError("IPA 中没有找到 Payload/*.app/Info.plist")

def extract_ipa_icon(package_path):
    with zipfile.ZipFile(package_path, "r") as zf:
        names = zf.namelist()
        app_dir, info = None, {}
        for name in names:
            match = re.match(r"(Payload/[^/]+\.app)/Info\.plist$", name)
            if match:
                app_dir = match.group(1)
                try:
                    info = plistlib.loads(zf.read(name))
                except Exception:
                    info = {}
                break
        if not app_dir:
            raise ValueError("IPA 中没有找到 Payload/*.app/Info.plist")

        icon_names = collect_icon_names(info)
        icon_names_lower = [name.lower() for name in icon_names]
        candidates = []
        for name in names:
            if not name.startswith(app_dir + "/") or not name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                continue
            base = os.path.basename(name).lower()
            matched = any(base.startswith(icon_name) or icon_name in base for icon_name in icon_names_lower)
            fallback = "appicon" in base or "app_icon" in base or re.search(r"(^|[/_.-])icon([@_.-]|\.)", base) is not None
            if matched or fallback:
                item = image_candidate(zf.read(name), name)
                if item:
                    try:
                        with Image.open(io.BytesIO(item[2])) as image:
                            score, square, area = candidate_score(name, icon_names, image.width, image.height)
                        candidates.append((score, square, area, item[1], item[2]))
                    except Exception:
                        pass
        if candidates:
            candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]), reverse=True)
            return candidates[0][4]

        # 现代 iOS 应用通常把主图标编译进 Assets.car；旧脚本只找 PNG 会漏掉这类 IPA。
        return extract_assets_car_icon(zf, app_dir, icon_names)


def extract_apk_icon(package_path):
    result = subprocess.run(
        ["aapt", "dump", "badging", package_path],
        check=True, capture_output=True, text=True, errors="replace"
    )
    matches = re.findall(r"application-icon(?:-(\d+))?='([^']+)'", result.stdout)
    paths = [path for _, path in sorted(matches, key=lambda x: int(x[0] or 0), reverse=True)]
    with zipfile.ZipFile(package_path, "r") as zf:
        available = set(zf.namelist())
        for path in paths:
            if path in available:
                try:
                    return png_bytes(zf.read(path))[0]
                except Exception:
                    continue
        fallback = [
            name for name in available
            if name.lower().endswith((".png", ".webp"))
            and name.startswith(("res/mipmap", "res/drawable"))
            and any(key in os.path.basename(name).lower() for key in ("ic_launcher", "launcher", "app_icon", "icon"))
        ]
        fallback.sort(key=lambda name: (int(re.search(r"(\d+)dpi", name).group(1)) if re.search(r"(\d+)dpi", name) else 0, len(name)), reverse=True)
        for path in fallback:
            try:
                return png_bytes(zf.read(path))[0]
            except Exception:
                continue
    raise ValueError("未找到 APK 图标资源；部分自适应图标或特殊资源暂不支持")


def previous_apps(json_path):
    """读取触发本次工作流前的 JSON，用于识别新增 APP 或 IPA 地址变更。"""
    try:
        old_path = "HEAD^:" + os.path.relpath(json_path, ROOT)
        result = subprocess.run(
            ["git", "show", old_path],
            cwd=ROOT, capture_output=True, text=True, check=True
        )
        old_data = json.loads(result.stdout)
        return old_data.get("apps", []) if isinstance(old_data, dict) else []
    except Exception:
        return []


def find_previous_app(app, old_apps):
    """优先按 Bundle ID，其次按名称匹配旧 APP。"""
    bundle_id = str(app.get("bundleID") or "").strip().lower()
    name = str(app.get("name") or "").strip().lower()
    for old in old_apps:
        old_bundle = str(old.get("bundleID") or "").strip().lower()
        old_name = str(old.get("name") or "").strip().lower()
        if bundle_id and old_bundle and bundle_id == old_bundle:
            return old
        if name and old_name and name == old_name:
            return old
    return None


def process_json(json_path, platform):
    if not os.path.exists(json_path):
        print(f"{platform}: 文件不存在，跳过")
        return False, []
    with open(json_path, "r", encoding="utf-8") as file:
        data = json.load(file)
    apps = data.get("apps", []) if isinstance(data, dict) else []
    changed = False
    failures = []
    old_apps = previous_apps(json_path)

    for index, app in enumerate(apps):
        mode = str(app.get("iconMode") or "").lower()
        icon_url = str(app.get("iconURL") or "").strip()
        package_url = str(app.get("downloadURL") or "").strip()
        suffix = ".ipa" if platform == "iOS" else ".apk"
        label = app.get("name") or f"{platform} 应用 {index + 1}"

        # 已存在的 APP 只有安装包下载地址改变，才重新下载解析；新增 APP 自动解析。
        old_app = find_previous_app(app, old_apps)
        is_new_or_url_changed = old_app is None or str(old_app.get("downloadURL") or "").strip() != package_url
        if not is_new_or_url_changed:
            if platform == "iOS":
                old_icon_match = re.search(r"/icons/(auto-[^/?#]+\\.png)", icon_url)
                old_icon_path = os.path.join(ICON_DIR, old_icon_match.group(1)) if old_icon_match else ""
                icon_missing = mode == "auto" and not (
                    old_icon_path and os.path.isfile(old_icon_path) and os.path.getsize(old_icon_path) > 0
                )
                # 旧 APP 即使使用手动图标，只要元数据缺失，也要重新读取 IPA 补齐。
                metadata_missing = (
                    not str(app.get("bundleID") or "").strip()
                    or not str(app.get("version") or "").strip()
                    or not app.get("size")
                )
            else:
                icon_missing = mode == "auto" and not icon_url
                metadata_missing = False
            if not icon_missing and not metadata_missing:
                continue

        if platform == "iOS":
            auto_match = re.search(r"/icons/(auto-[^/?#]+\.png)", icon_url)
            local_icon = os.path.join(ICON_DIR, auto_match.group(1)) if auto_match else ""
            icon_done = mode == "auto" and bool(local_icon and os.path.isfile(local_icon) and os.path.getsize(local_icon) > 0)
            # 已有自动提取图标统一使用 GitHub Pages 地址，减少 CDN 缓存/网络波动影响。
            if icon_done:
                stable_url = f"https://{OWNER}.github.io/{REPO}/icons/{os.path.basename(local_icon)}"
                if icon_url != stable_url:
                    app["iconURL"] = stable_url
                    changed = True
            metadata_missing = not str(app.get("bundleID") or "").strip() or not str(app.get("version") or "").strip() or not app.get("size")
            need_icon = mode == "auto" and (not icon_done or is_new_or_url_changed)
            if not metadata_missing and not need_icon:
                continue
        else:
            if mode != "auto" and icon_url:
                continue
            auto_match = re.search(r"/icons/(auto-[^/?#]+\.png)", icon_url)
            local_icon = os.path.join(ICON_DIR, auto_match.group(1)) if auto_match else ""
            icon_done = bool(local_icon and os.path.isfile(local_icon) and os.path.getsize(local_icon) > 0)
            need_icon = mode == "auto" and (not icon_done or is_new_or_url_changed)
            if not need_icon:
                continue

        if not is_direct_package_url(package_url, suffix):
            message = f"{platform} [{index + 1}] {label}：下载链接不是以 {suffix} 结尾的直链，跳过"
            print("  提取失败：" + message)
            failures.append(message)
            continue

        temp_path = None
        print(f"{platform} [{index + 1}] 处理：{label}")
        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
                temp_path = temp.name
            download_package(package_url, temp_path)

            if platform == "iOS":
                metadata = extract_ipa_metadata(temp_path)
                actual_size = os.path.getsize(temp_path)
                # 自动读取只补齐空字段；用户手动填写的值始终优先保留。
                if metadata["bundleID"] and not str(app.get("bundleID") or "").strip():
                    app["bundleID"] = metadata["bundleID"]
                    changed = True
                if metadata["version"] and not str(app.get("version") or "").strip():
                    app["version"] = metadata["version"]
                    changed = True
                if not app.get("size"):
                    app["size"] = actual_size
                    changed = True
                print(f"  IPA 信息：版本={metadata['version'] or '未读取'}，Bundle ID={metadata['bundleID'] or '未读取'}，大小={actual_size} bytes")

            if need_icon:
                icon = extract_ipa_icon(temp_path) if platform == "iOS" else extract_apk_icon(temp_path)
                identity = str(app.get("bundleID") or app.get("packageName") or label) + "|" + package_url
                digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
                filename = f"auto-{digest}.png"
                os.makedirs(ICON_DIR, exist_ok=True)
                icon_path = os.path.join(ICON_DIR, filename)
                with open(icon_path, "wb") as output:
                    output.write(icon)
                # 写入前再次验证图像文件，避免 appstore.json 指向不完整/损坏的图标。
                with Image.open(icon_path) as saved_icon:
                    saved_icon.verify()
                if os.path.getsize(icon_path) == 0:
                    raise ValueError("提取后的图标文件为空")
                app["iconURL"] = f"https://{OWNER}.github.io/{REPO}/icons/{filename}"
                app["iconMode"] = "auto"
                changed = True
                print(f"  已提取：{filename}")
        except Exception as error:
            message = f"{platform} [{index + 1}] {label}：{error}"
            print("  处理失败：" + message)
            failures.append(message)
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    if changed:
        with open(json_path, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
    return changed, failures

def remove_orphan_auto_icons():
    """只清理不再被任何 APP 引用的自动提取图标，不碰手动上传图标。"""
    referenced = set()
    for json_name in ("appstore.json", "android.json"):
        path = os.path.join(ROOT, json_name)
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as file:
                data = json.load(file)
            apps = data.get("apps", []) if isinstance(data, dict) else []
            for app in apps:
                match = re.search(r"/icons/(auto-[^/?#]+\.png)", str(app.get("iconURL") or ""))
                if match:
                    referenced.add(match.group(1))
        except Exception as error:
            print(f"无法读取 {json_name}，为安全起见跳过图标清理：{error}")
            return False

    removed = 0
    if os.path.isdir(ICON_DIR):
        for filename in os.listdir(ICON_DIR):
            if filename.startswith("auto-") and filename.endswith(".png") and filename not in referenced:
                try:
                    os.remove(os.path.join(ICON_DIR, filename))
                    removed += 1
                except OSError as error:
                    print(f"清理旧图标失败 {filename}：{error}")
    print(f"旧自动图标清理：删除 {removed} 个未被引用的文件")
    return removed > 0


def main():
    if not OWNER or not REPO:
        raise RuntimeError("无法识别 GitHub 仓库")
    ios_changed, ios_failures = process_json(os.path.join(ROOT, "appstore.json"), "iOS")
    android_changed, android_failures = process_json(os.path.join(ROOT, "android.json"), "Android")
    icons_cleaned = remove_orphan_auto_icons()
    failures = ios_failures + android_failures
    print(
        f"处理完成：iOS={'有更新' if ios_changed else '无更新'}，"
        f"Android={'有更新' if android_changed else '无更新'}，"
        f"旧图标清理={'有' if icons_cleaned else '无'}，失败={len(failures)}"
    )
    if failures:
        print("以下条目未能完整处理（已成功读取的元数据仍会保存）：")
        for failure in failures:
            print(" - " + failure)


if __name__ == "__main__":
    main()
