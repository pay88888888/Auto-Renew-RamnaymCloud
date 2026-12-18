import os, re, sys, time, requests, subprocess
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
        print("[*] 输入账号",flush=True); print("[*] 输入密码",flush=True); print("[*] 点登录",flush=True)
        sess=requests.Session(); r=sess.get("https://ramnaymcloud.com/login",timeout=20)
        csrf=re.search(r'name="csrf_token" value="([^"]+)"',r.text)
        sess.post("https://ramnaymcloud.com/login",data={"csrf_token":csrf.group(1) if csrf else "","username":USERNAME,"password":PASSWORD,"remember":"on"},timeout=20)
        sb.open("https://ramnaymcloud.com/"); sb.sleep(2)
        for c in sess.cookies: 
            try: sb.driver.add_cookie({"name":c.name,"value":c.value,"domain":"ramnaymcloud.com","path":"/"})
            except Exception: pass
        print("[*] 登录完成",sess.cookies.get_dict().keys(),flush=True)
        sb.open(f"https://ramnaymcloud.com/manage/{SERVICE_ID}"); sb.sleep(3)
        print("[*] 页面",sb.get_current_url(),flush=True); print("[*] 续期前:", remain(sb), flush=True)
        print("[*] 点 Renew Free for 24 hours",flush=True); click_text(sb, "Renew Free for 24 hours")
        for i in range(20,0,-1):
            print(f"[*] 页面20秒倒计时: {i}",flush=True); sb.sleep(1)
        print("[*] 倒计时结束", flush=True)
        click_text(sb, "Continue to Renew Hosting"); sb.sleep(3)
        for i in range(30):
            t=sb.get_text("body") or ""
            btn=sb.execute_script("return (()=>{var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew')); return b2?{d:b2.disabled}:null;})();")
            print(f"[*] 盾等待 {i}s 按钮={btn}", flush=True)
            if btn and not btn["d"]: break
            sb.sleep(1)
        sb.save_screenshot("sponsor.png")
        pos=sb.execute_script("return (()=>{var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew')); if(!b2)return null; var r=b2.getBoundingClientRect(); return [r.x+60,r.y-70];})();")
        print("[*] 盾坐标",pos,flush=True)
        if pos: subprocess.run(["xdotool","mousemove",str(int(pos[0])),str(int(pos[1])),"click","1"])
        sb.sleep(3)
        sb.execute_script("var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew')); if(b2){b2.focus();}")
        sb.press_keys("body", "\n"); sb.sleep(6)
        sb.open(f"https://ramnaymcloud.com/manage/{SERVICE_ID}"); sb.sleep(3)
        r=remain(sb); print("[*] 续期后:", r, flush=True)
        if not r.startswith("23h"): print("[!] 续期未成功"); sys.exit(1)
        print("[+] 续期成功")
if __name__=="__main__": main()
