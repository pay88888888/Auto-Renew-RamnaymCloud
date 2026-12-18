import os
import time
import re
import logging
from seleniumbase import SB

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def run_renewal():
    username = os.getenv("USERNAME")
    password = os.getenv("PASSWORD")
    if not username or not password:
        logger.error("USERNAME and PASSWORD environment variables must be set.")
        return

    # Desktop User Agent (Chrome on Windows)
    user_agent = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    )

    with SB(uc=True, headless=False, agent=user_agent, maximize_window=True) as sb:
        try:
            # 1. Login
            logger.info("Navigating to login page...")
            sb.uc_open_with_reconnect("https://ramnaymcloud.com/login", 4)
            
            logger.info("Filling credentials...")
            sb.uc_gui_click_xpath("//input[@name='email' or @name='username' or @id='email' or @id='username']")
            sb.uc_gui_type(username)
            sb.uc_gui_click_xpath("//input[@name='password' or @id='password']")
            sb.uc_gui_type(password)
            
            logger.info("Clicking Login...")
            sb.uc_gui_click_xpath("//button[contains(., 'Login') or contains(., 'Sign In')] | //input[@type='submit']")
            sb.sleep(3)

            # 2. Dashboard -> Manage Project
            logger.info("Navigating to Manage Project...")
            sb.uc_click_xpath("//a[contains(., 'Manage') or contains(., 'Dashboard')] | //button[contains(., 'Manage')]")
            sb.sleep(2)
            
            # Handle potential project list, click first "Manage" or similar
            try:
                sb.uc_click_xpath("(//a[contains(., 'Manage') or contains(., 'Control Panel')])[1]")
                sb.sleep(3)
            except Exception:
                logger.info("Already on project detail or single project view.")

            # 3. Read time left (e.g., "22h38m left")
            logger.info("Reading time remaining...")
            time_left_text = ""
            try:
                # Generic selector for time remaining patterns
                el = sb.find_element("xpath", "//*[contains(text(), 'h') and contains(text(), 'm') and (contains(text(), 'left') or contains(text(), 'Remaining') or contains(text(), 'Expire'))]")
                time_left_text = el.text
            except Exception:
                # Fallback: search body text
                body_text = sb.get_text("body")
                match = re.search(r'(\d+h\d+m\s*(?:left|remaining))', body_text, re.I)
                if match:
                    time_left_text = match.group(1)
            
            logger.info(f"Time Remaining: {time_left_text.strip() if time_left_text else 'Not Found'}")

            # 4. Click "Renew Free for 24 hours"
            logger.info("Clicking 'Renew Free for 24 hours'...")
            sb.uc_click_xpath("//button[contains(., 'Renew Free') or contains(., 'Renew for 24')] | //a[contains(., 'Renew Free')]")
            sb.sleep(3)

            # 5. Handle blitz-ly link (Countdown 20s)
            logger.info("Handling blitz-ly countdown...")
            # Switch to new tab if opened
            if len(sb.driver.window_handles) > 1:
                sb.switch_to_window(1)
            
            sb.uc_switch_to_frame('xpath://iframe[contains(@src, "blitz-ly") or contains(@src, "shortener")]')
            
            # Wait for countdown timer element (usually a span/div with numbers)
            countdown_selector = "xpath://span[contains(@id, 'timer') or contains(@class, 'timer') or contains(@class, 'countdown')] | //div[contains(@id, 'timer')]"
            
            # Log 20..1
            for i in range(20, 0, -1):
                try:
                    # Try to read actual timer text to sync
                    timer_text = sb.get_text(countdown_selector)
                    nums = re.findall(r'\d+', timer_text)
                    if nums:
                        current_val = int(nums[0])
                        logger.info(f"Countdown: {current_val}")
                    else:
                        logger.info(f"Countdown: {i}")
                except Exception:
                    logger.info(f"Countdown: {i}")
                sb.sleep(1)
            
            # Click "Continue" / "Get Link" after countdown
            logger.info("Clicking continue after countdown...")
            sb.uc_click_xpath("//button[contains(., 'Continue') or contains(., 'Get Link') or contains(., 'Proceed')] | //a[contains(., 'Continue')]")
            sb.sleep(3)
            sb.uc_switch_to_default_content()

            # 6. Ad jump: Reopen link (often redirects to destination after ad)
            logger.info("Handling ad jump / reopening link...")
            # Close ad tabs if any
            main_handle = sb.driver.window_handles[0]
            for handle in sb.driver.window_handles[1:]:
                sb.switch_to_window(handle)
                if "blitz-ly" in sb.get_current_url() or "ads" in sb.get_current_url() or "shortener" in sb.get_current_url():
                    sb.driver.close()
            sb.switch_to_window(main_handle)
            
            # If stuck on intermediate page, refresh/navigate to current URL to force redirect
            sb.driver.refresh()
            sb.sleep(5)

            # 7. Click "Continue to Renew Hosting"
            logger.info("Clicking 'Continue to Renew Hosting'...")
            sb.uc_click_xpath("//button[contains(., 'Continue to Renew') or contains(., 'Renew Hosting')] | //a[contains(., 'Continue to Renew')]")
            sb.sleep(3)

            # 8. Handle Turnstile (Cloudflare Challenge)
            logger.info("Handling Turnstile Challenge...")
            # uc_mode with reconnect usually handles this automatically on the initial load,
            # but if it appears inside a flow, we wait for the checkbox/iframe.
            try:
                # Wait for Turnstile iframe and click checkbox via UC
                sb.uc_click_xpath("//iframe[contains(@src, 'challenges.cloudflare.com')]")
                sb.sleep(5) # Wait for challenge solve
                logger.info("Turnstile interaction attempted.")
            except Exception:
                logger.info("No visible Turnstile iframe found or already solved.")

            # 9. Click Blue "Continue & Renew Hosting"
            logger.info("Clicking final 'Continue & Renew Hosting'...")
            # Usually a distinct blue button
            sb.uc_click_xpath("//button[contains(@class, 'btn-primary') or contains(@class, 'btn-blue') or contains(@style, 'blue') or contains(., 'Continue & Renew')] | //a[contains(., 'Continue & Renew')]")
            sb.sleep(5)

            # 10. Verify "23h" (Success)
            logger.info("Verifying renewal success (23h)...")
            sb.sleep(3) # Allow UI to update
            success = False
            body_text = sb.get_text("body")
            if "23h" in body_text or "24h" in body_text or "Successfully renewed" in body_text:
                success = True
                logger.info("SUCCESS: Renewal verified (23h/24h found).")
            else:
                # Check specific time element again
                try:
                    el = sb.find_element("xpath", "//*[contains(text(), '23h') or contains(text(), '24h')]")
                    if el:
                        success = True
                        logger.info(f"SUCCESS: Found element with text: {el.text}")
                except Exception:
                    pass
            
            if not success:
                logger.error("FAILURE: Renewal verification failed. '23h' not found.")
                logger.debug(f"Page source snippet: {sb.get_page_source()[:2000]}")

        except Exception as e:
            logger.exception(f"Critical error during automation: {e}")
        finally:
            logger.info("Script finished. Browser will close.")
            sb.sleep(2)

if __name__ == "__main__":
    run_renewal()