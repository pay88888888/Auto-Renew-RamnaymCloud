#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RamnaymCloud 免费服务自动续期 (GitHub Actions + SeleniumBase)

按 2026-12-18 手机浏览器手动续期的实际页面文字写的流程:
1. 登录 -> 管理页读 "21h 17m left" 剩余时间
2. 点管理页按钮 "Renew Free for 24 hours" -> blitz-ly 赞助页
3. 赞助页倒计时文字 "Continue unlocks in 20 seconds..."
   静等倒计时走完, 什么都不点; 被广告跳走就重新打开赞助链接重走
4. 倒计时结束自动弹 "Final Sponsored Step" 弹窗
5. Turnstile 自动验证 "正在验证…" -> "成功!" /
   "Verification ready. Continue to renew your hosting."
   没自动过就定位复选框坐标点一下 (每 10 秒一次)
6. 按钮 "Continue & Renew Hosting" 可用后用回车提交
   (鼠标点会被透明广告层截走, 回车绕过)
7. 回管理页确认剩余时间变大 (如 "23h 59m left")

环境变量 (GitHub Secrets):
    USERNAME / PASSWORD   必填
    SERVICE_ID            可选, 默认 2958 (Actions Variables)
    RENEW_WITHIN_HOURS    可选, 默认 7
    FORCE_RENEW           可选, true=不看剩余直接续
    TG_BOT_TOKEN / TG_CHAT_ID 可选
"""

import os
import re
import subprocess
import sys
import time

import requests

BASE_URL = "https://ramnaymcloud.com"
USERNAME = os.environ.get("USERNAME", "").strip()
PASSWORD = os.environ.get("PASSWORD", "").strip()
SERVICE_ID = os.environ.get("SERVICE_ID", "").strip() or "2958"
RENEW_WITHIN_HOURS = float(os.environ.get("RENEW_WITHIN_HOURS") or 7)
FORCE_RENEW = os.environ.get("FORCE_RENEW", "").lower() == "true"
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")


def send_telegram_message(text):
    if not (TG_BOT_TOKEN and TG_CHAT_ID):
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": text}, timeout=15)
    except Exception:
        pass


def js(sb, script, default=None):
    try:
        return sb.execute_script(script)
    except Exception:
        return default


def body_text(sb):
    try:
        return sb.get_text("body")
    except Exception:
        return ""


def remaining_minutes(text):
    m = re.search(r"(\d+)h\s*(\d+)m\s*left", text)
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def remaining_text(text):
    m = re.search(r"\d+h\s*\d+m\s*left", text)
    return m.group(0) if m else ""


def close_extra_tabs(sb):
    try:
        handles = sb.driver.window_handles
        for h in handles[1:]:
            sb.driver.switch_to.window(h)
            sb.driver.close()
        sb.driver.switch_to.window(handles[0])
    except Exception:
        pass


def turnstile_token(sb):
    try:
        return sb.get_attribute(
            'input[name="cf-turnstile-response"]', "value") or ""
    except Exception:
        return js(sb, """
            var el = document.querySelector(
                'input[name="cf-turnstile-response"]');
            return el ? el.value : '';
        """, "") or ""


def click_turnstile(sb):
    """定位 CF 复选框坐标, xdotool 真实鼠标点 (eooce 的法子)。"""
    coords = js(sb, """
        var els = document.querySelectorAll('iframe');
        for (var i = 0; i < els.length; i++) {
            var r = els[i].getBoundingClientRect();
            if ((els[i].src || '').indexOf('challenges.cloudflare.com') >= 0
                && r.width > 50) {
                return {cx: Math.round(r.x + 30),
                        cy: Math.round(r.y + r.height / 2)};
            }
        }
        var box = document.querySelector('.cf-turnstile');
        if (box) {
            var br = box.getBoundingClientRect();
            if (br.width > 50) {
                return {cx: Math.round(br.x + 30),
                        cy: Math.round(br.y + br.height / 2)};
            }
        }
        return null;
    """, None)
    if not coords:
        print("[!] 定位不到 Turnstile 坐标")
        try:
            sb.uc_gui_click_captcha()
        except Exception:
            pass
        return
    wi = js(sb, "return '' + (window.screenX || 0) + '|' + (window.screenY || 0)"
                " + '|' + window.outerHeight + '|' + window.innerHeight;", "")
    parts = str(wi).split("|")
    sx = int(parts[0] or 0) if len(parts) > 0 else 0
    sy = int(parts[1] or 0) if len(parts) > 1 else 0
    bar = (int(parts[2] or 800) - int(parts[3] or 768)) if len(parts) > 3 else 0
    ax, ay = int(coords["cx"]) + sx, int(coords["cy"]) + sy + bar
    print(f"[*] xdotool 点击 Turnstile ({ax}, {ay})")
    try:
        subprocess.run(["xdotool", "mousemove", "--sync", str(ax), str(ay)],
                       timeout=3, stderr=subprocess.DEVNULL)
        time.sleep(0.15)
        subprocess.run(["xdotool", "click", "1"], timeout=2,
                       stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"[!] xdotool 点击失败: {e}")
    time.sleep(3)


def solve_sponsor(sb, timeout=420):
    """赞助页: 等倒计时 -> 弹窗 -> Turnstile -> 回车提交。"""
    sponsor_url = sb.get_current_url()
    start = time.time()
    next_click = 0
    clicks = 0
    reopens = 0
    stage_start = start
    while time.time() - start < timeout:
        if "blitz-ly.com" not in sb.get_current_url():
            print(f"[*] 被广告跳走 ({sb.get_current_url()}), 重新打开赞助链接")
            close_extra_tabs(sb)
            sb.open(sponsor_url)
            time.sleep(3)
            continue
        text = body_text(sb)
        # 倒计时阶段: "Continue unlocks in 20 seconds..."
        m = re.search(r"Continue unlocks in (\d+) seconds", text)
        if m:
            print(f"[*] 页面20秒倒计时: {m.group(1)}")
            time.sleep(2)
            continue
        # 弹窗阶段
        if "Final Sponsored Step" in text:
            token = turnstile_token(sb)
            if "Verification ready" in text or token:
                print(f"[+] Turnstile 已通过 (token 长度 {len(token)}), 回车提交 Continue & Renew Hosting")
                if token:
                    # 直接拿 token 提交完成链接, 不点按钮
                    from urllib.parse import urlparse, parse_qs, unquote
                    q = parse_qs(urlparse(sponsor_url).query)
                    complete = unquote(q.get("url", [""])[0])
                    if complete:
                        print(f"[*] 直接提交完成链接 (token 长度 {len(token)})")
                        js(sb, """
                            var f = document.createElement('form');
                            f.method = 'POST';
                            f.action = arguments[0];
                            var i = document.createElement('input');
                            i.name = 'cf-turnstile-response';
                            i.value = arguments[1];
                            f.appendChild(i);
                            document.body.appendChild(f);
                            f.submit();
                            return 'posted';
                        """, "", complete, token) if False else None
                        # execute_script 带参数
                        try:
                            sb.execute_script("""
                                var f = document.createElement('form');
                                f.method = 'POST';
                                f.action = arguments[0];
                                var i = document.createElement('input');
                                i.name = 'cf-turnstile-response';
                                i.value = arguments[1];
                                f.appendChild(i);
                                document.body.appendChild(f);
                                f.submit();
                            """, complete, token)
                            time.sleep(5)
                            close_extra_tabs(sb)
                            return True
                        except Exception as e:
                            print(f"[!] 直接提交失败: {e}, 改回车")
                done = js(sb, """
                    var btns = document.querySelectorAll('button');
                    for (var i = 0; i < btns.length; i++) {
                        if (btns[i].textContent.indexOf('Continue & Renew') >= 0) {
                            btns[i].disabled = false;
                            btns[i].focus();
                            return 'focused';
                        }
                    }
                    var f = document.querySelector('form');
                    if (f) { f.submit(); return 'form'; }
                    return '';
                """, "")
                if done:
                    try:
                        subprocess.run(["xdotool", "key", "Return"], timeout=2,
                                       stderr=subprocess.DEVNULL)
                    except Exception:
                        pass
                    time.sleep(5)
                    close_extra_tabs(sb)
                    return True
                if time.time() - stage_start > 90:
                    reopens += 1
                    if reopens > 2:
                        print("[!] 重开 2 次按钮仍不可用, 放弃本轮")
                        return False
                    print(f"[!] 提交按钮一直不可用, 第 {reopens} 次重新打开赞助链接重走倒计时")
                    sb.open(sponsor_url)
                    time.sleep(3)
                    stage_start = time.time()
                    continue
                print(f"[!] 提交按钮还不可用 (定位结果 {done!r}), 继续等")
                time.sleep(2)
                continue
            # 还没过: 等自动验证, 10 秒没过点一次复选框
            if time.time() >= next_click:
                clicks += 1
                print(f"[*] 第 {clicks} 次点击 Turnstile")
                click_turnstile(sb)
                close_extra_tabs(sb)
                next_click = time.time() + 10
            time.sleep(2)
            continue
        # 既没倒计时也没弹窗: 等页面加载
        print("[*] 等赞助页加载...")
        time.sleep(2)
    print("[!] 赞助页超时")
    return False


def main():
    if not USERNAME or not PASSWORD:
        print("[!] 缺 USERNAME / PASSWORD")
        return 1
    from seleniumbase import SB
    sb_kwargs = {"uc": True, "headless": False, "agent": UA}
    if os.environ.get("IS_PROXY", "false").lower() == "true":
        proxy = os.environ.get("PROXY_SERVER", "").strip() or "socks5://127.0.0.1:1080"
        print(f"[*] 挂载代理: {proxy}")
        sb_kwargs["proxy"] = proxy
    else:
        print("[*] 未使用代理, 直连访问")

    with SB(**sb_kwargs) as sb:
        # 1) 登录
        sb.open(f"{BASE_URL}/login")
        sb.sleep(3)
        for sel in ('input[name="username"]', 'input[name="email"]',
                    'input[type="text"]'):
            if sb.is_element_visible(sel):
                sb.type(sel, USERNAME)
                break
        sb.type('input[type="password"]', PASSWORD)
        for sel in ('button[type="submit"]', 'button:contains("Login")'):
            try:
                sb.click(sel, timeout=5)
                break
            except Exception:
                continue
        sb.sleep(3)
        if "/login" in sb.get_current_url():
            print("[!] 登录失败")
            send_telegram_message("❌ RamnaymCloud 登录失败")
            return 1
        print("[+] 登录成功")

        # 2) 管理页读剩余时间, 点 Renew Free for 24 hours
        sb.open(f"{BASE_URL}/manage/{SERVICE_ID}")
        sb.sleep(3)
        before_text = remaining_text(body_text(sb))
        before_mins = remaining_minutes(body_text(sb))
        print(f"[*] 续期前: {before_text or '未知'}")
        if (not FORCE_RENEW and before_mins is not None
                and before_mins > RENEW_WITHIN_HOURS * 60):
            print(f"[*] 剩余多于 {RENEW_WITHIN_HOURS:g} 小时, 本次跳过")
            return 0
        clicked = False
        for sel in ('button:contains("Renew Free for 24 hours")',
                    'a:contains("Renew Free for 24 hours")'):
            try:
                sb.click(sel, timeout=10)
                clicked = True
                break
            except Exception:
                continue
        if not clicked:
            print("[!] 管理页没找到 Renew Free for 24 hours 按钮")
            return 1
        print("[*] 已点 Renew Free for 24 hours, 进赞助页")
        sb.sleep(3)
        close_extra_tabs(sb)

        # 3) 赞助页倒计时 + 弹窗 + Turnstile + 提交
        if not solve_sponsor(sb):
            send_telegram_message("❌ RamnaymCloud 续期失败: 赞助页超时")
            return 1

        # 4) 回管理页确认
        sb.open(f"{BASE_URL}/manage/{SERVICE_ID}")
        sb.sleep(3)
        after_text = remaining_text(body_text(sb))
        after_mins = remaining_minutes(body_text(sb))
        print(f"[*] 续期后: {after_text or '未知'}")
        if after_mins is not None and (before_mins is None
                                       or after_mins > before_mins):
            print("[+] 续期成功")
            send_telegram_message(
                f"✅ RamnaymCloud 续期成功: {before_text} -> {after_text}")
            return 0
        print("[!] 剩余时间没变大, 续期可能没成功")
        send_telegram_message(
            f"⚠️ RamnaymCloud 续期未确认: {before_text} -> {after_text}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
