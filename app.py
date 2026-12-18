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
UA = "Mozilla/5.0 (Linux; Android 14; MIX 4) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
TOTAL_LIMIT = 600  # 硬上限6分钟, 不再挂1小时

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


def diagnostics(sb):
    """一次打全: 所有iframe/盾容器/按钮的坐标和可见性, 分清是找不到坐标还是盾没渲染"""
    try:
        info = sb.execute_script(
            "(() => { const r=e=>{if(!e)return null;const b=e.getBoundingClientRect();"
            "return {x:Math.round(b.left),y:Math.round(b.top),w:Math.round(b.width),"
            "h:Math.round(b.height),vis:!!(b.width&&b.height)&&getComputedStyle(e).visibility!=='hidden'};};"
            "return {win:[innerWidth,innerHeight],dpr:devicePixelRatio,scroll:[scrollX,scrollY],"
            "iframes:[...document.querySelectorAll('iframe')].map(f=>({src:(f.src||'').slice(0,90),"
            "title:f.title||'',rect:r(f)})),"
            "turnstile:r(document.querySelector('.cf-turnstile,[data-sitekey]')),"
            "tokenInput:!!document.querySelector('input[name=\"cf-turnstile-response\"]'),"
            "btn:(()=>{const b=[...document.querySelectorAll('button')]"
            ".find(x=>x.textContent.includes('Continue & Renew'));"
            "return b?{disabled:b.disabled,rect:r(b)}:null;})()}; })()")
        print(f"[*] 诊断: {info}")
        return info or {}
    except Exception as e:
        print(f"[!] 诊断失败: {e}")
        return {}

def shield_coords(sb):
    """多路找盾坐标: iframe(src/title) -> .cf-turnstile容器 -> data-sitekey元素"""
    try:
        return sb.execute_script(
            "(() => { const cand=[...document.querySelectorAll('iframe')]"
            ".find(x=>(x.src||'').includes('cloudflare')||(x.src||'').includes('turnstile')"
            "||(x.title||'').toLowerCase().includes('cloudflare'))"
            "||document.querySelector('.cf-turnstile,[data-sitekey]');"
            "if(!cand) return '';"
            "cand.scrollIntoView({block:'center'});"
            "const b=cand.getBoundingClientRect();"
            "if(!b.width||!b.height) return '';"
            "return Math.round(b.left+30)+','+Math.round(b.top+b.height/2)"
            "+','+cand.tagName+','+Math.round(b.width)+'x'+Math.round(b.height); })()") or ""
    except Exception as e:
        print(f"[!] 取坐标失败: {e}")
        return ""

def sponsor(sb, sponsor_url, deadline):
    sb.open(sponsor_url); time.sleep(3)
    diag_done=False; modal_since=None; reopens=0; warned=False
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
            if clicked != "enabled" and not warned:
                print("[!] 页面文字有 Verification ready 但按钮disabled/token待查, 按盾未过处理(文字可能是隐藏模板)")
                warned=True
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
            if any(k in text for k in ("验证失败","Verification failed","Security check unavailable")):
                try: sb.save_screenshot("sponsor.png")
                except Exception: pass
                print("[!] 盾转圈失败/感叹号, 日志失败退出"); return False
            print("[*] 盾还没打勾, 获取坐标点复选框")
            if modal_since is None: modal_since=time.time()
            if not diag_done:
                diagnostics(sb); diag_done=True
                try:
                    sb.save_screenshot("sponsor.png")
                    print("[*] 已存截图 sponsor.png(需workflow加upload-artifact才能下载看)")
                except Exception as e:
                    print(f"[!] 截图失败: {e}")
            coords = shield_coords(sb)
            print(f"[*] 盾坐标: {coords or '空(iframe和.cf-turnstile都没找到/不可见)'}")
            try:
                if coords:
                    x, y = coords.split(",")[:2]
                    subprocess.run(["xdotool", "mousemove", x, y, "click", "1"], timeout=5)
                else:
                    rect = sb.execute_script("(()=>{const b=[...document.querySelectorAll('button')].find(e=>e.textContent.includes('Continue'));if(!b)return null;const r=b.getBoundingClientRect();return [Math.round(r.x),Math.round(r.y)]})()")
                    if rect:
                        cx, cy = str(rect[0]+60), str(rect[1]-70)
                        subprocess.run(["xdotool","mousemove",cx,cy,"click","1"],timeout=5)
                        print(f"[*] 按当次截图按钮位置点盾: {cx},{cy}")
                    else:
                        sb.uc_gui_click_captcha()
            except Exception as e:
                print(f"[!] 点盾失败: {e}")
            # 90秒还没token就重开赞助页(最多2次), 不原地空转7分钟
            if time.time()-modal_since > 240 and reopens < 1:
                reopens+=1; modal_since=None; diag_done=False; warned=False
                print(f"[!] 盾120秒没加载, 重开赞助页第{reopens}次")
                sb.open(sponsor_url); time.sleep(3); continue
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
