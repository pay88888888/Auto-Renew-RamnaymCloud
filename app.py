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
import subprocess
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


TS_COORDS_JS = """
var els = document.querySelectorAll('iframe');
for (var i = 0; i < els.length; i++) {
    var src = els[i].src || '';
    var r = els[i].getBoundingClientRect();
    if (src.indexOf('challenges.cloudflare.com') >= 0 && r.width > 50) {
        return {cx: Math.round(r.x + 30), cy: Math.round(r.y + r.height / 2)};
    }
}
var box = document.querySelector('.cf-turnstile');
if (box) {
    var br = box.getBoundingClientRect();
    if (br.width > 50) {
        return {cx: Math.round(br.x + 30), cy: Math.round(br.y + br.height / 2)};
    }
}
return null;
"""


def click_turnstile(sb) -> bool:
    """点击 Turnstile 复选框: 先 xdotool 真实鼠标点坐标 (eooce 的法子),
    不行再退到 SeleniumBase UC 的验证码点击。"""
    coords = None
    for _ in range(10):
        coords = js(sb, TS_COORDS_JS, None)
        if coords:
            break
        time.sleep(1)
    if coords:
        try:
            wi = js(sb, "return '' + (window.screenX || 0) + '|' + (window.screenY || 0) + '|' +"
                        " window.outerHeight + '|' + window.innerHeight;", "")
            parts = str(wi).split("|")
            sx, sy = int(parts[0] or 0), int(parts[1] or 0)
            bar = int(parts[2] or 800) - int(parts[3] or 768)
            ax = int(coords["cx"]) + sx
            ay = int(coords["cy"]) + sy + bar
            print(f"[*] xdotool 点击 Turnstile ({ax}, {ay})")
            for cls in ("chrome", "chromium", "Chromium", "Chrome"):
                r = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", cls],
                                   capture_output=True, text=True, timeout=3)
                wids = [w for w in r.stdout.strip().split("\n") if w.strip()]
                if wids:
                    subprocess.run(["xdotool", "windowactivate", "--sync", wids[0]],
                                   timeout=3, stderr=subprocess.DEVNULL)
                    break
            time.sleep(0.2)
            subprocess.run(["xdotool", "mousemove", "--sync", str(ax), str(ay)],
                           timeout=3, stderr=subprocess.DEVNULL)
            time.sleep(0.15)
            subprocess.run(["xdotool", "click", "1"], timeout=2, stderr=subprocess.DEVNULL)
            time.sleep(3)
            return True
        except Exception as e:
            print(f"[!] xdotool 点击失败: {e}")
    else:
        srcs = js(sb, """
            var out = [];
            document.querySelectorAll('iframe').forEach(function(el) {
                var r = el.getBoundingClientRect();
                out.push((el.src || '').slice(0, 60) + ' '
                    + Math.round(r.width) + 'x' + Math.round(r.height));
            });
            var box = document.querySelector('.cf-turnstile');
            return 'cfbox=' + (box ? box.getBoundingClientRect().width : 'none')
                + ' iframes: ' + out.join(' | ');
        """, "JS失败")
        print(f"[!] 定位不到 Turnstile 坐标: {srcs}")
    try:
        sb.uc_gui_click_captcha()
        return True
    except Exception:
        return False


def solve_turnstile(sb, timeout=300) -> bool:
    """赞助页流程: 进度条要连续走完 20 秒才出 CF 盾弹窗。
    期间不能点任何东西 (点/删层都会跳广告, 进度条重置)。
    被广告整页跳走就返回上一页, 进度条重新走。
    弹窗出来后每约 10 秒点一次复选框 (eooce 的法子), 直到拿到 token。"""
    sponsor_url = sb.get_current_url()
    start = time.time()
    quiet_until = time.time() + 30  # 进度条 20 秒 + 弹窗渲染, 静等不动
    next_click = None
    clicks = 0
    while time.time() - start < timeout:
        if "blitz-ly.com" not in sb.get_current_url():
            print(f"[*] 被广告跳走 ({sb.get_current_url()}), 重新访问赞助链接")
            close_extra_tabs(sb)
            sb.open(sponsor_url)
            time.sleep(3)
            quiet_until = time.time() + 30
            next_click = None
            continue
        if turnstile_token(sb):
            print("[+] Turnstile 已通过, 提交续期")
            submitted = js(sb, """
                var btns = document.querySelectorAll('button');
                for (var i = 0; i < btns.length; i++) {
                    if (btns[i].innerText.indexOf('Continue & Renew') >= 0
                        && !btns[i].disabled) {
                        btns[i].click();
                        return 'clicked';
                    }
                }
                var f = document.querySelector(
                    'form:has(input[name="cf-turnstile-response"])');
                if (f) { f.submit(); return 'form-submit'; }
                return '';
            """, "")
            print(f"[*] 提交方式: {submitted or '未找到可提交按钮'}")
            if submitted:
                time.sleep(5)
                close_extra_tabs(sb)
                return True
        now = time.time()
        if now < quiet_until:
            try:
                bt = sb.get_text("body")
                m = re.search(r"wait\s*(\d+)|(\d+)\s*s\b", bt, re.I)
                print("[*] 页面20秒倒计时: "
                      + ((m.group(1) or m.group(2)) if m else "?")
                      + " | " + bt[:200].replace("\n", " "))
            except Exception as e:
                print(f"[*] 页面20秒倒计时: 读失败 {e}")
            time.sleep(2)
            continue
        if next_click is None:
            next_click = now
        if now >= next_click:
            # 弹窗还没出来就继续静等, 别乱点触发广告
            try:
                body_text = sb.get_text("body")
            except Exception:
                body_text = ""
            has_widget = "Final Sponsored Step" in body_text
            if not has_widget:
                m = re.search(r"wait\s*(\d+)|(\d+)\s*s\b", body_text, re.I)
                print("[*] 页面20秒倒计时: "
                      + ((m.group(1) or m.group(2)) if m else "?"))
                quiet_until = now + 15
                next_click = None
                continue
            clicks += 1
            removed = js(sb, """
                var n = 0;
                document.querySelectorAll('body *').forEach(function(el) {
                    var st = getComputedStyle(el);
                    var r = el.getBoundingClientRect();
                    if ((st.position === 'fixed' || st.position === 'absolute')
                        && r.width >= innerWidth * 0.9 && r.height >= innerHeight * 0.9
                        && !el.querySelector('input[name="cf-turnstile-response"]')
                        && el.innerText.trim().length < 50) {
                        el.remove(); n++;
                    }
                });
                return n;
            """, 0)
            print(f"[*] 第 {clicks} 次点击 Turnstile (删广告层 {removed} 个)")
            click_turnstile(sb)
            close_extra_tabs(sb)
            next_click = now + 10
        time.sleep(2)
    print("[!] Turnstile 超时未通过")
    try:
        print(f"[*] 当前页面: {sb.get_current_url()} | {sb.get_title()}")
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

    # 代理: workflow 的 sing-box 步骤会把 IS_PROXY 写进环境,
    # 本地代理默认 http://127.0.0.1:1080 (和 eooce 的 Bothosting 脚本一致)
    sb_kwargs = {
        "uc": True,
        "headless": False,
        "agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0.0.0 Safari/537.36"),
    }
    if os.environ.get("IS_PROXY", "false").lower() == "true":
        proxy = os.environ.get("PROXY_SERVER", "").strip() or "http://127.0.0.1:1080"
        print(f"[*] 挂载代理: {proxy}")
        sb_kwargs["proxy"] = proxy
    else:
        print("[*] 未使用代理, 直连访问")

    with SB(**sb_kwargs) as sb:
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
            print(f"[*] 续期前: {before or '未知'}")
            if not should_renew(before_mins):
                print(f"[*] 剩余还多于 {RENEW_WITHIN_HOURS:g} 小时, 本次跳过")
                return 0

            clicked = False
            # 代理慢时页面可能还没渲染完, 先等按钮出现
            for _ in range(10):
                if sb.is_element_visible('button:contains("Renew Free for 24 hours")') or \
                   sb.is_element_visible('a:contains("Renew Free for 24 hours")'):
                    break
                sb.sleep(2)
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

            # 3) 赞助等待页 (blitz-ly), 进度条静等在 solve_turnstile 里
            print("[*] 已点 Renew Free for 24 hours, 进赞助页")
            sb.sleep(3)
            close_extra_tabs(sb)

            # 4) 过 Turnstile
            if not solve_turnstile(sb, timeout=150):
                status, extra = "⚠️ Turnstile 未通过", before
                send_telegram_message(format_notification(status, extra))
                return 1

            # 5) 如果还没跳回管理页, 再点一次 Continue & Renew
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
            if not continued and "ramnaymcloud.com" not in sb.get_current_url():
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
