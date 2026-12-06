#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 appstore.json 中尚未填写图标的 IPA 直链提取 PNG 图标。"""
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import urllib.parse
import urllib.request
import zipfile
import plistlib

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSON_PATH = os.path.join(ROOT, "appstore.json")
ICON_DIR = os.path.join(ROOT, "icons")
OWNER = os.environ.get("GITHUB_REPOSITORY", "").split("/")[0]
REPO = os.environ.get("GITHUB_REPOSITORY", "").split("/")[-1]
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
MAX_IPA_BYTES = 800 * 1024 * 1024


def is_ipa_url(value):
    try:
        parsed = urllib.parse.urlparse(value.strip())
        return parsed.scheme in ("http", "https") and parsed.path.lower().endswith(".ipa")
    except Exception:
        return False


def download_ipa(url, destination):
    request = urllib.request.Request(url, headers={"User-Agent": "Xinyun-IPA-Icon-Bot/1.0"})
    with urllib.request.urlopen(request, timeout=45) as response, open(destination, "wb") as output:
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_IPA_BYTES:
            raise ValueError("IPA 文件超过 800 MB 限制")
        total = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_IPA_BYTES:
                raise ValueError("IPA 文件超过 800 MB 限制")
            output.write(chunk)


def find_icon(zf):
    names = zf.namelist()
    app_dir = None
    info = {}
    for name in names:
        match = re.match(r"(Payload/[^/]+)/Info\.plist$", name)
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
    icon_sets = info.get("CFBundleIcons") or {}
    for key in ("CFBundlePrimaryIcon",):
        icon_names += (icon_sets.get(key) or {}).get("CFBundleIconFiles", []) or []
    ipad_icons = info.get("CFBundleIcons~ipad") or {}
    icon_names += (ipad_icons.get("CFBundlePrimaryIcon") or {}).get("CFBundleIconFiles", []) or []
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
                raw = zf.read(name)
                with Image.open(io.BytesIO(raw)) as image:
                    image.load()
                    if image.width >= 40 and image.height >= 40:
                        candidates.append((image.width * image.height, len(raw), raw))
            except Exception:
                continue
    if not candidates:
        raise ValueError("未找到可直接提取的 PNG 应用图标（可能只存放在 Assets.car 中）")
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    with Image.open(io.BytesIO(candidates[0][2])) as image:
        image = image.convert("RGBA")
        image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        image.save(output, format="PNG", optimize=True)
        return output.getvalue()


def main():
    if not OWNER or not REPO:
        raise RuntimeError("无法识别 GitHub 仓库")
    with open(JSON_PATH, "r", encoding="utf-8") as file:
        data = json.load(file)
    apps = data.get("apps", [])
    os.makedirs(ICON_DIR, exist_ok=True)
    changed = 0

    for index, app in enumerate(apps):
        if str(app.get("iconURL") or "").strip():
            continue
        url = str(app.get("downloadURL") or "").strip()
        if not is_ipa_url(url):
            continue
        label = app.get("name") or "未命名应用"
        print(f"[{index + 1}] 尝试提取：{label}")
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".ipa", delete=False) as temp:
                temp_path = temp.name
            download_ipa(url, temp_path)
            with zipfile.ZipFile(temp_path, "r") as zf:
                icon_bytes = find_icon(zf)
            identity = (app.get("bundleID") or label) + "|" + url
            digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
            filename = f"auto-{digest}.png"
            with open(os.path.join(ICON_DIR, filename), "wb") as output:
                output.write(icon_bytes)
            app["iconURL"] = f"https://cdn.jsdelivr.net/gh/{OWNER}/{REPO}@{BRANCH}/icons/{filename}"
            changed += 1
            print(f"  已提取：{filename}")
        except Exception as error:
            print(f"  跳过：{error}")
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    if changed:
        with open(JSON_PATH, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
    print(f"处理完成：新增 {changed} 个图标")


if __name__ == "__main__":
    main()
