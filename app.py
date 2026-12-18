import os, re, sys, traceback
from seleniumbase import SB
USERNAME=os.getenv("USERNAME","");PASSWORD=os.getenv("PASSWORD","")
LOGIN_URL="https://ramnaymcloud.com/login";DASHBOARD_URL="https://ramnaymcloud.com/dashboard";SCREENSHOT="sponsor.png"
def log(*a):print("[*]",*a,flush=True)
def save_screenshot(sb,name=SCREENSHOT):
 try:sb.save_screenshot(name);log("截图已保存:",name)
 except Exception as e:log("截图保存失败:",repr(e))
def check_browser(sb):
 try:return sb.driver.current_url
 except Exception as e:raise RuntimeError("ChromeDriver 浏览器会话已断开") from e
def click_text(sb,text):
 result=sb.execute_script("return (()=>{const t=arguments[0];const el=[...document.querySelectorAll('button,a')].find(x=>x.innerText&&x.innerText.trim().includes(t));if(!el||el.disabled)return false;el.click();return true;})();",text)
 if not result:raise RuntimeError("找不到可点击元素: "+text)
 return True
def get_remaining(sb):
 m=re.search(r"(\d+h\s*\d+m\s*left)",sb.get_text("body") or "");return m.group(1) if m else "未知"
def get_renew_button(sb):
 return sb.execute_script("return (()=>{const b=[...document.querySelectorAll('button')].find(x=>(x.innerText||'').includes('Continue & Renew'));if(!b)return null;return{disabled:b.disabled,text:b.innerText,visible:!!(b.offsetWidth||b.offsetHeight||b.getClientRects().length)};})();")
def print_iframe_info(sb):
 frames=sb.driver.find_elements("tag name","iframe");log("检测到 iframe 数量:",len(frames))
 for i,frame in enumerate(frames):
  try:
   rect=sb.driver.execute_script("const r=arguments[0].getBoundingClientRect();return{x:Math.round(r.x),y:Math.round(r.y),width:Math.round(r.width),height:Math.round(r.height)};",frame);log(f"iframe[{i}]:",rect)
  except Exception as e:log(f"iframe[{i}] 读取失败:",repr(e))
def main():
 if not USERNAME or not PASSWORD:raise RuntimeError("USERNAME 或 PASSWORD 未配置")
 with SB(uc=True,headless=False,agent="desktop",locale_code="zh-CN") as sb:
  log("打开登录页面");sb.uc_open_with_reconnect(LOGIN_URL,4);sb.sleep(3)
  log("输入账号");sb.type('input[name="username"]',USERNAME)
  log("输入密码");sb.type('input[name="password"]',PASSWORD)
  log("账号已读取",bool(USERNAME),"密码已读取",bool(PASSWORD));save_screenshot(sb)
  log("点击登录");click_text(sb,"Access Console");sb.sleep(8)
  url=check_browser(sb);log("登录后页面:",url)
  if "/login" in url:raise RuntimeError("登录失败")
  log("打开 Dashboard");sb.open(DASHBOARD_URL);sb.sleep(3)
  log("进入项目管理");click_text(sb,"Manage project");sb.sleep(3)
  manage_url=check_browser(sb);before=get_remaining(sb);log("续期前:",before)
  log("点击续期");click_text(sb,"Renew Free for 24 hours");sb.sleep(3)
  ad_url=check_browser(sb);log("广告页面:",ad_url)
  if "blitz-ly.com" not in ad_url:raise RuntimeError("没有进入预期的广告页面")
  for i in range(20,0,-1):
   check_browser(sb);log("广告倒计时:",i);sb.sleep(1)
  log("广告倒计时结束");click_text(sb,"Continue to Renew Hosting");sb.sleep(3)
  log("等待 Cloudflare 验证状态");verified=False
  for i in range(120):
   check_browser(sb);btn=get_renew_button(sb);log(f"验证等待 {i}s:",btn)
   if btn and btn["visible"] and not btn["disabled"]:verified=True;break
   sb.sleep(1)
  save_screenshot(sb);print_iframe_info(sb)
  if not verified:
   log("Cloudflare 验证尚未完成");log("按钮仍未解禁，停止续期");save_screenshot(sb);raise RuntimeError("Cloudflare 验证未通过或尚未完成")
  log("验证状态已放行");click_text(sb,"Continue & Renew");log("已提交续期");sb.sleep(6);check_browser(sb)
  sb.open(manage_url);sb.sleep(4);after=get_remaining(sb);log("续期后:",after)
  if not re.match(r"23h|24h",after):save_screenshot(sb);raise RuntimeError("续期结果未确认，当前剩余时间: "+after)
  log("续期成功");save_screenshot(sb)
if __name__=="__main__":
 try:main()
 except Exception as e:print("\n[!] 程序执行失败:",repr(e),flush=True);traceback.print_exc();sys.exit(1)
