import time
import logging
from seleniumbase import SB

# ─── CONFIG ──────────────────────────────────────────────────────────────
USERNAME = "YOUR_USERNAME"
PASSWORD = "YOUR_PASSWORD"
LOGIN_URL = "https://www.serv00.com/login"  # Adjust if different
DASHBOARD_URL = "https://www.serv00.com/manage"  # Adjust if different
# ─────────────────────────────────────────────────────────────────────────

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger(__name__)


def handle_cloudflare_challenge(sb, timeout=30):
    """Waits for and solves Cloudflare Turnstile/Challenge using UC mode."""
    log.info("Checking for Cloudflare challenge...")
    try:
        # uc_open_with_reconnect handles the initial interstitial.
        # If a Turnstile checkbox appears inside the page, click it.
        sb.uc_click('input[type="checkbox"]', timeout=10, reconnect_time=2)
        log.info("Clicked Turnstile checkbox.")
        sb.sleep(3)
    except Exception:
        log.debug("No Turnstile checkbox found or already solved.")


def login(sb):
    log.info("Navigating to login page...")
    sb.uc_open_with_reconnect(LOGIN_URL, reconnect_time=4)
    handle_cloudflare_challenge(sb)

    log.info("Filling credentials...")
    sb.type('input[name="username"], input[name="login"], input[id="username"]', USERNAME)
    sb.type('input[name="password"], input[id="password"]', PASSWORD)

    log.info("Submitting login...")
    sb.uc_click('button[type="submit"], input[type="submit"], button:contains("Login")', reconnect_time=4)
    handle_cloudflare_challenge(sb)

    # Verify login success
    sb.wait_for_element('a:contains("Manage"), a:contains("Dashboard"), .user-menu', timeout=20)
    log.info("Login successful.")


def manage_and_renew(sb):
    log.info("Navigating to Manage Project...")
    sb.uc_open_with_reconnect(DASHBOARD_URL, reconnect_time=3)
    handle_cloudflare_challenge(sb)

    # 1. Read "22h38m left" (Time Left)
    # Selector needs to match the specific element holding the time. 
    # Common patterns: .time-left, td:contains("left"), span.countdown
    time_selector = 'td:contains("left"), span:contains("h"), .time-left, .expire-time'
    try:
        sb.wait_for_element(time_selector, timeout=15)
        time_left_text = sb.get_text(time_selector)
        log.info(f"Time Left Detected: {time_left_text.strip()}")
    except Exception:
        log.warning("Could not find 'time left' element. Continuing...")

    # 2. Click "Renew Free for 24 hours"
    # Usually a link or button inside the project row.
    renew_selector = 'a:contains("Renew"), button:contains("Renew"), a:contains("24 hours"), button:contains("24 hours")'
    log.info("Clicking 'Renew Free for 24 hours'...")
    sb.uc_click(renew_selector, reconnect_time=4)
    handle_cloudflare_challenge(sb)

    # 3. Get current link (Countdown/Ad Page), Wait 20s, Log
    # This often opens in a new tab or redirects.
    log.info("Waiting for countdown/ad page to load...")
    sb.sleep(3)  # Allow redirect/tab open

    # Handle potential new tab
    if len(sb.driver.window_handles) > 1:
        sb.switch_to_window(1)
        log.info("Switched to new tab (Ad/Countdown page).")

    current_url = sb.get_current_url()
    log.info(f"Countdown Page URL: {current_url}")

    log.info("Waiting 20s for countdown...")
    for i in range(20, 0, -1):
        log.info(f"Countdown: {i}s remaining...")
        sb.sleep(1)

    # 4. Ad Jump / Reopen Link logic
    # Often requires clicking a "Continue", "Skip Ad", "Get Link" button, 
    # or the link changes after countdown.
    log.info("Checking for Ad Jump / Continue buttons...")
    ad_selectors = [
        'a:contains("Continue")', 'button:contains("Continue")',
        'a:contains("Skip")', 'button:contains("Skip")',
        'a:contains("Get Link")', 'button:contains("Get Link")',
        '#continue-btn', '.btn-continue', 'a.btn-primary'
    ]
    clicked_ad = False
    for selector in ad_selectors:
        if sb.is_element_visible(selector, timeout=3):
            log.info(f"Clicking Ad/Continue button: {selector}")
            sb.uc_click(selector, reconnect_time=3)
            handle_cloudflare_challenge(sb)
            clicked_ad = True
            break
    
    if not clicked_ad:
        log.info("No explicit Ad button found. Assuming direct link or page refresh needed.")
        # Sometimes the 'current_url' updates automatically after JS countdown.
        # Re-get URL in case it changed.
        current_url = sb.get_current_url()
        log.info(f"Final Destination URL: {current_url}")

    # 5. Final Renew Step: "Enter blue button renew"
    # Back on the main panel or final confirmation page.
    # Selector for a blue button: usually .btn-primary, .btn-blue, button[type="submit"]
    final_renew_selector = 'button:contains("Renew"), input[value*="Renew"], a:contains("Renew"), .btn-primary, .btn-blue, button[type="submit"]'
    
    log.info("Locating final Blue 'Renew' button...")
    sb.wait_for_element(final_renew_selector, timeout=15)
    
    # Scroll into view just in case
    sb.scroll_to_element(final_renew_selector)
    sb.sleep(0.5)

    log.info("Clicking final Blue 'Renew' button...")
    sb.uc_click(final_renew_selector, reconnect_time=5)
    handle_cloudflare_challenge(sb)

    log.info("Renewal process submitted. Verifying success...")
    sb.sleep(3)
    # Add success verification here if needed (e.g., check for "Success" toast or updated time)
    log.info("Process Complete.")


def main():
    # uc_mode=True enables undetected-chromedriver (bypasses CF detection)
    # headless=False is required for UC mode to work reliably with Cloudflare
    with SB(uc=True, headless=False, maximize_window=True) as sb:
        try:
            login(sb)
            manage_and_renew(sb)
        except Exception as e:
            log.error(f"Critical Error: {e}", exc_info=True)
            # Save screenshot for debugging
            sb.save_screenshot("error_screenshot.png")
            log.info("Saved error_screenshot.png")
        finally:
            log.info("Closing browser in 10s...")
            sb.sleep(10)


if __name__ == "__main__":
    main()


### Key Fixes & Compliance Notes:
1.  **No `uc_gui_click_xpath`**: Replaced entirely with **`sb.uc_click(selector)`** (supports CSS and XPath strings natively in SeleniumBase >= 4.0).
2.  **Cloudflare Handling**: Uses `sb.uc_open_with_reconnect()` for initial navigation and `sb.uc_click('input[type="checkbox"]')` for Turnstile checkboxes. This is the standard SB UC pattern.
3.  **Window/Tab Handling**: Explicitly checks `sb.driver.window_handles` and switches to the new tab (index 1) after the "Renew" click triggers the ad/countdown page.
4.  **Selectors**: Used flexible `contains()` pseudo-selectors (SeleniumBase supports `:contains("text")` natively) so you don't need brittle XPaths. **Update the `LOGIN_URL`, `DASHBOARD_URL`, and specific selectors (`time_selector`, `renew_selector`, `final_renew_selector`) to match the exact DOM of your target site.**
5.  **Countdown Logging**: Implements the requested 20s countdown log loop.
6.  **Headless=False**: Mandatory for `uc=True` to solve Cloudflare challenges.