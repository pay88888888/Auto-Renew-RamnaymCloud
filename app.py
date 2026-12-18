# Auto Renew RamnaymCloud
# 成功流程(2026-12-18 手机手动验证):
# 登录 -> 管理页点 Renew Free for 24 hours -> 赞助页等20秒倒计时
# -> Final Sponsored Step 弹窗 -> Turnstile 成功! + Verification ready
# -> 取 cf-turnstile-response 直接 POST 完成链接 -> 剩余时间重置约24h
# 跳广告: 直接重开赞助链接重走倒计时, 不返回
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
MANAGE = f"https://ramnaymcloud.com/manage/{SERVICE_ID}"
TOTAL_LIMIT = 420  # 总上限秒, 防无限循环

def remaining_hours(text):
    m = re.search(r"(\d+)h\s*(\d+)m\s*left", text or "")
    return int(m.group(1)) + int(m.group(2)) / 60 if m else None

def body_text(sb):
    try:
        return sb.get_text("body") or ""
    except Exception:
        return ""

def token_value(sb):
    try:
        v = sb.execute_script(
            "document.querySelector('input[name=\"cf-turnstile-response\"]')"
            "?.value || ''")
        if v:
            return v
    except Exception:
        pass
    try:
        return sb.get_attribute(
            'input[name="cf-turnstile-response"]', "value") or ""
    except Exception:
        return ""

def close_extra(sb):
    try:
        handles = sb.driver.window_handles
        for h in handles[1:]:
            sb.driver.switch_to.window(h)
            sb.driver.close()
        sb.driver.switch_to.window(handles[0])
    except Exception:
        pass

def sponsor_flow(sb, sponsor_url, deadline):
    """走一轮: 倒计时 -> 弹窗 -> 过盾 -> 提交。成功返回 True。"""
    sb.open(sponsor_url)
    time.sleep(3)
    while time.time() < deadline:
        close_extra(sb)
        url = sb.get_current_url()
        if "blitz-ly.com" not in url:
            print(f"[!] 跳广告了 ({url[:60]}), 重开赞助链接")
            sb.open(sponsor_url)
            time.sleep(3)
            continue
        text = body_text(sb)
        m = re.search(r"Continue unlocks in (\d+) seconds", text)
        if m:
            print(f"[*] 页面20秒倒计时: {m.group(1)}")
            time.sleep(1)
            continue
        if "Verification ready" in text:
            tok = ""
            for _ in range(30):
                tok = token_value(sb)
                if tok:
                    break
                time.sleep(1)
            print(f"[+] 盾已过 Verification ready, token 长度 {len(tok)}")
            q = parse_qs(urlparse(sponsor_url).query)
            complete = unquote(q.get("url", [""])[0])
            if tok and complete:
                print("[*] 直接提交 token 到完成链接")
                sb.execute_script("""
                    var f=document.createElement('form');
                    f.method='POST'; f.action=arguments[0];
                    var i=document.createElement('input');
                    i.name='cf-turnstile-response'; i.value=arguments[1];
                    f.appendChild(i); document.body.appendChild(f); f.submit();
                """, complete, tok)
                time.sleep(5)
                return True
            # 按钮可点就直接点按钮
            try:
                clicked = sb.execute_script("""
                    (() => {
                      var b=[...document.querySelectorAll('button')]
                        .find(x=>x.textContent.includes('Continue & Renew'));
                      if(b && !b.disabled){b.click(); return 1;}
                      return 0;
                    })()
                """)
                if clicked:
                    print("[*] 按钮可点, 直接点击 Continue & Renew Hosting")
                    time.sleep(5)
                    return True
            except Exception as e:
                print(f"[!] 点按钮失败: {e}")
            print("[!] token 0 且按钮不可点, 点盾复选框再等")
            try:
                sb.uc_gui_click_captcha()
            except Exception:
                pass
            time.sleep(5)
            continue
            # token 还没取到, 聚焦按钮回车
            try:
                sb.execute_script("""
                    var b=[...document.querySelectorAll('button')]
                      .find(x=>x.textContent.includes('Continue & Renew'));
                    if(b){b.disabled=false;b.focus();}
                """)
                subprocess.run(["xdotool", "key", "Return"], timeout=5)
                time.sleep(5)
                return True
            except Exception as e:
                print(f"[!] 回车提交失败: {e}")
                time.sleep(2)
                continue
        if "Final Sponsored Step" in text or "Almost there" in text:
            print("[*] 弹窗已出, 点盾复选框")
            try:
                sb.uc_gui_click_captcha()
            except Exception as e:
                print(f"[!] 点盾失败: {e}")
            time.sleep(5)
            continue
        print("[*] 等赞助页加载...")
        time.sleep(2)
    return False

def main():
    if not USERNAME or not PASSWORD:
        print("[!] 缺 USERNAME/PASSWORD"); return 1
    kw = dict(uc=True, headless=False, agent=UA)
    if PROXY:
        kw["proxy"] = PROXY
        print(f"[*] 挂载代理: {PROXY}")
    with SB(**kw) as sb:
        sb.open("https://ramnaymcloud.com/login")
        sb.type('input[name="username"]', USERNAME)
        sb.type('input[name="password"]', PASSWORD)
        sb.click('button[type="submit"]')
        time.sleep(4)
        # 先点 Manage project 进管理页
        try:
            sb.execute_script("""
                (() => {
                  var els=[...document.querySelectorAll('a,button')];
                  var el=els.find(x=>x.textContent.includes('Manage project'));
                  if(el){el.click(); return 1;}
                  return 0;
                })()
            """)
            time.sleep(3)
        except Exception:
            pass
        sb.open(MANAGE)
        time.sleep(3)
        before = remaining_hours(body_text(sb))
        print(f"[*] 续期前: {before}h left" if before is not None
              else "[!] 没读到剩余时间")
        if before is not None and before > RENEW_WITHIN and not FORCE:
            print("[*] 还没到续期时间, 跳过"); return 0
        clicked = sb.execute_script("""
            (() => {
              var els=[...document.querySelectorAll('a,button')];
              var el=els.find(x=>x.textContent.includes('Renew Free'));
              if(el){el.click(); return el.textContent.trim();}
              return '';
            })()
        """)
        print(f"[*] 点续期按钮: {clicked}")
        if not clicked:
            sb.open(f"https://ramnaymcloud.com/free-renew/{SERVICE_ID}")
        time.sleep(4)
        close_extra(sb)
        sponsor_url = sb.get_current_url()
        print(f"[*] 赞助链接: {sponsor_url[:80]}")
        ok = sponsor_flow(sb, sponsor_url, time.time() + TOTAL_LIMIT)
        sb.open(MANAGE)
        time.sleep(3)
        after = remaining_hours(body_text(sb))
        print(f"[*] 续期后: {after}h left")
        if ok and after is not None and (before is None or after > before):
            print("[+] 续期成功"); return 0
        print("[!] 续期未成功"); return 1

if __name__ == "__main__":
    sys.exit(main())
