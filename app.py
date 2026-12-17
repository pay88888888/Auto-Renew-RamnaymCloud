#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RamnaymCloud 免费服务自动续期 (GitHub Actions + SeleniumBase)
流程: 登录 -> /free-renew/<SERVICE_ID> -> 点 Renew -> 赞助页等 20 秒
      -> 过 Turnstile -> Continue & Renew Hosting -> TG 通知结果

环境变量 (GitHub Secrets):
    USERNAME     必填, RamnaymCloud 用户名或邮箱
    PASSWORD     必填, 登录密码
    SERVICE_ID   可选, 服务 ID (Actions Variables), 默认 2958, fork 后改自己的
    RENEW_WITHIN_HOURS 可选, 剩余不足多少小时才续, 默认 7
    FORCE_RENEW  可选, true=不看剩余时间直接续 (手动测试用)
    TG_BOT_TOKEN 可选, Telegram Bot Token (通知)
    TG_CHAT_ID   可选, Telegram Chat ID (通知)
"""

import os
import re
import sys
import time

import requests

BASE_URL = "https://ramnaymcloud.com"
USERNAME = os.environ.get("USERNAME", "").strip()
PASSWORD = os.environ.get("PASSWORD", "")
SERVICE_ID = os.environ.get("SERVICE_ID", "2958").strip() or "2958"
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()
FORCE_RENEW = os.environ.get("FORCE_RENEW", "").strip().lower() in ("1", "true", "yes")
try:
    RENEW_WITHIN_HOURS = float(os.environ.get("RENEW_WITHIN_HOURS", "") or 7)
except ValueError:
    RENEW_WITHIN_HOURS = 7.0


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


def close_extra_tabs(sb):
    """关掉广告打开的新标签, 回到第一个标签。"""
    try:
        handles = sb.driver.window_handles
        if len(handles) > 1:
            for h in handles[1:]:
                sb.driver.switch_to.window(h)
                sb.driver.close()
            sb.driver.switch_to.window(handles[0])
    except Exception:
        pass


def click_turnstile(sb) -> bool:
    """点击 Turnstile 复选框。优先 SeleniumBase UC 的验证码点击。"""
    # 赞助页有一层看不见的广告层: 第一次点击会被它截走并打开广告标签,
    # 先点一下标题把广告层消耗掉, 关掉广告标签再点验证码。
    try:
        sb.click("h1, h2", timeout=3)
        time.sleep(2)
        close_extra_tabs(sb)
    except Exception:
        pass
    try:
        sb.uc_gui_click_captcha()
        return True
    except Exception:
        pass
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
    try:
        sb.click('iframe[src*="challenges.cloudflare.com"]', timeout=5)
        return True
    except Exception:
        return False


def solve_turnstile(sb, timeout=150) -> bool:
    """等 Turnstile 出现并尝试通过, 成功返回 True。"""
    start = time.time()
    triggered = False
    while time.time() - start < timeout:
        if turnstile_token(sb):
            print("[+] Turnstile 已通过")
            return True
        if "challenges.cloudflare.com" in sb.get_page_source():
            print("[*] 发现 Turnstile, 点击复选框...")
            click_turnstile(sb)
            # 点完等验证自己走完, 中途再点会把验证重置
            for _ in range(6):
                time.sleep(3)
                close_extra_tabs(sb)
                if turnstile_token(sb):
                    print("[+] Turnstile 已通过")
                    return True
            print("[*] 点了没过, 再试一次")
            continue
        # 还没出现: 赞助页倒计时走完后通常要先点一下 Continue/Get Link
        # 之类的按钮, 才会弹出带 Turnstile 的 Final Sponsored Step
        if not triggered:
            for sel in (
                'button:contains("Continue")',
                'a:contains("Continue")',
                'button:contains("Get Link")',
                'a:contains("Get Link")',
                'button:contains("Verify")',
                'a:contains("Verify")',
            ):
                try:
                    if sb.is_element_visible(sel):
                        print(f"[*] 点击触发按钮 {sel}")
                        sb.click(sel, timeout=5)
                        time.sleep(3)
                        close_extra_tabs(sb)
                        triggered = True
                        break
                except Exception:
                    continue
        time.sleep(3)
    print("[!] Turnstile 超时未通过")
    try:
        print(f"[*] 当前页面: {sb.get_current_url()} | {sb.get_title()}")
        src = sb.get_page_source()
        idx = src.lower().find("turnstile")
        print("[*] 页面片段:", src[max(0, idx - 200):idx + 300] if idx >= 0 else "页面里没有 turnstile 字样")
    except Exception:
        pass
    return False


def remaining_minutes(page_source: str):
    """从页面解析剩余分钟数, 解析不到返回 None。"""
    m = re.search(r"(\d+)\s*h\s*(\d+)\s*m", page_source)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.search(r"(\d+)\s*(?:hours?|小时)", page_source, re.I)
    if m:
        return int(m.group(1)) * 60
    return None


def extract_remaining(page_source: str) -> str:
    mins = remaining_minutes(page_source)
    if mins is None:
        return ""
    return f"剩余 {mins // 60}h {mins % 60}m"


def should_renew(mins, force=FORCE_RENEW, within_hours=RENEW_WITHIN_HOURS) -> bool:
    """剩余时间还多就跳过: 续期是重置到约 24h, 不是叠加, 提前续只会浪费。
    解析不到剩余时间时照常续, 宁可多试一次也别错过到期。"""
    if force or mins is None:
        return True
    return mins <= within_hours * 60


def renew_confirmed(before_mins, after_mins) -> bool:
    """续期后剩余时间必须真的变长 (或接近满格 24h) 才算成功。"""
    if after_mins is None:
        return False
    if before_mins is None:
        return after_mins >= 20 * 60
    return after_mins > before_mins


def main():
    if not USERNAME or not PASSWORD:
        print("[!] 缺少 USERNAME / PASSWORD 环境变量")
        send_telegram_message(format_notification("❌ 失败", "缺少 USERNAME / PASSWORD"))
        return 2

    renew_url = f"{BASE_URL}/free-renew/{SERVICE_ID}"
    status, extra = "❌ 失败", ""

    from seleniumbase import SB

    with SB(uc=True, headless=False) as sb:
        try:
            # 1) 登录
            sb.open(f"{BASE_URL}/login?next=/free-renew/{SERVICE_ID}")
            for sel in ('input[name="username"]', 'input[name="email"]',
                        'input[type="email"]', 'input[name="login"]',
                        'input[type="text"]'):
                if sb.is_element_visible(sel):
                    sb.type(sel, USERNAME)
                    break
            sb.type('input[type="password"]', PASSWORD)
            clicked_login = False
            for sel in ('button[type="submit"]', 'input[type="submit"]',
                        'button:contains("Login")', 'button:contains("Sign in")',
                        'button:contains("登录")'):
                try:
                    sb.click(sel, timeout=5)
                    clicked_login = True
                    break
                except Exception:
                    continue
            if not clicked_login:
                raise RuntimeError("登录页没找到提交按钮")
            sb.sleep(3)
            if "/login" in sb.get_current_url():
                status, extra = "❌ 登录失败", "检查 USERNAME / PASSWORD"
                print("[!] 登录失败")
                send_telegram_message(format_notification(status, extra))
                return 1
            print("[+] 登录成功")

            # 2) 先去管理页读剩余时间 (续期页上没有), 再打开续期页点 Renew
            sb.open(f"{BASE_URL}/manage/{SERVICE_ID}")
            sb.sleep(3)
            before_mins = remaining_minutes(sb.get_page_source())
            before = extract_remaining(sb.get_page_source())
            sb.open(renew_url)
            sb.sleep(3)
            print(f"[*] 续期前: {before or '未知'}")
            if not should_renew(before_mins):
                print(f"[*] 剩余还多于 {RENEW_WITHIN_HOURS:g} 小时, 本次跳过")
                return 0

            clicked = False
            for sel in (
                'button:contains("Renew Free for 24 hours")',
                'a:contains("Renew Free for 24 hours")',
                'button:contains("Renew Free")',
                'a:contains("Renew Free")',
                'button:contains("Renew")',
                'a:contains("Renew")',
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

            close_extra_tabs(sb)

            # 4) 过 Turnstile
            if not solve_turnstile(sb, timeout=150):
                status, extra = "⚠️ Turnstile 未通过", before
                send_telegram_message(format_notification(status, extra))
                return 1

            # 5) 点 Continue & Renew (点不到就直接报失败, 不能假装成功)
            continued = False
            for sel in (
                'button:contains("Continue & Renew")',
                'button:contains("Continue")',
                'a:contains("Continue")',
            ):
                try:
                    sb.click(sel, timeout=5)
                    continued = True
                    break
                except Exception:
                    continue
            if not continued:
                status, extra = "❌ 没点到 Continue 按钮", before
                send_telegram_message(format_notification(status, extra))
                return 1
            sb.sleep(5)
            close_extra_tabs(sb)

            # 6) 回管理页核对剩余时间, 变长了才算续上
            sb.open(f"{BASE_URL}/manage/{SERVICE_ID}")
            sb.sleep(3)
            after_mins = remaining_minutes(sb.get_page_source())
            after = extract_remaining(sb.get_page_source())
            print(f"[*] 续期后: {after or '未知'}")
            extra = f"{before or '未知'} -> {after or '未知'}"
            if renew_confirmed(before_mins, after_mins):
                status = "✅ 成功"
            else:
                status = "⚠️ 未确认续上, 剩余时间没变长"
                send_telegram_message(format_notification(status, extra))
                return 1
        except Exception as e:
            print(f"[!] 异常: {e}")
            status, extra = "❌ 异常", str(e)[:200]

    send_telegram_message(format_notification(status, extra))
    return 0 if status.startswith("✅") else 1


if __name__ == "__main__":
    sys.exit(main())
