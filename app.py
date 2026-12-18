import os, re, sys, subprocess
from seleniumbase import SB
USERNAME=os.getenv("USERNAME",""); PASSWORD=os.getenv("PASSWORD","")
SERVICE_ID=os.getenv("SERVICE_ID") or "2958"
def remain(sb):
    m=re.search(r"(\d+h\s*\d+m\s*left)", sb.get_text("body") or "")
    return m.group(1) if m else "?"
def click_text(sb,text):
    sb.execute_script(f"var e2=[...document.querySelectorAll('a,button')].find(x=>x.innerText&&x.innerText.includes('{text}')); if(e2)e2.click();")
def main():
    with SB(uc=True, headless=False, agent="desktop", locale_code="zh-CN") as sb:
        sb.uc_open_with_reconnect("https://ramnaymcloud.com/login",4); sb.sleep(3)
        print("[*] 输入账号",flush=True); sb.type('input[name="username"]',USERNAME)
        print("[*] 输入密码",flush=True); sb.type('input[name="password"]',PASSWORD)
        print("[*] 点登录",flush=True); click_text(sb,"Login"); sb.sleep(5)
        print("[*] 登录后页面",sb.get_current_url(),flush=True)
        sb.open("https://ramnaymcloud.com/dashboard"); sb.sleep(3)
        print("[*] 点 Manage project",flush=True); click_text(sb,"Manage project"); sb.sleep(3)
        print("[*] 续期前:",remain(sb),flush=True)
        print("[*] 点 Renew Free for 24 hours",flush=True); click_text(sb,"Renew Free for 24 hours"); sb.sleep(3)
        link=sb.get_current_url(); print("[*] 当前页面链接",link,flush=True)
        for attempt in range(3):
            for i in range(20,0,-1):
                print(f"[*] 页面20秒倒计时: {i}",flush=True); sb.sleep(1)
                if "blitz-ly" not in sb.get_current_url():
                    print("[!] 跳广告，重新打开当前页面",flush=True); sb.open(link); sb.sleep(2); break
            else:
                break
        print("[*] 倒计时结束，加载cf盾",flush=True)
        click_text(sb,"Continue to Renew Hosting"); sb.sleep(3)
        for i in range(30):
            btn=sb.execute_script("return (()=>{var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew')); return b2?{d:b2.disabled}:null;})();")
            print(f"[*] 盾等待 {i}s 按钮={btn}",flush=True)
            if btn and not btn["d"]: break
            sb.sleep(1)
        sb.save_screenshot("sponsor.png")
        pos=sb.execute_script("return (()=>{var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew')); if(!b2)return null; var r=b2.getBoundingClientRect(); return [r.x+60,r.y-70];})();")
        print("[*] 盾坐标",pos,flush=True)
        if pos: subprocess.run(["xdotool","mousemove",str(int(pos[0])),str(int(pos[1])),"click","1"]); sb.sleep(3)
        print("[*] 回车点蓝色按钮续期",flush=True)
        sb.execute_script("var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew')); if(b2)b2.focus();")
        sb.press_keys("body","\n"); sb.sleep(6)
        sb.open(f"https://ramnaymcloud.com/manage/{SERVICE_ID}"); sb.sleep(3)
        r=remain(sb); print("[*] 续期后:",r,flush=True)
        if not r.startswith("23h"): print("[!] 续期未成功"); sys.exit(1)
        print("[+] 续期成功")
if __name__=="__main__": main()
