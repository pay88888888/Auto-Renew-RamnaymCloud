#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RamnaymCloud 免费服务自动续期 (GitHub Actions + SeleniumBase)

流程: 登录 -> /free-renew/<SERVICE_ID> -> 点 Renew -> 赞助页等待
      -> 等待 Turnstile 正常完成验证 -> Continue & Renew Hosting
      -> 检查续期结果并发送 Telegram 通知

环境变量 (GitHub Secrets):
    USERNAME     必填, RamnaymCloud 用户名或邮箱
    PASSWORD     必填, 登录密码
    SERVICE_ID   可选, 服务 ID (Actions Variables), 默认 2958
    RENEW_WITHIN_HOURS 可选, 剩余不足多少小时才续, 默认 7
    FORCE_RENEW  可选, true=不看剩余时间直接续
    TG_BOT_TOKEN 可选, Telegram Bot Token
    TG_CHAT_ID   可选, Telegram Chat ID

注意:
    本脚本不会自动点击、隐藏或绕过 Cloudflare Turnstile。
    GitHub Actions 的无人值守 runner 通常无法人工点击验证码；
    如果网站要求交互式验证，脚本会等待验证 token，超时后给出诊断日志。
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

TURNSTILE_WAIT_SECONDS = int(os.environ.get("TURNSTILE_WAIT_SECONDS", "180"))


def send_telegram_message(message: str):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        return
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": message},
            timeout=15,
        )
        if not response.ok:
            print(f"[!] TG 通知返回 HTTP {response.status_code}: {response.text[:300]}")
    except Exception as e:
        print(f"[!] TG 通知发送失败: {type(e).__name__}: {e}")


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
    """执行页面 JavaScript；输出异常，避免把真实错误隐藏成笼统的 JS失败。"""
    try:
        return sb.execute_script(script)
    except Exception as e:
        print(f"[JS异常] {type(e).__name__}: {str(e)[:800]}")
        return default


def close_extra_tabs(sb):
    """关闭意外打开的新标签，回到原标签。"""
    try:
        handles = sb.driver.window_handles
        if handles:
            original = handles[0]
            for handle in handles[1:]:
                try:
                    sb.driver.switch_to.window(handle)
                    sb.driver.close()
                except Exception as e:
                    print(f"[调试] 关闭额外标签失败: {e}")
            sb.driver.switch_to.window(original)
    except Exception as e:
        print(f"[调试] 标签页检查失败: {e}")


def get_turnstile_state(sb):
    """读取 Turnstile 的可见状态和 token 状态，不尝试操作验证码。"""
    return js(sb, """
        const fields = Array.from(document.querySelectorAll(
            'input[name="cf-turnstile-response"], textarea[name="cf-turnstile-response"]'
        ));
        const frames = Array.from(document.querySelectorAll('iframe')).map(el => {
            const r = el.getBoundingClientRect();
            return {
                src: (el.src || '').slice(0, 180),
                width: Math.round(r.width),
                height: Math.round(r.height),
                visible: !!(r.width > 0 && r.height > 0)
            };
        });
        const box = document.querySelector('.cf-turnstile');
        return {
            url: location.href,
            readyState: document.readyState,
            turnstileBox: !!box,
            tokenField: fields.length > 0,
            tokenLength: fields.reduce((n, el) => n + ((el.value || '').length), 0),
            frames: frames
        };
    """, None)


def turnstile_token(sb) -> str:
    return js(sb, """
        const el = document.querySelector(
            'input[name="cf-turnstile-response"], textarea[name="cf-turnstile-response"]'
        );
        return el ? (el.value || '') : '';
    """, "") or ""


def parse_countdown(text: str):
    """尽量从页面文字中提取倒计时；提取不到返回 None。"""
    patterns = [
        r"\bwait\s*[:：]?\s*(\d{1,3})\s*(?:seconds?|secs?|s)\b",
        r"\b(\d{1,3})\s*(?:seconds?|secs?)\b",
        r"剩余\s*(\d{1,3})\s*秒",
        r"倒计时\s*[:：]?\s*(\d{1,3})\s*秒",
        r"\b(\d{1,2}):([0-5]\d)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text or "", re.I)
        if match:
            if len(match.groups()) == 2 and match.group(2) is not None:
                return f"{match.group(1)}:{match.group(2)}"
            return match.group(1)
    return None


def page_diagnostics(sb, label="页面诊断"):
    """输出当前 URL、标题、页面状态和部分可见文字，便于定位页面变化。"""
    try:
        url = sb.get_current_url()
    except Exception as e:
        url = f"读取 URL 失败: {e}"
    try:
        title = sb.get_title()
    except Exception as e:
        title = f"读取标题失败: {e}"
    state = get_turnstile_state(sb)
    try:
        body = sb.get_text("body")
    except Exception as e:
        body = f"读取 body 失败: {e}"

    print(f"[*] {label}: URL={url}")
    print(f"[*] 页面标题: {title}")
    print(f"[*] Turnstile 状态: {state}")
    print(f"[*] 页面可见文本(前1000字): {(body or '')[:1000]!r}")


def wait_for_turnstile(sb, timeout=TURNSTILE_WAIT_SECONDS) -> bool:
    """
    等待 Turnstile 正常完成验证。
    不自动点击复选框、不删除遮罩、不伪造 token。
    """
    print(f"[*] 等待 Turnstile 正常验证，最多 {timeout} 秒")
    started = time.time()
    last_report = 0

    while time.time() - started < timeout:
        try:
            current_url = sb.get_current_url()
        except Exception as e:
            print(f"[!] 读取当前 URL 失败: {e}")
            time.sleep(2)
            continue

        # 页面离开赞助域名时，先检查 token；不盲目重新打开或刷新页面。
        token = turnstile_token(sb)
        if token:
            print(f"[+] 检测到 Turnstile token（长度 {len(token)}）")
            return True

        now = time.time()
        if now - last_report >= 10:
            try:
                body = sb.get_text("body")
            except Exception:
                body = ""
            countdown = parse_countdown(body)
            print(
                "[*] 页面倒计时: "
                + (countdown if countdown is not None else "未能从可见文本识别")
            )
            state = get_turnstile_state(sb)
            print(f"[*] 验证控件状态: {state}")
            if countdown is None and not body:
                print(f"[调试] 页面暂时没有可读取的 body 文本；当前 URL: {current_url}")
            last_report = now

        time.sleep(2)

    print("[!] 等待 Turnstile 超时，未检测到验证 token")
    page_diagnostics(sb, "Turnstile 超时诊断")
    return False


def remaining_minutes(page_source: str):
    """从页面解析剩余分钟数，解析不到返回 None。"""
    m = re.search(r"(\d+)\s*h\s*(\d+)\s*m", page_source, re.I)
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
    """剩余时间还多就跳过；解析不到剩余时间时照常尝试续期。"""
    if force or mins is None:
        return True
    return mins <= within_hours * 60


def renew_confirmed(before_mins, after_mins) -> bool:
    """续期后剩余时间必须真的变长，才算成功。"""
    if after_mins is None:
        return False
    if before_mins is None:
        return after_mins >= 20 * 60
    return after_mins > before_mins


def click_continue_and_renew(sb) -> bool:
    """验证 token 已存在后，点击网站自己的 Continue & Renew 按钮。"""
    clicked = js(sb, """
        const buttons = Array.from(document.querySelectorAll('button, input[type="submit"]'));
        const button = buttons.find(el => {
            const text = ((el.innerText || el.value || '')).trim();
            return text.includes('Continue & Renew') && !el.disabled;
        });
        if (button) {
            button.click();
            return 'clicked';
        }
        return '';
    """, "")
    if clicked:
        print("[+] 已提交网站的 Continue & Renew 按钮")
        return True

    # 备用：通过 SeleniumBase 正常点击页面按钮，不提交伪造数据。
    for selector in (
        'button:contains("Continue & Renew")',
        'input[type="submit"][value*="Continue"]',
    ):
        try:
            if sb.is_element_visible(selector):
                sb.click(selector, timeout=5)
                print("[+] 已通过页面按钮提交续期")
                return True
        except Exception:
            continue

    print("[!] 已检测到验证 token，但没有找到可用的 Continue & Renew 按钮")
    page_diagnostics(sb, "提交按钮诊断")
    return False


def main():
    if not USERNAME or not PASSWORD:
        message = "缺少 USERNAME / PASSWORD"
        print(f"[!] {message}")
        send_telegram_message(format_notification("❌ 失败", message))
        return 2

    renew_url = f"{BASE_URL}/free-renew/{SERVICE_ID}"
    status, extra = "❌ 失败", ""

    from seleniumbase import SB

    sb_kwargs = {
        "uc": True,
        "headless": False,
        "agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
    }

    if os.environ.get("IS_PROXY", "false").lower() == "true":
        proxy = os.environ.get("PROXY_SERVER", "").strip() or "http://127.0.0.1:1080"
        print(f"[*] 使用代理: {proxy}")
        sb_kwargs["proxy"] = proxy
    else:
        print("[*] 未使用代理，直连访问")

    with SB(**sb_kwargs) as sb:
        try:
            # 1) 登录
            sb.open(f"{BASE_URL}/login?next=/free-renew/{SERVICE_ID}")
            sb.sleep(3)

            username_selectors = (
                'input[name="username"]',
                'input[name="email"]',
                'input[type="email"]',
                'input[name="login"]',
                'input[type="text"]',
            )
            username_filled = False
            for selector in username_selectors:
                try:
                    if sb.is_element_visible(selector):
                        sb.type(selector, USERNAME)
                        username_filled = True
                        break
                except Exception:
                    continue

            if not username_filled:
                raise RuntimeError("登录页未找到用户名/邮箱输入框")

            sb.type('input[type="password"]', PASSWORD)

            clicked_login = False
            for selector in (
                'button[type="submit"]',
                'input[type="submit"]',
                'button:contains("Login")',
                'button:contains("Sign in")',
                'button:contains("登录")',
            ):
                try:
                    sb.click(selector, timeout=5)
                    clicked_login = True
                    break
                except Exception:
                    continue

            if not clicked_login:
                raise RuntimeError("登录页没找到提交按钮")

            sb.sleep(4)
            if "/login" in sb.get_current_url():
                status, extra = "❌ 登录失败", "检查 USERNAME / PASSWORD，或查看是否出现登录验证"
                print("[!] 登录后仍停留在登录页面")
                page_diagnostics(sb, "登录失败诊断")
                send_telegram_message(format_notification(status, extra))
                return 1

            print("[+] 登录成功")

            # 2) 读取续期前剩余时间
            sb.open(f"{BASE_URL}/manage/{SERVICE_ID}")
            sb.sleep(4)
            before_source = sb.get_page_source()
            before_mins = remaining_minutes(before_source)
            before = extract_remaining(before_source)
            print(f"[*] 续期前: {before or '未知'}")

            if not should_renew(before_mins):
                print(
                    f"[*] 剩余时间多于 {RENEW_WITHIN_HOURS:g} 小时，"
                    "本次跳过（续期会重置时长，不会叠加）"
                )
                return 0

            # 3) 打开续期页并点击网站的 Renew 按钮
            sb.open(renew_url)
            sb.sleep(4)

            clicked = False
            selectors = (
                'button:contains("Renew Free for 24 hours")',
                'a:contains("Renew Free for 24 hours")',
                'button:contains("Renew Free")',
                'a:contains("Renew Free")',
                'button:contains("Renew")',
                'a:contains("Renew")',
            )
            for _ in range(10):
                for selector in selectors:
                    try:
                        if sb.is_element_visible(selector):
                            sb.click(selector, timeout=5)
                            clicked = True
                            break
                    except Exception:
                        continue
                if clicked:
                    break
                sb.sleep(2)

            if not clicked:
                status, extra = "⚠️ 未找到续期按钮", before or "可能仍在冷却期"
                print("[!] 未找到 Renew 按钮")
                page_diagnostics(sb, "续期按钮诊断")
                send_telegram_message(format_notification(status, extra))
                return 1

            print("[*] 已点击 Renew，等待赞助页加载")
            sb.sleep(4)
            close_extra_tabs(sb)

            # 4) 等待正常 Turnstile 验证
            if not wait_for_turnstile(sb, timeout=TURNSTILE_WAIT_SECONDS):
                status = "⚠️ Turnstile 未完成"
                extra = (
                    f"{before or '续期前剩余时间未知'}；"
                    "未检测到验证 token。无人值守 GitHub Actions "
                    "无法替代人工完成交互式验证。"
                )
                send_telegram_message(format_notification(status, extra))
                return 1

            # 5) 有真实 token 后提交网站续期按钮
            if not click_continue_and_renew(sb):
                status, extra = "⚠️ 未能提交续期", before
                send_telegram_message(format_notification(status, extra))
                return 1

            sb.sleep(6)
            close_extra_tabs(sb)

            # 6) 回管理页核对续期结果
            sb.open(f"{BASE_URL}/manage/{SERVICE_ID}")
            sb.sleep(5)
            after_source = sb.get_page_source()
            after_mins = remaining_minutes(after_source)
            after = extract_remaining(after_source)
            print(f"[*] 续期后: {after or '未知'}")

            extra = f"{before or '未知'} -> {after or '未知'}"
            if renew_confirmed(before_mins, after_mins):
                status = "✅ 成功"
            else:
                status = "⚠️ 未确认续上，剩余时间没变长"
                page_diagnostics(sb, "续期结果诊断")
                send_telegram_message(format_notification(status, extra))
                return 1

        except Exception as e:
            print(f"[!] 异常: {type(e).__name__}: {str(e)[:1000]}")
            status, extra = "❌ 异常", f"{type(e).__name__}: {str(e)[:300]}"
            page_diagnostics(sb, "异常现场")

    send_telegram_message(format_notification(status, extra))
    return 0 if status.startswith("✅") else 1


if __name__ == "__main__":
    sys.exit(main())
