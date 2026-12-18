import os,re,sys,subprocess
from seleniumbase import SB
U=os.getenv("USERNAME","");P=os.getenv("PASSWORD","");SID=os.getenv("SERVICE_ID") or "2958"
def log(*a):print("[*]",*a,flush=True)
def remain(sb):
 m=re.search(r"(\d+h\s*\d+m\s*left)",sb.get_text("body") or "");return m.group(1) if m else "?"
def click(sb,t):sb.execute_script(f"var e2=[...document.querySelectorAll('a,button')].find(x=>x.innerText&&x.innerText.includes('{t}'));if(e2)e2.click();")
with SB(uc=True,headless=False,agent="desktop",locale_code="zh-CN") as sb:
 sb.uc_open_with_reconnect("https://ramnaymcloud.com/login",4);sb.sleep(3)
 log("输入账号");sb.type('input[name="username"]',U)
 log("输入密码");sb.type('input[name="password"]',P)
 log("账号已读取",bool(U),"密码已读取",bool(P));sb.save_screenshot("sponsor.png");log("点登录");click(sb,"Access Console");sb.sleep(8);log("登录后页面",sb.get_current_url());sb.save_screenshot("sponsor.png");
 if "/login" in sb.get_current_url(): print("[!] 登录失败", (sb.get_text("body") or "")[:500]); sys.exit(1)
 sb.open("https://ramnaymcloud.com/dashboard");sb.sleep(3)
 log("点 Manage project");click(sb,"Manage project");sb.sleep(3)
 log("续期前:",remain(sb))
 log("点 Renew Free for 24 hours");click(sb,"Renew Free for 24 hours");sb.sleep(3)
 link=sb.get_current_url();log("当前页面链接",link)
 for attempt in range(3):
  for i in range(20,0,-1):
   log(f"页面20秒倒计时: {i}");sb.sleep(1)
   if "blitz-ly" not in sb.get_current_url():log("跳广告，重新打开当前页面");sb.open(link);sb.sleep(2);break
  else:break
 log("倒计时结束，加载cf盾");click(sb,"Continue to Renew Hosting");sb.sleep(3)
 for i in range(30):
  btn=sb.execute_script("return (()=>{var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew'));return b2?{d:b2.disabled}:null;})();")
  log(f"盾等待 {i}s 按钮={btn}")
  if btn and not btn["d"]:break
  sb.sleep(1)
 sb.save_screenshot("sponsor.png")
 frames=sb.driver.find_elements("tag name","iframe");pos=None
 for i,frame in enumerate(frames):
  rect=sb.driver.execute_script("const r=arguments[0].getBoundingClientRect();return{x:Math.round(r.x),y:Math.round(r.y),width:Math.round(r.width),height:Math.round(r.height)};",frame);log(f"iframe[{i}] 坐标:",rect)
  if rect["width"]>200 and rect["height"]>40:pos=[rect["x"]+30,rect["y"]+rect["height"]//2]
 log("盾坐标",pos)
 if pos:subprocess.run(["xdotool","mousemove",str(int(pos[0])),str(int(pos[1])),"click","1"]);sb.sleep(5)
 btn=sb.execute_script("return (()=>{var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew'));return b2?{d:b2.disabled}:null;})();");log("点盾后按钮",btn)
 if not btn or btn["d"]: print("[!] cf验证未通过，停止"); sys.exit(1)
 log("回车点蓝色按钮续期")
 sb.execute_script("var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew'));if(b2)b2.focus();")
 sb.press_keys("body","\n");sb.sleep(6)
 sb.open(f"https://ramnaymcloud.com/manage/{SID}");sb.sleep(3)
 r=remain(sb);log("续期后:",r)
 if not r.startswith("23h"):print("[!] 续期未成功");sys.exit(1)
 print("[+] 续期成功")
