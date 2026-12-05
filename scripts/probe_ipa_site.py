import asyncio
import json
from urllib.parse import urlparse
from playwright.async_api import async_playwright

URL = "https://ipa.hotier.cc.cd/"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            permissions=["clipboard-read", "clipboard-write"],
            ignore_https_errors=True,
        )
        page = await context.new_page()
        requests = []
        responses = []

        page.on("request", lambda req: requests.append({
            "url": req.url,
            "method": req.method,
            "resource_type": req.resource_type,
        }) if urlparse(req.url).netloc.endswith("hotier.cc.cd") else None)

        async def on_response(resp):
            if urlparse(resp.url).netloc.endswith("hotier.cc.cd"):
                item = {"url": resp.url, "status": resp.status,
                        "content_type": resp.headers.get("content-type", "")}
                if "json" in item["content_type"].lower():
                    try:
                        data = await resp.json()
                        item["json_preview"] = str(data)[:1800]
                    except Exception:
                        pass
                responses.append(item)
        page.on("response", on_response)

        try:
            response = await page.goto(URL, wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(7000)
            print("PAGE_STATUS", response.status if response else None)
            print("FINAL_URL", page.url)
            print("TITLE", await page.title())
            print("BODY_TEXT", (await page.locator("body").inner_text())[:12000])

            details = await page.evaluate("""() => ({
              images: Array.from(document.images).slice(0,100).map(x => ({alt:x.alt,src:x.currentSrc||x.src})),
              links: Array.from(document.querySelectorAll('a')).slice(0,150).map(x => ({text:(x.innerText||'').trim().slice(0,120),href:x.href})),
              buttons: Array.from(document.querySelectorAll('button,[role=button]')).slice(0,100).map(x => ({text:(x.innerText||x.getAttribute('aria-label')||'').trim().slice(0,100),tag:x.tagName,cls:String(x.className).slice(0,160)})),
              resources: performance.getEntriesByType('resource').map(x=>x.name).filter(x=>/\\.js([?#]|$)|api|json/i.test(x)).slice(0,150)
            })""")
            print("DOM_DETAILS", json.dumps(details, ensure_ascii=False)[:22000])

            copy_buttons = page.locator("button,[role=button]").filter(has_text="复制链接")
            count = await copy_buttons.count()
            print("COPY_BUTTON_COUNT", count)
            for i in range(min(count, 3)):
                try:
                    await copy_buttons.nth(i).click(timeout=3000)
                    await page.wait_for_timeout(400)
                    value = await page.evaluate("navigator.clipboard.readText()")
                    print("COPIED_LINK", i, value)
                except Exception as exc:
                    print("COPY_ERROR", i, str(exc)[:300])

            print("NETWORK_REQUESTS", json.dumps(requests[-250:], ensure_ascii=False)[:24000])
            print("NETWORK_RESPONSES", json.dumps(responses[-250:], ensure_ascii=False)[:24000])
        except Exception as exc:
            print("PROBE_ERROR", type(exc).__name__, str(exc))
            print("NETWORK_REQUESTS", json.dumps(requests[-100:], ensure_ascii=False)[:12000])
            print("NETWORK_RESPONSES", json.dumps(responses[-100:], ensure_ascii=False)[:12000])
        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
