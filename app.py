import os
import sys
import time
import logging
from seleniumbase import SB
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

# Configuration
LOGIN_URL = "https://dashboard.blitz.ly/login"  # Assumed login URL
DASHBOARD_URL = "https://dashboard.blitz.ly"
MANAGE_URL_TEMPLATE = "https://dashboard.blitz.ly/manage/{}"

# Selectors (Best guesses based on typical patterns; adjust if needed)
SELECTORS = {
    "login_user": 'input[name="email"], input[name="username"], #email',
    "login_pass": 'input[name="password"], #password',
    "login_submit": 'button[type="submit"], input[type="submit"], button:contains("Login")',
    "manage_link": f'a[href*="/manage/"], button:contains("Manage")',
    "renew_btn": 'button:contains("Renew Free for 24 hours"), a:contains("Renew Free for 24 hours"), button.renew-free',
    "countdown_timer": '.countdown, .timer, [id*="countdown"], [class*="timer"]',
    "continue_locked": 'button:contains("Continue"):disabled, button.locked:contains("Continue")',
    "continue_ready": 'button:contains("Continue"):not(:disabled), button:contains("Continue").ready, a:contains("Continue")',
    "sponsored_modal": '.modal:contains("Sponsored"), .sponsored-step, [class*="sponsor"]',
    "turnstile_iframe": 'iframe[src*="turnstile"], iframe[src*="challenges.cloudflare.com"]',
    "turnstile_checkbox": 'input[type="checkbox"], .cf-turnstile-checkbox',
    "final_renew_btn": 'button:contains("Continue & Renew Hosting"), button:contains("Renew Hosting"), button.final-renew',
    "success_timer": '.timer-success, .countdown-updated, [class*="time-remaining"]',
}

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
log = logging.getLogger(__name__)

def get_env(key, default=None):
    val = os.getenv(key, default)
    if val is None:
        log.error(f"Missing required environment variable: {key}")
        sys.exit(1)
    return val

def wait_and_click(sb, selector, timeout=30, by=By.CSS_SELECTOR, description="element"):
    try:
        log.info(f"Waiting for {description} ({selector})...")
        sb.wait_for_element_clickable(selector, timeout=timeout, by=by)
        sb.click(selector, by=by)
        log.info(f"Clicked {description}.")
        return True
    except TimeoutException:
        log.error(f"Timeout waiting for {description} ({selector})")
        return False

def main():
    username = get_env("USERNAME")
    password = get_env("PASSWORD")
    service_id = get_env("SERVICE_ID", "2958")
    manage_url = MANAGE_URL_TEMPLATE.format(service_id)

    log.info(f"Starting renewal for Service ID: {service_id}")
    log.info(f"Target URL: {manage_url}")

    try:
        with SB(uc=True, agent="desktop", headed=True, incognito=True) as sb:
            # 1. Login
            log.info("Navigating to login page...")
            sb.uc_open_with_reconnect(LOGIN_URL, reconnect_time=4)
            
            log.info("Filling credentials...")
            sb.type(SELECTORS["login_user"], username)
            sb.type(SELECTORS["login_pass"], password)
            
            if not wait_and_click(sb, SELECTORS["login_submit"], description="Login Submit"):
                sb.save_screenshot("login_fail.png")
                sys.exit(1)
            
            # Verify login / Navigate to Dashboard
            sb.wait_for_element_absent(SELECTORS["login_user"], timeout=15)
            log.info("Login successful.")

            # 2. Navigate to Manage Project
            log.info(f"Navigating to Manage page: {manage_url}")
            sb.uc_open_with_reconnect(manage_url, reconnect_time=4)
            
            # 3. Click "Renew Free for 24 hours"
            if not wait_and_click(sb, SELECTORS["renew_btn"], timeout=20, description="Renew Free Button"):
                sb.save_screenshot("renew_btn_not_found.png")
                sys.exit(1)

            # 4. Handle "Continue Locked 20s" -> Countdown
            log.info("Checking for countdown / locked continue button...")
            start_time = time.time()
            countdown_selector = SELECTORS["countdown_timer"]
            
            # Wait for either countdown to appear or continue to become ready
            try:
                # Wait for countdown element to be visible (indicating locked state)
                sb.wait_for_element_visible(countdown_selector, timeout=10)
                log.info("Countdown timer detected. Logging countdown...")
                
                # Log countdown until it disappears or hits 0
                while time.time() - start_time < 120: # Max 2 min safety
                    try:
                        timer_text = sb.get_text(countdown_selector)
                        log.info(f"Countdown: {timer_text.strip()}")
                        if "0" in timer_text and ("m" in timer_text.lower() or "s" in timer_text.lower()) or "ready" in timer_text.lower() or "continue" in timer_text.lower():
                            break
                        # Check if Continue button is enabled
                        if sb.is_element_present(SELECTORS["continue_ready"]):
                            log.info("Continue button became ready.")
                            break
                    except Exception:
                        pass
                    time.sleep(1)
            except TimeoutException:
                log.info("No explicit countdown timer found, checking for Continue button state...")

            # 5. Click "Continue" (when ready)
            log.info("Waiting for Continue button to be enabled...")
            if not wait_and_click(sb, SELECTORS["continue_ready"], timeout=60, description="Continue Button"):
                sb.save_screenshot("continue_fail.png")
                sys.exit(1)

            # 6. Final Sponsored Step Modal / Turnstile
            log.info("Handling Sponsored Step / Turnstile...")
            sb.save_screenshot("sponsor.png") # Requirement: screenshot sponsor.png
            
            # Wait for Turnstile iframe and solve (uc=True handles challenge usually, but we wait for checkbox)
            try:
                sb.wait_for_frame(SELECTORS["turnstile_iframe"], timeout=15)
                log.info("Turnstile iframe found. Switching...")
                sb.switch_to_frame(SELECTORS["turnstile_iframe"])
                
                # Click checkbox via JS or standard click if not auto-solved by UC
                # UC mode often auto-solves, but we ensure interaction.
                sb.wait_for_element_clickable(SELECTORS["turnstile_checkbox"], timeout=20)
                sb.uc_click(SELECTORS["turnstile_checkbox"]) # uc_click is safer for Turnstile
                log.info("Turnstile checkbox clicked.")
                
                # Wait for success token / frame to disappear
                sb.wait_for_element_absent(SELECTORS["turnstile_checkbox"], timeout=30)
                sb.switch_to_default_content()
                log.info("Turnstile solved.")
            except TimeoutException:
                log.warning("Turnstile iframe not found or already solved. Continuing...")
                sb.switch_to_default_content()

            # 7. Click "Continue & Renew Hosting" -> Press Enter, not mouse click
            log.info("Locating final 'Continue & Renew Hosting' button...")
            final_btn_selector = SELECTORS["final_renew_btn"]
            sb.wait_for_element_clickable(final_btn_selector, timeout=30)
            
            # Focus and press Enter
            log.info("Focusing button and pressing Enter key...")
            btn = sb.find_element(final_btn_selector)
            sb.driver.execute_script("arguments[0].focus();", btn)
            btn.send_keys(Keys.ENTER)
            log.info("Enter key pressed on Renew button.")

            # 8. Verify Success: Back manage 23h59m
            log.info("Verifying renewal success (checking for ~23h59m timer)...")
            success = False
            for _ in range(10): # Retry check for up to 20s
                try:
                    # Navigate back to manage page to see updated timer
                    sb.uc_open_with_reconnect(manage_url, reconnect_time=2)
                    timer_text = sb.get_text(SELECTORS["success_timer"])
                    log.info(f"Current Timer Text: {timer_text}")
                    if "23h" in timer_text or "23:59" in timer_text or "24h" in timer_text:
                        success = True
                        break
                except Exception:
                    pass
                time.sleep(2)
            
            if success:
                log.info("SUCCESS: Renewal confirmed. Timer shows ~24 hours.")
                sys.exit(0)
            else:
                log.error("FAIL: Timer did not update to 23h59m after renewal.")
                sb.save_screenshot("verify_fail.png")
                sys.exit(1)

    except Exception as e:
        log.exception(f"Critical failure during execution: {e}")
        try:
            sb.save_screenshot("crash.png")
        except:
            pass
        sys.exit(1)

if __name__ == "__main__":
    main()