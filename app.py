import os,re,sys,subprocess,json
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
 log("账号已读取",bool(U),"密码已读取",bool(P));sb.save_screenshot("sponsor.png");log("点登录");click(sb,"Access Console");sb.sleep(8);log("登录后页面",sb.get_current_url());sb.save_screenshot("sponsor.png")
 if "/login" in sb.get_current_url():print("[!] 登录失败");sys.exit(1)
 sb.open("https://ramnaymcloud.com/dashboard");sb.sleep(3)
 log("点 Manage project");click(sb,"Manage project");sb.sleep(3)
 log("续期前:",remain(sb))
 log("点 Renew Free for 24 hours");click(sb,"Renew Free for 24 hours");sb.sleep(3)
 link=sb.get_current_url();log("当前页面链接",link)
 for i in range(20,0,-1):log(f"页面20秒倒计时: {i}");sb.sleep(1)
 log("倒计时结束，加载cf盾");click(sb,"Continue to Renew Hosting");sb.sleep(5);log("盾坐标诊断不可访问标记",sb.execute_script("return (()=>{var out=[];function scan(r){r.querySelectorAll('iframe,.cf-turnstile').forEach(e=>{var b=e.getBoundingClientRect();out.push({tag:e.tagName,x:b.x,y:b.y,w:b.width,h:b.height})});r.querySelectorAll('*').forEach(e=>{if(e.shadowRoot)scan(e.shadowRoot)})}scan(document);return out;})();"))
 for i in range(120):
  btn=sb.execute_script("return (()=>{var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew'));return b2?{d:b2.disabled}:null;})();")
  log(f"盾等待 {i}s 按钮={btn}")
  if btn and not btn["d"]:break
  sb.sleep(1)
 sb.save_screenshot("sponsor.png");open("turnstile_coords.json","w").write(json.dumps(sb.execute_script("return (()=>{var out=[];function scan(r){r.querySelectorAll('iframe,.cf-turnstile').forEach(e=>{var b=e.getBoundingClientRect();out.push({tag:e.tagName,src:e.src||'',title:e.title||'',x:b.x,y:b.y,w:b.width,h:b.height,visible:b.width>0})});r.querySelectorAll('*').forEach(e=>{if(e.shadowRoot)scan(e.shadowRoot)})}scan(document);return{inaccessible:!out.length,items:out,innerWidth:innerWidth,innerHeight:innerHeight,screenX:screenX,screenY:screenY};})();")))
 if not btn or btn["d"]:print("[!] cf验证未通过，停止");sys.exit(1)
 log("回车点蓝色按钮续期")
 sb.execute_script("var b2=[...document.querySelectorAll('button')].find(x=>x.innerText.includes('Continue & Renew'));if(b2)b2.focus();")
 sb.press_keys("body","\n");sb.sleep(6)
 sb.open(f"https://ramnaymcloud.com/manage/{SID}");sb.sleep(3)
 r=remain(sb);log("续期后:",r)
 if not r.startswith("23h"):print("[!] 续期未成功");sys.exit(1)
 print("[+] 续期成功")
