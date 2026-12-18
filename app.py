import os
import time
import logging
from seleniumbase import SB

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

USERNAME = os.getenv("USERNAME")
PASSWORD = os.getenv("PASSWORD")
SERVICE_ID = os.getenv("SERVICE_ID", "2958")
BASE_URL = "https://ramnaymcloud.com"
LOGIN_URL = f"{BASE_URL}/login"
SERVICE_URL = f"{BASE_URL}/clientarea.php?action=services"
TOTAL_TIMEOUT = 600  # seconds

def main():
    if not USERNAME or not PASSWORD:
        logger.error("USERNAME and PASSWORD environment variables must be set.")
        return

    start_time = time.time()
    def check_timeout():
        if time.time() - start_time > TOTAL_TIMEOUT:
            raise TimeoutError(f"Total script execution exceeded {TOTAL_TIMEOUT} seconds.")

    with SB(uc=True, headless=False, user_agent="desktop") as sb:
        try:
            # 1. Login
            logger.info("Opening login page...")
            sb.uc_open_with_reconnect(LOGIN_URL, reconnect_time=4)
            check_timeout()

            logger.info("Filling login credentials...")
            sb.uc_gui_click_xpath("//input[@name='username' or @id='username' or @type='text']")
            sb.uc_gui_type(USERNAME)
            sb.uc_gui_click_xpath("//input[@name='password' or @id='password' or @type='password']")
            sb.uc_gui_type(PASSWORD)
            sb.uc_gui_click_xpath("//button[@type='submit' or contains(text(), 'Login') or contains(text(), 'Sign In')]")
            sb.wait_for_element_absent("//button[@type='submit']", timeout=10)
            logger.info("Login submitted.")
            check_timeout()

            # 2. Navigate to service management
            logger.info("Navigating to services page...")
            sb.uc_open_with_reconnect(SERVICE_URL, reconnect_time=3)
            check_timeout()

            # 3. Click "Renew Free for 24 hours" for the specific service
            logger.info(f"Looking for service ID {SERVICE_ID} and renew button...")
            # Try to find a row/link/button associated with the service ID
            renew_selector = f"//tr[contains(., '{SERVICE_ID}')]//a[contains(text(), 'Renew Free for 24 hours') or contains(text(), 'Renew Free')]"
            if sb.is_element_present(renew_selector, timeout=5):
                sb.uc_click(renew_selector)
            else:
                # Fallback: maybe a direct link or button with the service ID in URL
                direct_renew_url = f"{BASE_URL}/clientarea.php?action=services&id={SERVICE_ID}&renew=free"
                sb.uc_open_with_reconnect(direct_renew_url, reconnect_time=3)
            logger.info("Clicked renew.")
            check_timeout()

            # 4. Sponsor page (blitz-ly) with 20s countdown
            logger.info("Waiting for sponsor page...")
            sb.wait_for_element_present("//*[contains(text(), 'blitz-ly') or contains(text(), 'Sponsor') or contains(@class, 'countdown')]", timeout=15)
            check_timeout()
            sb.save_screenshot("sponsor.png")
            logger.info("Screenshot saved as sponsor.png")

            # Log countdown numbers for 20 seconds
            countdown_selector = "//*[contains(@class, 'countdown') or contains(@id, 'countdown') or contains(text(), 'seconds')]"
            end_countdown = time.time() + 20
            last_logged = -1
            while time.time() < end_countdown:
                check_timeout()
                try:
                    elem = sb.find_element(countdown_selector, timeout=1)
                    text = elem.text
                    # Extract numbers
                    import re
                    numbers = re.findall(r'\d+', text)
                    if numbers:
                        num = int(numbers[0])
                        if num != last_logged:
                            logger.info(f"Countdown: {num}")
                            last_logged = num
                except Exception:
                    pass
                time.sleep(0.5)
            logger.info("Countdown finished.")

            # 5. Wait for Turnstile token
            logger.info("Waiting for Turnstile token...")
            turnstile_selector = "input[name='cf-turnstile-response']"
            sb.wait_for_element(turnstile_selector, timeout=30)
            # Wait until token has a value
            token = ""
            token_wait_start = time.time()
            while not token and time.time() - token_wait_start < 60:
                check_timeout()
                token = sb.get_attribute(turnstile_selector, "value")
                if not token:
                    time.sleep(1)
            if not token:
                logger.warning("Turnstile token not obtained, proceeding anyway.")
            else:
                logger.info("Turnstile token obtained.")
            check_timeout()

            # 6. Click "Continue & Renew Hosting" via Enter
            logger.info("Clicking Continue & Renew Hosting...")
            continue_selector = "//button[contains(text(), 'Continue') or contains(text(), 'Renew Hosting')]"
            sb.wait_for_element_clickable(continue_selector, timeout=10)
            sb.uc_click(continue_selector)
            # Alternatively press Enter on the button
            # sb.uc_gui_press_key(continue_selector, "\r")
            logger.info("Clicked continue.")
            check_timeout()

            # 7. Verify remaining / renewal success
            logger.info("Verifying renewal...")
            sb.wait_for_element_present("//*[contains(text(), 'success') or contains(text(), 'renewed') or contains(text(), 'remaining') or contains(text(), 'expires')]", timeout=20)
            success_text = sb.get_text("//*[contains(text(), 'success') or contains(text(), 'renewed') or contains(text(), 'remaining') or contains(text(), 'expires')]")
            logger.info(f"Renewal verification: {success_text}")
            check_timeout()

            logger.info("Process completed successfully.")

        except TimeoutError as te:
            logger.error(str(te))
        except Exception as e:
            logger.exception(f"An error occurred: {e}")
        finally:
            elapsed = time.time() - start_time
            logger.info(f"Total execution time: {elapsed:.2f} seconds")

if __name__ == "__main__":
    main()