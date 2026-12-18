import json,os,re,sys,time,traceback
from seleniumbase import SB
USERNAME=os.getenv("USERNAME","").strip();PASSWORD=os.getenv("PASSWORD","")
LOGIN_URL="https://ramnaymcloud.com/login";DASHBOARD_URL="https://ramnaymcloud.com/dashboard";SCREENSHOT="sponsor.png"
def log(*a):print("[*]",*a,flush=True)
def page_url(sb):
 try:return sb.get_current_url()
 except Exception as e:raise RuntimeError("无法通过 CDP 读取当前页面地址") from e
def run_js(sb,expr):
 try:return sb.execute_script(expr)
 except Exception as e:raise RuntimeError("CDP 页面脚本执行失败: "+repr(e)) from e
def click_text(sb,text,timeout=15):
 log("准备定位并点击:",text);deadline=time.monotonic()+timeout;last_error=None
 selectors=['button[type="submit"]','form button','button'] if text=="Access Console" else ['button','a','[role="button"]']
 while time.monotonic()<deadline:
  for selector in selectors:
   try:sb.click(selector,timeout=2);log("CSS 按钮点击成功:",selector);return True
   except Exception as e:last_error=e
  try:
   target=json.dumps(text,ensure_ascii=False)
   script=f"(() => {{const target={target};const nodes=Array.from(document.querySelectorAll('button,a,[role=\"button\"],input[type=\"submit\"]'));const el=nodes.find(n=>{{const label=(n.innerText||n.textContent||n.value||n.getAttribute('aria-label')||'').trim();const s=getComputedStyle(n);const r=n.getBoundingClientRect();return label.includes(target)&&!n.disabled&&n.getAttribute('aria-disabled')!=='true'&&s.visibility!=='hidden'&&s.display!=='none'&&r.width>0&&r.height>0;}});if(!el)return false;el.scrollIntoView({{block:'center'}});el.click();return true;}})()"
   if sb.execute_script(script):log("DOM 文字定位点击成功:",text);return True
  except Exception as e:last_error=e
  sb.sleep(1)
 raise RuntimeError("无法点击页面元素: "+text)
def fill_input(sb,sel,val,label):
 try:sb.click(sel);sb.clear(sel);sb.type(sel,val)
 except Exception as e:raise RuntimeError(f"{label}输入失败，选择器 {sel}: {e!r}") from e
def get_body_text(sb):
 try:return sb.get_text("body") or ""
 except Exception:return run_js(sb,"document.body ? document.body.innerText : ''") or ""
def get_remaining(sb):
 m=re.search(r"(\d+\s*h\s*\d+\s*m\s*left)",get_body_text(sb),re.I);return re.sub(r"\s+"," ",m.group(1)) if m else "未知"
def get_renew_button(sb):
 return run_js(sb,"(() => {const b=Array.from(document.querySelectorAll(\"button,[role='button']\")).find(n=>(n.innerText||'').includes('Continue & Renew'));if(!b)return null;const r=b.getBoundingClientRect();const s=getComputedStyle(b);return{text:(b.innerText||'').trim(),disabled:!!b.disabled||b.getAttribute('aria-disabled')==='true',visible:r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'};})()")
def print_iframe_info(sb):
 frames=run_js(sb,"(() => Array.from(document.querySelectorAll('iframe')).map((f,i)=>{const r=f.getBoundingClientRect();return{index:i,title:f.title||'',src:f.src||'',x:Math.round(r.x),y:Math.round(r.y),width:Math.round(r.width),height:Math.round(r.height)};}))()")
 log("检测到 iframe 数量:",len(frames or []))
 for f in frames or []:log("iframe:",f)
def save_screenshot(sb,name=SCREENSHOT):
 try:sb.save_screenshot(name);log("截图已保存:",name)
 except Exception as e:log("截图保存失败:",repr(e))
def main():
 if not USERNAME or not PASSWORD:raise RuntimeError("GitHub Secrets 未配置 USERNAME 或 PASSWORD")
 log("启动浏览器并打开登录页面")
 with SB(uc=True,headless=False,agent="desktop",locale_code="zh-CN") as sb:
  sb.uc_open_with_reconnect(LOGIN_URL,4);sb.sleep(3);log("登录页:",page_url(sb));log("填写账号密码")
  fill_input(sb,'input[name="username"]',USERNAME,"账号");fill_input(sb,'input[name="password"]',PASSWORD,"密码");save_screenshot(sb)
  click_text(sb,"Access Console",timeout=20);sb.sleep(6);cur=page_url(sb);log("登录后页面:",cur)
  if "/login" in cur.lower():raise RuntimeError("登录后仍停留在登录页面")
  log("打开 Dashboard");sb.open(DASHBOARD_URL);sb.sleep(4);cur=page_url(sb);log("Dashboard 页面:",cur)
  if "/login" in cur.lower():raise RuntimeError("访问 Dashboard 被重定向到登录页")
  log("进入项目管理");click_text(sb,"Manage project",timeout=25);sb.sleep(4);manage_url=page_url(sb);log("项目管理页面:",manage_url)
  before=get_remaining(sb);log("续期前剩余时间:",before)
  log("点击 24 小时续期入口");click_text(sb,"Renew Free for 24 hours",timeout=25);sb.sleep(4);ad_url=page_url(sb);log("续期广告页面:",ad_url)
  if "blitz-ly.com" not in ad_url.lower():save_screenshot(sb);raise RuntimeError("没有进入预期的 Blitz-ly 页面，当前地址: "+ad_url)
  log("等待广告倒计时")
  for r in range(20,0,-1):log("倒计时:",r);sb.sleep(1)
  log("点击继续续期");click_text(sb,"Continue to Renew Hosting",timeout=25);sb.sleep(3)
  log("等待页面自身的 Cloudflare 验证状态");verified=False
  for sec in range(120):
   cur=page_url(sb);btn=get_renew_button(sb);log(f"验证等待 {sec+1}/120 秒:","页面",cur,"按钮",btn)
   if btn and btn.get("visible") and not btn.get("disabled"):verified=True;break
   sb.sleep(1)
  save_screenshot(sb);print_iframe_info(sb)
  if not verified:raise RuntimeError("验证未通过：Continue & Renew 按钮等待 120 秒后仍不可点击。")
  log("按钮已由页面放行，提交续期");click_text(sb,"Continue & Renew",timeout=10);sb.sleep(7);log("提交后的页面:",page_url(sb))
  log("返回项目管理页核对结果");sb.open(manage_url);sb.sleep(5);after=get_remaining(sb);log("续期前:",before);log("续期后:",after)
  if not re.search(r"^(23|24)\s*h",after,re.I):save_screenshot(sb);raise RuntimeError("续期结果未确认，页面剩余时间为: "+after)
  log("续期成功，页面确认剩余时间:",after);save_screenshot(sb)
if __name__=="__main__":
 try:main()
 except Exception as e:print("\n[!] 程序执行失败:",repr(e),flush=True);traceback.print_exc();sys.exit(1)
