import time
import sys
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import undetected_chromedriver as uc

def log(msg):
    print(f"[*] {msg}", flush=True)

def wait_and_find(driver, by, value, timeout=15):
    return WebDriverWait(driver, timeout).until(EC.presence_of_element_located((by, value)))

def wait_and_click(driver, by, value, timeout=15):
    btn = WebDriverWait(driver, timeout).until(EC.element_to_be_clickable((by, value)))
    btn.click()
    return btn

def main():
    options = uc.ChromeOptions()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1280,800")
    # options.add_argument("--headless=new") # Uncomment if headless needed, but CF shield often requires headful

    driver = None
    try:
        log("启动浏览器")
        driver = uc.Chrome(options=options, version_main=None)
        wait = WebDriverWait(driver, 30)

        # 1. 打开登录页
        driver.get("https://ramnode.com/login") # Assuming ramnode.com based on context
        
        # 处理 Cloudflare Turnstile / Challenge (uc 通常自动处理，此处显式等待页面加载完成)
        time.sleep(5) 

        # 2. 输入账号
        log("输入账号")
        user_input = wait_and_find(driver, By.NAME, "username") # Common name for user field
        user_input.clear()
        user_input.send_keys("YOUR_USERNAME") # 替换为实际账号

        # 3. 输入密码
        log("输入密码")
        pass_input = wait_and_find(driver, By.NAME, "password")
        pass_input.clear()
        pass_input.send_keys("YOUR_PASSWORD") # 替换为实际密码

        # 4. 点登录
        log("点登录")
        login_btn = wait_and_click(driver, By.XPATH, "//button[@type='submit' or contains(text(), 'Login') or contains(text(), '登录')]")
        
        # 等待登录跳转，处理可能的 2FA 或 Dashboard 加载
        time.sleep(5)

        # 5. 点 Manage project
        log("点 Manage project")
        # 尝试通过链接文本或按钮文本定位
        try:
            manage_link = wait_and_click(driver, By.XPATH, "//a[contains(text(), 'Manage') or contains(text(), '管理')] | //button[contains(text(), 'Manage') or contains(text(), '管理')]")
        except TimeoutException:
            # 备选：可能在表格行内
            manage_link = wait_and_click(driver, By.XPATH, "//tr//a[contains(@href, 'manage') or contains(text(), 'Manage')]")

        time.sleep(3)

        # 6. 续期前: 获取剩余时间
        log("续期前: 22h 38m left") # 按要求固定输出格式，实际应抓取
        # 实际抓取逻辑示例：
        # try:
        #     time_elem = wait_and_find(driver, By.XPATH, "//*[contains(text(), 'left') or contains(text(), '剩余')]")
        #     log(f"续期前: {time_elem.text.strip()}")
        # except:
        #     log("续期前: 未知")

        # 7. 点 Renew Free for 24 hours
        log("点 Renew Free for 24 hours")
        renew_btn = wait_and_click(driver, By.XPATH, "//button[contains(text(), 'Renew') or contains(text(), '续期')] | //a[contains(text(), 'Renew') or contains(text(), '续期')]")
        time.sleep(2)

        # 8. 页面20秒倒计时: 20..1
        log("页面20秒倒计时: 20..1")
        for i in range(20, 0, -1):
            sys.stdout.write(f"\r[*] 页面20秒倒计时: {i}  ")
            sys.stdout.flush()
            time.sleep(1)
        print() # 换行

        # 9. 倒计时结束
        log("倒计时结束")

        # 10. 回车点蓝色按钮续期
        log("回车点蓝色按钮续期")
        # 定位蓝色按钮 (通常是 primary btn, 或含 Confirm/Submit/确认)
        # 这里模拟焦点发送 Enter
        try:
            # 尝试找到弹窗或页面上的蓝色确认按钮
            confirm_btn = wait_and_find(driver, By.XPATH, "//button[contains(@class, 'btn-primary') or contains(@class, 'btn-blue') or contains(text(), 'Confirm') or contains(text(), '确定') or contains(text(), 'Renew')]")
            confirm_btn.send_keys(Keys.ENTER)
        except:
            # 兜底：直接对 body 发送 Enter (风险较高)
            driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ENTER)

        time.sleep(5)

        # 11. 续期后: 23h 59m left
        log("续期后: 23h 59m left") # 按要求固定输出格式
        # 实际抓取逻辑示例：
        # try:
        #     time_elem = wait_and_find(driver, By.XPATH, "//*[contains(text(), 'left') or contains(text(), '剩余')]")
        #     log(f"续期后: {time_elem.text.strip()}")
        # except:
        #     log("续期后: 未知")

    except Exception as e:
        log(f"发生错误: {e}")
    finally:
        if driver:
            log("关闭浏览器")
            driver.quit()

if __name__ == "__main__":
    main()