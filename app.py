import os
import re
import sys
import json
import time
import shutil
import subprocess
from datetime import datetime

from seleniumbase import SB


# ============================================================
# 配置：保持原来的账号密码和服务 ID
# ============================================================

USERNAME = os.getenv("USERNAME", "")
PASSWORD = os.getenv("PASSWORD", "")
SERVICE_ID = os.getenv("SERVICE_ID") or "2958"

LOGIN_URL = "https://ramnaymcloud.com/login"
DASHBOARD_URL = "https://ramnaymcloud.com/dashboard"
MANAGE_URL = f"https://ramnaymcloud.com/manage/{SERVICE_ID}"

WAIT_PAGE_SECONDS = 20
WAIT_TURNSTILE_SECONDS = 180

SCREENSHOT = "sponsor.png"
COORDS_FILE = "turnstile_coords.json"


def log(*args):
    print("[*]", *args, flush=True)


def save_screenshot(sb, filename=SCREENSHOT):
    try:
        sb.save_screenshot(filename)
        log("截图已保存:", filename)
    except Exception as e:
        log("截图失败:", str(e))


def save_json(data):
    try:
        with open(COORDS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        log("坐标诊断已保存:", COORDS_FILE)
    except Exception as e:
        log("JSON 保存失败:", str(e))


def remain(sb):
    try:
        body = sb.get_text("body") or ""
        m = re.search(r"(\d+h\s*\d+m\s*left)", body, re.I)
        return m.group(1) if m else "?"
    except Exception:
        return "?"


# ============================================================
# 普通网页元素定位
# 以下两个函数保持原样，不修改按钮定位逻辑
# ============================================================

def find_text_element(sb, text):
    try:
        return sb.driver.execute_script("""
            const target = arguments[0];
            const selector = "a,button,input[type='button'],input[type='submit'],[role='button']";
            const elements = [...document.querySelectorAll(selector)];
            const matches = elements.filter(el => {
                const label = (el.innerText || el.value || el.getAttribute("aria-label") || "").trim();
                const rect = el.getBoundingClientRect();
                const style = window.getComputedStyle(el);
                return label.includes(target) &&
                    rect.width > 0 && rect.height > 0 &&
                    style.display !== "none" && style.visibility !== "hidden" &&
                    !el.disabled && el.getAttribute("aria-disabled") !== "true";
            });
            if (!matches.length) return null;
            const el = matches[0];
            const rect = el.getBoundingClientRect();
            return {
                text: (el.innerText || el.value || "").trim(),
                x: rect.x, y: rect.y,
                width: rect.width, height: rect.height,
                disabled: !!el.disabled,
                tag: el.tagName,
                count: matches.length
            };
        """, text)
    except Exception as ex:
        log("查找异常:", str(ex))
        return None


def click_text(sb, text):
    for attempt in range(10):
        log("系统鼠标点击尝试:", text, attempt + 1)
        if click_normal_button_by_system_mouse(sb, text):
            log("点击按钮:", text, True)
            return True
        log("点击按钮:", text, False)
        sb.sleep(1)
    return False


# ============================================================
# 浏览器窗口信息与系统鼠标工具
# ============================================================

def get_chrome_window():
    if not shutil.which("xdotool"):
        return None

    try:
        result = subprocess.run(
            ["xdotool", "search", "--onlyvisible", "--class", "chrome"],
            capture_output=True,
            text=True,
            timeout=5
        )

        ids = result.stdout.strip().splitlines()
        if not ids:
            return None

        return ids[-1]

    except Exception as e:
        log("查找 Chrome 窗口失败:", str(e))
        return None


def get_window_geometry(window_id):
    if not window_id:
        return None

    try:
        result = subprocess.run(
            ["xdotool", "getwindowgeometry", "--shell", window_id],
            capture_output=True,
            text=True,
            timeout=5
        )

        data = {}

        for line in result.stdout.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                try:
                    data[k] = int(v)
                except ValueError:
                    data[k] = v

        return data

    except Exception as e:
        log("读取窗口尺寸失败:", str(e))
        return None


def system_move_mouse(x, y):
    """
    系统鼠标移动。
    仅用于普通网页区域的坐标诊断。
    不用于点击 Cloudflare 验证框。
    """
    if not shutil.which("xdotool"):
        log("系统没有安装 xdotool")
        return False

    try:
        subprocess.run(
            ["xdotool", "mousemove", str(int(x)), str(int(y))],
            check=True,
            timeout=5
        )
        log("系统鼠标已移动到:", x, y)
        return True

    except Exception as e:
        log("系统鼠标移动失败:", str(e))
        return False


def system_click_normal_button(x, y):
    """
    仅点击已经确认可用的普通网页按钮。
    不用于 Cloudflare 验证框。
    """
    if not shutil.which("xdotool"):
        log("系统没有安装 xdotool")
        return False

    try:
        r1 = subprocess.run(
            ["xdotool", "mousemove", str(int(x)), str(int(y))],
            capture_output=True, text=True, timeout=5
        )
        log("xdotool mousemove rc:", r1.returncode, r1.stderr)
        if r1.returncode != 0:
            log("鼠标移动失败，取消点击")
            return False

        r2 = subprocess.run(
            ["xdotool", "click", "1"],
            capture_output=True, text=True, timeout=5
        )
        log("xdotool click rc:", r2.returncode, r2.stderr)
        if r2.returncode != 0:
            log("系统鼠标点击命令失败")
            return False

        log("系统鼠标点击普通网页按钮:", x, y)
        return True

    except Exception as e:
        log("系统鼠标点击失败:", str(e))
        return False


# ============================================================
# CF 诊断 JS
# 1. 查找 iframe
# 2. 查找开放 Shadow DOM
# 3. 获取元素尺寸
# 4. 输出视口坐标
# ============================================================

TURNSTILE_SCAN_JS = r"""
(() => {
    const results = [];
    const visited = new Set();

    function rectOf(el) {
        const r = el.getBoundingClientRect();

        return {
            x: r.x,
            y: r.y,
            left: r.left,
            top: r.top,
            right: r.right,
            bottom: r.bottom,
            width: r.width,
            height: r.height,
            visible: r.width > 0 && r.height > 0
        };
    }

    function scan(root, path) {
        if (!root || visited.has(root)) return;
        visited.add(root);

        let elements = [];

        try {
            elements = root.querySelectorAll("*");
        } catch (e) {
            return;
        }

        elements.forEach(el => {
            try {
                const tag = el.tagName || "";
                const id = el.id || "";

                const cls = typeof el.className === "string"
                    ? el.className : "";

                const src = el.getAttribute("src") || "";
                const title = el.getAttribute("title") || "";
                const name = el.getAttribute("name") || "";

                const text = (
                    id + " " + cls + " " + src + " " +
                    title + " " + name
                ).toLowerCase();

                const isIframe = tag === "IFRAME";

                const isTurnstile =
                    text.includes("turnstile") ||
                    text.includes("challenges.cloudflare.com") ||
                    text.includes("cf-chl") ||
                    text.includes("cloudflare");

                const isResponse =
                    name === "cf-turnstile-response" ||
                    id.includes("cf-turnstile-response");

                // 所有 iframe 都记录，方便检查页面结构
                if (isIframe || isTurnstile || isResponse) {
                    const rect = rectOf(el);

                    results.push({
                        tag: tag,
                        id: id,
                        className: cls,
                        src: src,
                        title: title,
                        name: name,
                        path: path,
                        isIframe: isIframe,
                        isTurnstile: isTurnstile,
                        isResponse: isResponse,
                        rect: rect,
                        responseValueLength:
                            isResponse ? (el.value || "").length : null
                    });
                }

                // 递归检查开放 Shadow DOM
                if (el.shadowRoot) {
                    scan(
                        el.shadowRoot,
                        path + " > " + tag.toLowerCase() + " > shadowRoot"
                    );
                }

            } catch (e) {}
        });
    }

    scan(document, "document");

    const dpr = window.devicePixelRatio || 1;

    const cfScripts = [...document.scripts]
        .filter(s => (s.src || "").toLowerCase().includes("challenges.cloudflare.com") ||
                     (s.src || "").toLowerCase().includes("turnstile"))
        .map(s => ({
            src: s.src,
            async: !!s.async,
            defer: !!s.defer,
            type: s.type || "",
            readyState: s.readyState || "unknown"
        }));

    const cfResources = performance.getEntriesByType("resource")
        .filter(r => r.name.toLowerCase().includes("challenges.cloudflare.com") ||
                     r.name.toLowerCase().includes("turnstile"))
        .map(r => ({
            name: r.name,
            duration: r.duration,
            transferSize: r.transferSize || 0,
            responseEnd: r.responseEnd
        }));

    const metrics = {
        url: location.href,
        title: document.title,
        readyState: document.readyState,

        innerWidth: window.innerWidth,
        innerHeight: window.innerHeight,

        outerWidth: window.outerWidth,
        outerHeight: window.outerHeight,

        screenX: window.screenX,
        screenY: window.screenY,

        devicePixelRatio: dpr,

        horizontalBrowserBorder:
            (window.outerWidth - window.innerWidth) / 2,

        verticalBrowserOffset:
            window.outerHeight - window.innerHeight,

        screenWidth: screen.width,
        screenHeight: screen.height
    };

    return {
        timestamp: new Date().toISOString(),
        metrics: metrics,
        count: results.length,
        iframeCount: results.filter(x => x.isIframe).length,
        turnstileCount: results.filter(x => x.isTurnstile).length,
        responseCount: results.filter(x => x.isResponse).length,
        inaccessible: results.length === 0,
        turnstileGlobal: typeof window.turnstile,
        turnstileCallback: typeof window.onRamnaymTurnstileLoad,
        cfScripts: cfScripts,
        cfResources: cfResources,
        items: results
    };
})();
"""


# ============================================================
# 计算屏幕坐标
# 注意：这里计算的是候选坐标，不代表已验证准确
# ============================================================

def calculate_screen_coordinates(sb, scan):
    if not scan:
        return scan

    metrics = scan.get("metrics", {})
    items = scan.get("items", [])

    window_id = get_chrome_window()
    geometry = get_window_geometry(window_id)

    scan["system_window"] = {
        "window_id": window_id,
        "geometry": geometry
    }

    if not geometry:
        scan["coordinate_calculation"] = {
            "success": False,
            "reason": "无法读取 Chrome 系统窗口坐标"
        }
        return scan

    dpr = metrics.get("devicePixelRatio", 1) or 1

    outer_width = metrics.get("outerWidth", 0)
    outer_height = metrics.get("outerHeight", 0)
    inner_width = metrics.get("innerWidth", 0)
    inner_height = metrics.get("innerHeight", 0)

    border_x = (outer_width - inner_width) / 2
    border_y = outer_height - inner_height

    window_x = geometry.get("X")
    window_y = geometry.get("Y")

    if window_x is None or window_y is None:
        scan["coordinate_calculation"] = {
            "success": False,
            "reason": "窗口 X/Y 坐标不可用"
        }
        return scan

    calculated = []

    for item in items:
        rect = item.get("rect", {})

        if not rect.get("visible"):
            continue

        center_x = rect["x"] + rect["width"] / 2
        center_y = rect["y"] + rect["height"] / 2

        screen_x = round(
            window_x + border_x * dpr + center_x * dpr
        )

        screen_y = round(
            window_y + border_y * dpr + center_y * dpr
        )

        item["screen_coordinates"] = {
            "center_x": screen_x,
            "center_y": screen_y,
            "calculation": (
                "X11窗口坐标 + 浏览器边框偏移 + "
                "元素视口坐标 × devicePixelRatio"
            )
        }

        calculated.append({
            "tag": item.get("tag"),
            "id": item.get("id"),
            "src": item.get("src"),
            "path": item.get("path"),
            "isIframe": item.get("isIframe"),
            "isTurnstile": item.get("isTurnstile"),
            "x": screen_x,
            "y": screen_y,
            "width": rect.get("width"),
            "height": rect.get("height")
        })

    scan["coordinate_calculation"] = {
        "success": bool(calculated),
        "window_x": window_x,
        "window_y": window_y,
        "devicePixelRatio": dpr,
        "browser_border_x": border_x,
        "browser_border_y": border_y,
        "calculated_items": calculated
    }

    return scan


# ============================================================
# CF 诊断：输出日志、坐标、JSON
# ============================================================

def diagnose_turnstile(sb):
    try:
        result = sb.driver.execute_script("return " + TURNSTILE_SCAN_JS)
        if not isinstance(result, dict):
            log("CF 页面诊断未返回有效数据")
            return None
        result = calculate_screen_coordinates(sb, result)

        save_json(result)

        metrics = result.get("metrics", {})
        calculation = result.get("coordinate_calculation", {})

        log("========== CF 坐标诊断 ==========")
        log("页面:", metrics.get("url"))
        log("页面标题:", metrics.get("title"))
        log("视口尺寸:",
            metrics.get("innerWidth"),
            "x",
            metrics.get("innerHeight"))
        log("DPR:", metrics.get("devicePixelRatio"))

        log("发现元素数量:", result.get("count"))
        log("发现 iframe 数量:", result.get("iframeCount"))
        log("发现 CF 相关元素:", result.get("turnstileCount"))
        log("发现响应字段:", result.get("responseCount"))
        log("Turnstile 全局对象:", result.get("turnstileGlobal"))
        log("页面回调函数:", result.get("turnstileCallback"))
        log("Cloudflare 脚本:", json.dumps(result.get("cfScripts", []), ensure_ascii=False))
        log("Cloudflare 资源加载:", json.dumps(result.get("cfResources", []), ensure_ascii=False))
        log("是否没有发现元素:", result.get("inaccessible"))

        for item in result.get("items", []):
            rect = item.get("rect", {})
            coords = item.get("screen_coordinates", {})

            log(
                "元素:",
                item.get("tag"),
                "ID:",
                item.get("id"),
                "iframe:",
                item.get("isIframe"),
                "CF相关:",
                item.get("isTurnstile"),
                "尺寸:",
                rect.get("width"),
                "x",
                rect.get("height"),
                "视口位置:",
                rect.get("x"),
                rect.get("y"),
                "屏幕候选坐标:",
                coords.get("center_x"),
                coords.get("center_y")
            )

            if item.get("src"):
                log("iframe/src:", item.get("src"))

        log("坐标计算成功:", calculation.get("success"))

        if not calculation.get("success"):
            log("坐标计算原因:", calculation.get("reason"))

        log("================================")

        return result

    except Exception as e:
        log("CF 坐标诊断异常:", str(e))
        return None


# ============================================================
# 普通按钮系统鼠标坐标点击
# 保留原来的按钮定位方式
# ============================================================

def click_normal_button_by_system_mouse(sb, text):
    info = find_text_element(sb, text)

    if not info:
        log("普通按钮不存在:", text)
        return False

    if info.get("disabled"):
        log("普通按钮仍处于禁用状态:", text)
        return False

    scan = sb.driver.execute_script("""
        return {
            dpr: window.devicePixelRatio || 1,
            outerWidth: window.outerWidth,
            outerHeight: window.outerHeight,
            innerWidth: window.innerWidth,
            innerHeight: window.innerHeight
        };
    """)
    if not isinstance(scan, dict):
        log("无法读取浏览器视口参数，取消系统鼠标点击:", text)
        return False

    window_id = get_chrome_window()
    geometry = get_window_geometry(window_id)

    if not geometry:
        log("无法获取浏览器窗口坐标"); return False

    if geometry.get("X") is None or geometry.get("Y") is None:
        log("浏览器窗口缺少 X/Y 坐标，取消点击:", text)
        return False

    dpr = scan.get("dpr", 1) or 1

    border_x = (
        scan["outerWidth"] - scan["innerWidth"]
    ) / 2

    border_y = (
        scan["outerHeight"] - scan["innerHeight"]
    )

    x = round(
        geometry["X"] +
        border_x * dpr +
        (info["x"] + info["width"] / 2) * dpr
    )

    y = round(
        geometry["Y"] +
        border_y * dpr +
        (info["y"] + info["height"] / 2) * dpr
    )

    log("普通按钮视口坐标:", info)
    log("Chrome窗口:", window_id, geometry)
    log("普通按钮系统坐标:", text, "X =", x, "Y =", y)

    return system_click_normal_button(x, y)


# ============================================================
# 页面等待与广告跳转处理
# 保留原来的逻辑
# ============================================================

def wait_page(sb, seconds=WAIT_PAGE_SECONDS):
    try:
        main = sb.driver.current_window_handle
    except Exception:
        main = None
    for i in range(seconds, 0, -1):
        log(f"页面等待倒计时: {i}s")
        try:
            for h in sb.driver.window_handles:
                if main and h != main:
                    sb.driver.switch_to.window(h); sb.driver.close(); log("关闭广告窗口")
            if main:
                sb.driver.switch_to.window(main)
        except Exception as ex:
            log("窗口处理异常:", str(ex))
        sb.sleep(1)


def is_ad_page(sb):
    try:
        url = (sb.get_current_url() or "").lower()
        title = (sb.get_title() or "").lower()
        body = (sb.get_text("body") or "").lower()

        markers = [
            "skip ad",
            "跳过广告",
            "广告倒计时",
            "you are being redirected",
            "advertisement"
        ]

        if any(x in title for x in markers):
            return True

        if any(x in body for x in markers):
            return True

        if "doubleclick.net" in url:
            return True

        return False

    except Exception:
        return False


def wait_renew_page(sb, saved_url):
    wait_page(sb, WAIT_PAGE_SECONDS)

    if is_ad_page(sb):
        log("检测到广告跳转")
        log("重新打开保存的续期页面:", saved_url)

        sb.open(saved_url)
        sb.sleep(3)

        wait_page(sb, WAIT_PAGE_SECONDS)

    log("当前页面:", sb.get_current_url())


# ============================================================
# CF 续期按钮状态
# 保留原来的按钮文字和查找方式
# ============================================================

def get_continue_button_state(sb):
    try:
        return sb.execute_script("""
            (function(){ const buttons = [...document.querySelectorAll('button')];

            const b = buttons.find(x =>
                (x.innerText || '').includes('Continue & Renew')
            );

            if (!b) return null;

            const r = b.getBoundingClientRect();

            return {
                text: b.innerText,
                disabled: !!b.disabled,
                x: r.x,
                y: r.y,
                width: r.width,
                height: r.height,
                visible: r.width > 0 && r.height > 0
            };
            })();
        """)
    except Exception as e:
        log("读取续期按钮状态失败:", str(e))
        return None


# ============================================================
# 登录：保持原有选择器和登录流程
# ============================================================

def login(sb):
    log("打开登录页面")

    sb.uc_open_with_reconnect(LOGIN_URL, 4)
    sb.sleep(3)

    log("输入账号")
    sb.type('input[name="username"]', USERNAME)

    log("输入密码")
    sb.type('input[name="password"]', PASSWORD)

    log("账号已读取:", bool(USERNAME))
    log("密码已读取:", bool(PASSWORD))

    save_screenshot(sb)

    log("点击登录")
    click_text(sb, "Access Console")

    sb.sleep(8)

    log("登录后页面:", sb.get_current_url())
    save_screenshot(sb)

    if "/login" in sb.get_current_url():
        log("登录失败，停止运行")
        sys.exit(1)

    log("登录成功")


# ============================================================
# 主流程
# ============================================================

def main():
    if not USERNAME or not PASSWORD:
        log("缺少 USERNAME 或 PASSWORD 环境变量")
        sys.exit(1)

    log("启动 RamnaymCloud 自动续期")
    log("服务 ID:", SERVICE_ID)

    with SB(
        uc=True,
        headless=False,
        agent="desktop",
        locale_code="zh-CN", chromium_arg="--no-sandbox,--disable-dev-shm-usage,--disable-gpu"
    ) as sb:

        # 1. 登录
        login(sb)

        # 2. 打开 Dashboard
        sb.open(DASHBOARD_URL)
        sb.sleep(3)

        # 3. Manage project
        # 原按钮定位方式不变
        log("点击 Manage project")

        if not click_text(sb, "Manage project"):
            log("没有找到 Manage project")
            save_screenshot(sb)
            sys.exit(1)

        sb.sleep(3)

        before = remain(sb)
        log("续期前剩余时间:", before)

        save_screenshot(sb)

        # 4. Renew Free for 24 hours
        # 原按钮定位方式不变
        log("点击 Renew Free for 24 hours")

        if not click_text(sb, "Renew Free for 24 hours"):
            log("没有找到 Renew Free for 24 hours")
            save_screenshot(sb)
            sys.exit(1)

        sb.sleep(3)

        # 5. 保存续期页面 URL
        saved_url = sb.get_current_url()
        log("保存续期页面:", saved_url)

        # 6. 等待 20 秒，必要时从广告页返回
        wait_renew_page(sb, saved_url)

        save_screenshot(sb)

        # 7. Continue to Renew Hosting
        # 原按钮定位方式不变
        normal_button = find_text_element(
            sb, "Continue to Renew Hosting"
        )

        if normal_button:
            log("发现 Continue to Renew Hosting")
            click_text(sb, "Continue to Renew Hosting")
            sb.sleep(5)
        else:
            log("当前页面没有 Continue to Renew Hosting")
            log("继续检查当前页面")

        save_screenshot(sb)

        # 8. 第一次 CF 诊断
        diagnose_turnstile(sb)

        # 9. 等待真人完成 CF 验证
        log("开始等待 Cloudflare 真人验证")
        log("不会自动点击 Cloudflare 验证框")

        verified = False

        for i in range(WAIT_TURNSTILE_SECONDS):
            state = get_continue_button_state(sb)

            if state:
                log(
                    f"CF 等待 {i}s:",
                    "按钮禁用 =", state.get("disabled"),
                    "按钮尺寸 =",
                    state.get("width"), "x", state.get("height")
                )
            else:
                log(f"CF 等待 {i}s: 尚未找到续期按钮")

            # 每 20 秒重新诊断 iframe、Shadow DOM 和坐标
            if i % 20 == 0:
                log("执行第", i, "秒 CF 页面诊断")
                diagnose_turnstile(sb)
                save_screenshot(sb)

            # 只有真人验证完成、网站按钮解除禁用后才继续
            if state and not state.get("disabled"):
                verified = True
                log("检测到续期按钮已启用")
                break

            sb.sleep(1)

        # 10. 验证未完成
        if not verified:
            log("Cloudflare 验证尚未完成")
            log("停止自动续期，不尝试点击验证框")
            diagnose_turnstile(sb)
            save_screenshot(sb)
            sys.exit(1)

        # 11. 点击网站正常续期按钮
        log("真人验证已通过，点击 Continue & Renew")

        if not click_normal_button_by_system_mouse(
            sb, "Continue & Renew"
        ):
            log("电脑鼠标点击失败，停止续期")
            save_screenshot(sb)
            sys.exit(1)

        sb.sleep(6)

        save_screenshot(sb)

        # 12. 返回管理页面确认续期
        log("返回项目管理页面")
        sb.open(MANAGE_URL)
        sb.sleep(3)

        after = remain(sb)
        log("续期前:", before)
        log("续期后:", after)

        # 13. 最终诊断
        diagnose_turnstile(sb)
        save_screenshot(sb)

        # 14. 判断结果
        match = re.search(r"(\d+)h", after)

        if match and int(match.group(1)) >= 23:
            log("续期成功")
            print("[+] 续期成功")
        else:
            log("续期未确认成功")
            print("[!] 续期未成功或时间未更新")
            sys.exit(1)


if __name__ == "__main__":
    main()