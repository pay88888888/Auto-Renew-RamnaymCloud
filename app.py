# Auto Renew RamnaymCloud
# 逻辑(2026-12-18 手机手动验证成功):
# 登录 -> Dashboard 点 Manage project -> 点 Renew Free for 24 hours
# -> 赞助页读20秒倒计时数字打日志, 跳广告直接重开等待页重走
# -> 弹窗 Almost there, 等盾打勾 Verification ready, 按钮变蓝可点
# -> 点 Continue & Renew Hosting(点不了就回车/取token提交)
# -> 跳回管理页, 剩余时间变大才算成功
import os, re, sys, time, subprocess
from urllib.parse import urlparse, parse_qs, unquote
from seleniumbase import SB

USERNAME = os.environ.get("USERNAME") or os.environ.get("RAMNAYM_EMAIL", "")
PASSWORD = os.environ.get("PASSWORD") or os.environ.get("RAMNAYM_PASSWORD", "")
SERVICE_ID = os.environ.get("SERVICE_ID") or os.environ.get("SERVER_ID") or "2958"
FORCE = os.environ.get("FORCE_RENEW", "").lower() == "true"
RENEW_WITHIN = float(os.environ.get("RENEW_WITHIN_HOURS") or "7")
PROXY = os.environ.get("PROXY") or os.environ.get("PROXY_URL", "")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TOTAL_LIMIT = 420

def remaining(text):
    m = re.search(r"(\d+)h\s*(\d+)m\s*left", text or "")
    return int(m.group(1)) + int(m.group(2)) / 60 if m else None

def text_of(sb):
    try:
        return sb.get_text("body") or ""
    except Exception:
        return ""

def js_click_text(sb, needle):
    try:
        return sb.execute_script(
            "(() => { var els=[...document.querySelectorAll('a,button')];"
            f" var el=els.find(x=>x.textContent.includes('{needle}'));"
            " if(el){el.click(); return el.textContent.trim();}"
            " return ''; })()")
    except Exception:
        return ""

def token_of(sb):
    try:
        return sb.execute_script(
            "document.querySelector('input[name=\"cf-turnstile-response\"]')"
            "?.value || ''") or ""
    except Exception:
        return ""

def close_extra(sb):
    try:
        hs = sb.driver.window_handles
        for h in hs[1:]:
            sb.driver.switch_to.window(h); sb.driver.close()
        sb.driver.switch_to.window(hs[0])
    except Exception:
        pass

def sponsor(sb, sponsor_url, deadline):
    sb.open(sponsor_url); time.sleep(3)
    while time.time() < deadline:
        close_extra(sb)
        if "blitz-ly.com" not in sb.get_current_url():
            print("[!] 跳广告, 直接重开等待页")
            sb.open(sponsor_url); time.sleep(3); continue
        text = text_of(sb)
        m = re.search(r"Continue unlocks in (\d+) seconds", text)
        if m:
            print(f"[*] 页面20秒倒计时: {m.group(1)}")
            time.sleep(1); continue
        if "Verification ready" in text:
            # 按钮不是灰色就直接点
            clicked = ""
            try:
                clicked = sb.execute_script(
                    "(() => { var b=[...document.querySelectorAll('button')]"
                    ".find(x=>x.textContent.includes('Continue & Renew'));"
                    " if(b && !b.disabled){b.focus(); return 'enabled';}"
                    " return b ? 'disabled' : 'none'; })()")
            except Exception:
                pass
            print(f"[*] Verification ready, 按钮状态: {clicked}")
            if clicked == "enabled":
                subprocess.run(["xdotool", "key", "Return"], timeout=5)
                print("[*] 回车点 Continue & Renew Hosting")
                time.sleep(5); return True
            tok = token_of(sb)
            print(f"[*] token 长度 {len(tok or '')}")
            if tok:
                q = parse_qs(urlparse(sponsor_url).query)
                complete = unquote(q.get("url", [""])[0])
                if complete:
                    sb.execute_script(
                        "(() => { var f=document.createElement('form');"
                        " f.method='POST';"
                        f" f.action='{complete}';"
                        " var i=document.createElement('input');"
                        " i.name='cf-turnstile-response';"
                        f" i.value='{tok}';"
                        " f.appendChild(i); document.body.appendChild(f);"
                        " f.submit(); })()")
                    time.sleep(5); return True
            print("[*] 盾还没打勾, 获取坐标点复选框")
            try:
                coords = sb.execute_script(
                    "(() => { var f=[...document.querySelectorAll('iframe')]"
                    ".find(x=>x.src.includes('challenges.cloudflare.com'));"
                    " if(!f) return '';"
                    " var r=f.getBoundingClientRect();"
                    " return Math.round(r.left+30)+','+Math.round(r.top+r.height/2); })()")
                print(f"[*] 盾坐标: {coords}")
                if coords:
                    x, y = coords.split(",")
                    subprocess.run(["xdotool", "mousemove", x, y, "click", "1"],
                                   timeout=5)
                else:
                    sb.uc_gui_click_captcha()
            except Exception as e:
                print(f"[!] 点盾失败: {e}")
            time.sleep(5); continue
        if "Almost there" in text or "Final Sponsored Step" in text:
            print("[*] 弹窗已出, 等盾打勾")
            try:
                sb.uc_gui_click_captcha()
            except Exception:
                pass
            time.sleep(5); continue
        print("[*] 等赞助页加载...")
        time.sleep(2)
    return False

def main():
    if not USERNAME or not PASSWORD:
        print("[!] 缺 USERNAME/PASSWORD"); return 1
    kw = dict(uc=True, headless=False, agent=UA)
    if PROXY:
        kw["proxy"] = PROXY; print(f"[*] 挂载代理: {PROXY}")
    with SB(**kw) as sb:
        sb.open("https://ramnaymcloud.com/login")
        sb.type('input[name="username"]', USERNAME)
        sb.type('input[name="password"]', PASSWORD)
        sb.click('button[type="submit"]'); time.sleep(4)
        sb.open("https://ramnaymcloud.com/dashboard"); time.sleep(3)
        print(f"[*] 点 Manage project: {js_click_text(sb, 'Manage project')}")
        time.sleep(3)
        before = remaining(text_of(sb))
        print(f"[*] 续期前: {before}h left")
        if before is not None and before > RENEW_WITHIN and not FORCE:
            print("[*] 还没到续期时间, 跳过"); return 0
        print(f"[*] 点 Renew Free: {js_click_text(sb, 'Renew Free')}")
        time.sleep(4); close_extra(sb)
        sponsor_url = sb.get_current_url()
        print(f"[*] 赞助链接: {sponsor_url[:80]}")
        ok = sponsor(sb, sponsor_url, time.time() + TOTAL_LIMIT)
        sb.open(f"https://ramnaymcloud.com/manage/{SERVICE_ID}")
        time.sleep(3)
        after = remaining(text_of(sb))
        print(f"[*] 续期后: {after}h left")
        if ok and after is not None and (before is None or after > before):
            print("[+] 续期成功"); return 0
        print("[!] 续期未成功"); return 1

if __name__ == "__main__":
    sys.exit(main())
