import os, re, sys, time
from seleniumbase import SB
USERNAME=os.getenv("USERNAME",""); PASSWORD=os.getenv("PASSWORD","")
SERVICE_ID=os.getenv("SERVICE_ID") or "2958"
def remain(sb):
    m=re.search(r"(\d+)h\s*(\d+)m\s*left", sb.get_text("body") or "")
    return f"{m.group(1)}h{m.group(2)}m" if m else "?"
def click_text(sb, text):
    sb.execute_script(f"var e2=[...document.querySelectorAll('a,button')].find(x=>x.innerText&&x.innerText.includes('{text}')); if(e2)e2.click();")
def main():
    with SB(uc=True, headless=False, agent="desktop", locale_code="zh-CN") as sb:
        sb.open("https://ramnaymcloud.com/login"); sb.sleep(3)
        if "login" in sb.get_current_url():
            sb.type('input[name="username"]', USERNAME); sb.type('input[name="password"]', PASSWORD)
            click_text(sb, "Login"); sb.sleep(4)
        sb.open(f"https://ramnaymcloud.com/manage/{SERVICE_ID}"); sb.sleep(3)
        print("[*] 续期前:", remain(sb), flush=True)
        click_text(sb, "Renew Free for 24 hours")
        for i in range(25):
            sb.sleep(1); t=sb.get_text("body") or ""
            m=re.search(r"(\d+)\s*seconds|(\d+)s\b", t)
            if m: print(f"[*] 页面20秒倒计时: {m.group(1) or m.group(2)}", flush=True)
            if "Continue is ready" in t: break
        print("[*] 倒计时结束", flush=True)
        click_text(sb, "Continue to Renew Hosting"); sb.sleep(3)
        for i in range(90):
            t=sb.get_text("body") or ""
            btn=sb.execute_script("return (()=>{var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew')); return b2?{d:b2.disabled}:null;})();")
            print(f"[*] 盾等待 {i}s 按钮={btn}", flush=True)
            if btn and not btn["d"]: break
            sb.sleep(1)
        sb.save_screenshot("sponsor.png")
        sb.execute_script("var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew')); if(b2){b2.focus();}")
        sb.press_keys("body", "\n"); sb.sleep(6)
        sb.open(f"https://ramnaymcloud.com/manage/{SERVICE_ID}"); sb.sleep(3)
        r=remain(sb); print("[*] 续期后:", r, flush=True)
        if not r.startswith("23h"): print("[!] 续期未成功"); sys.exit(1)
        print("[+] 续期成功")
if __name__=="__main__": main()
