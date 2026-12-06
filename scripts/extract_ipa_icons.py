#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 IPA / APK 安装包提取图标；只处理 iconMode=auto 或尚无图标的条目。"""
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


def is_direct_package_url(value, suffix):
    try:
        parsed = urllib.parse.urlparse(str(value or "").strip())
        return parsed.scheme in ("http", "https") and parsed.path.lower().endswith(suffix)
    except Exception:
        return False


def download_package(url, destination):
    request = urllib.request.Request(url, headers={"User-Agent": "Xinyun-App-Icon-Bot/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response, open(destination, "wb") as output:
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

        icon_names = []
        primary = (info.get("CFBundleIcons") or {}).get("CFBundlePrimaryIcon") or {}
        icon_names += primary.get("CFBundleIconFiles", []) or []
        ipad = (info.get("CFBundleIcons~ipad") or {}).get("CFBundlePrimaryIcon") or {}
        icon_names += ipad.get("CFBundleIconFiles", []) or []
        icon_names += info.get("CFBundleIconFiles", []) or []
        icon_names = [str(x).lower() for x in icon_names if x]

        candidates = []
        for name in names:
            if not name.startswith(app_dir + "/") or not name.lower().endswith(".png"):
                continue
            base = os.path.basename(name).lower()
            matched = any(base.startswith(icon_name) for icon_name in icon_names)
            fallback = "appicon" in base or re.search(r"(^|[/_-])icon([@_-]|\.)", base) is not None
            if matched or fallback:
                try:
                    raw, area = png_bytes(zf.read(name))
                    candidates.append((area, len(raw), raw))
                except Exception:
                    pass
        if not candidates:
            raise ValueError("未找到 IPA 内可直接读取的 PNG 图标（可能仅存于 Assets.car）")
        candidates.sort(reverse=True)
        return candidates[0][2]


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
            if name.lower().endswith(".png")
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


def process_json(json_path, platform):
    if not os.path.exists(json_path):
        print(f"{platform}: 文件不存在，跳过")
        return False
    with open(json_path, "r", encoding="utf-8") as file:
        data = json.load(file)
    apps = data.get("apps", []) if isinstance(data, dict) else []
    changed = False

    for index, app in enumerate(apps):
        mode = str(app.get("iconMode") or "").lower()
        icon_url = str(app.get("iconURL") or "").strip()
        if mode != "auto" and icon_url:
            continue
        package_url = str(app.get("downloadURL") or "").strip()
        suffix = ".ipa" if platform == "iOS" else ".apk"
        if not is_direct_package_url(package_url, suffix):
            continue

        label = app.get("name") or f"{platform} 应用 {index + 1}"
        temp_path = None
        print(f"{platform} [{index + 1}] 尝试提取：{label}")
        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
                temp_path = temp.name
            download_package(package_url, temp_path)
            icon = extract_ipa_icon(temp_path) if platform == "iOS" else extract_apk_icon(temp_path)
            identity = str(app.get("bundleID") or app.get("packageName") or label) + "|" + package_url
            digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
            filename = f"auto-{digest}.png"
            os.makedirs(ICON_DIR, exist_ok=True)
            with open(os.path.join(ICON_DIR, filename), "wb") as output:
                output.write(icon)
            app["iconURL"] = f"https://cdn.jsdelivr.net/gh/{OWNER}/{REPO}@{BRANCH}/icons/{filename}"
            app["iconMode"] = "auto"
            changed = True
            print(f"  已提取：{filename}")
        except Exception as error:
            print(f"  提取失败：{error}")
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    if changed:
        with open(json_path, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
    return changed


def main():
    if not OWNER or not REPO:
        raise RuntimeError("无法识别 GitHub 仓库")
    ios_changed = process_json(os.path.join(ROOT, "appstore.json"), "iOS")
    android_changed = process_json(os.path.join(ROOT, "android.json"), "Android")
    print(f"处理完成：iOS={'有更新' if ios_changed else '无更新'}，Android={'有更新' if android_changed else '无更新'}")


if __name__ == "__main__":
    main()
