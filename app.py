#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RamnaymCloud 免费服务自动续期 (GitHub Actions + SeleniumBase)
流程: 登录 -> /free-renew/<SERVICE_ID> -> 点 Renew -> 赞助页等 20 秒
      -> 过 Turnstile -> Continue & Renew Hosting -> TG 通知结果

环境变量 (GitHub Secrets):
    USERNAME     必填, RamnaymCloud 用户名或邮箱
    PASSWORD     必填, 登录密码
    SERVICE_ID   可选, 服务 ID, 默认 2958 (fork 后改成自己的)
    TG_BOT_TOKEN 可选, Telegram Bot Token (通知)
    TG_CHAT_ID   可选, Telegram Chat ID (通知)
"""

import os
import re
import sys
import time

import requests
from seleniumbase import SB

BASE_URL = "https://ramnaymcloud.com"
USERNAME = os.environ.get("USERNAME", "").strip()
PASSWORD = os.environ.get("PASSWORD", "")
SERVICE_ID = os.environ.get("SERVICE_ID", "2958").strip() or "2958"
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()


def send_telegram_message(message: str):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": message},
            timeout=15,
        )
    except Exception as e:
        print(f"[!] TG 通知发送失败: {e}")


def format_notification(status: str, extra: str = "") -> str:
    lines = [
        "🔄 RamnaymCloud 自动续期",
        f"服务 ID: {SERVICE_ID}",
        f"状态: {status}",
    ]
    if extra:
        lines.append(extra)
    return "\n".join(lines)


def js(sb, script, default=None):
    try:
        return sb.execute_script(script)
    except Exception:
        return default


def turnstile_token(sb) -> str:
    return js(sb, """
        const el = document.querySelector(
            'input[name="cf-turnstile-response"], textarea[name="cf-turnstile-response"]');
        return el ? el.value : '';
    """, "") or ""


def click_turnstile(sb) -> bool:
    """点击 Turnstile 复选框 (iframe 内坐标点击)。"""
    try:
        sb.switch_to_frame('iframe[src*="challenges.cloudflare.com"]')
        sb.click("body", timeout=5)
        sb.switch_to_default_content()
        return True
    except Exception:
        try:
            sb.switch_to_default_content()
        except Exception:
            pass
    # 兜底: 点 iframe 本身
    try:
        sb.click('iframe[src*="challenges.cloudflare.com"]', timeout=5)
        return True
    except Exception:
        return False


def solve_turnstile(sb, timeout=90) -> bool:
    """等 Turnstile 出现并尝试通过, 成功返回 True。"""
    start = time.time()
    while time.time() - start < timeout:
        if turnstile_token(sb):
            print("[+] Turnstile 已通过")
            return True
        if sb.is_element_visible('iframe[src*="challenges.cloudflare.com"]'):
            click_turnstile(sb)
            time.sleep(5)
            if turnstile_token(sb):
                print("[+] Turnstile 已通过")
                return True
        time.sleep(3)
    print("[!] Turnstile 超时未通过")
    return False


def extract_remaining(page_source: str) -> str:
    m = re.search(r"(\d+)\s*h\s*(\d+)\s*m", page_source)
    if m:
        return f"剩余 {m.group(1)}h {m.group(2)}m"
    m = re.search(r"(\d+)\s*(?:hours?|小时)", page_source, re.I)
    return f"剩余约 {m.group(1)} 小时" if m else ""


def main():
    if not USERNAME or not PASSWORD:
        print("[!] 缺少 USERNAME / PASSWORD 环境变量")
        send_telegram_message(format_notification("❌ 失败", "缺少 USERNAME / PASSWORD"))
        return 2

    renew_url = f"{BASE_URL}/free-renew/{SERVICE_ID}"
    status, extra = "❌ 失败", ""

    with SB(uc=True, headless=False) as sb:
        try:
            # 1) 登录
            sb.open(f"{BASE_URL}/login?next=/free-renew/{SERVICE_ID}")
            sb.type('input[name="username"]', USERNAME)
            sb.type('input[name="password"]', PASSWORD)
            sb.click('button[type="submit"], input[type="submit"]')
            sb.sleep(3)
            if "/login" in sb.get_current_url():
                status, extra = "❌ 登录失败", "检查 USERNAME / PASSWORD"
                print("[!] 登录失败")
                send_telegram_message(format_notification(status, extra))
                return 1
            print("[+] 登录成功")

            # 2) 打开续期页, 点 Renew
            sb.open(renew_url)
            sb.sleep(3)
            before = extract_remaining(sb.get_page_source())
            print(f"[*] 续期前: {before or '未知'}")

            clicked = False
            for sel in (
                'button:contains("Renew Free for 24 hours")',
                'a:contains("Renew Free for 24 hours")',
                'button:contains("Renew Free")',
                'a:contains("Renew Free")',
            ):
                try:
                    sb.click(sel, timeout=5)
                    clicked = True
                    break
                except Exception:
                    continue
            if not clicked:
                status, extra = "⚠️ 未找到续期按钮", before
                print("[!] 未找到 Renew 按钮, 可能还在冷却期")
                send_telegram_message(format_notification(status, extra))
                return 1

            # 3) 赞助等待页 (blitz-ly), 等倒计时走完
            print("[*] 已进入赞助等待页, 等待 25 秒...")
            sb.sleep(25)

            # 广告可能在新标签打开, 关掉多余标签回到主页面
            handles = sb.driver.window_handles
            if len(handles) > 1:
                for h in handles[1:]:
                    sb.driver.switch_to.window(h)
                    sb.driver.close()
                sb.driver.switch_to.window(handles[0])

            # 4) 过 Turnstile
            if not solve_turnstile(sb, timeout=90):
                status, extra = "⚠️ Turnstile 未通过", before
                send_telegram_message(format_notification(status, extra))
                return 1

            # 5) 点 Continue & Renew
            for sel in (
                'button:contains("Continue & Renew")',
                'button:contains("Continue")',
                'a:contains("Continue")',
            ):
                try:
                    sb.click(sel, timeout=5)
                    break
                except Exception:
                    continue
            sb.sleep(5)

            # 6) 回管理页核对剩余时间
            sb.open(f"{BASE_URL}/manage/{SERVICE_ID}")
            sb.sleep(3)
            after = extract_remaining(sb.get_page_source())
            print(f"[*] 续期后: {after or '未知'}")
            status = "✅ 成功"
            extra = f"{before} -> {after}" if before or after else ""
        except Exception as e:
            print(f"[!] 异常: {e}")
            status, extra = "❌ 异常", str(e)[:200]

    send_telegram_message(format_notification(status, extra))
    return 0 if status.startswith("✅") else 1


if __name__ == "__main__":
    sys.exit(main())
