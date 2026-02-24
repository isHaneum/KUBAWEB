"""
KUBA Naver Cafe Crawler (globalkuba)
=====================================
Korea University Global Exchange Club KUBA
https://cafe.naver.com/globalkuba

Crawls activity posts from the Naver Cafe and extracts place/activity data.
Auto-discovers board menu IDs via Naver Cafe API after login.

Prerequisites:
    pip install selenium webdriver-manager beautifulsoup4 requests

Usage:
    python kuba_place_crawler.py                 # Interactive login + crawl
    python kuba_place_crawler.py --headless      # Headless mode (auto-login)
    python kuba_place_crawler.py --discover-only # Only discover boards, don't crawl
    python kuba_place_crawler.py --reprocess     # Reprocess existing raw data

Output:
    data/kuba_raw_posts.json           - Raw crawled posts
    data/kuba_cafe_boards.json         - Discovered board structure
    data/kuba_activity_places.json     - Extracted activity/place records
"""

import os
import re
import json
import time
import logging
import argparse
import requests
from datetime import datetime
from typing import Optional

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException, StaleElementReferenceException
)
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup

# ============================================================
# Paths
# ============================================================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
OUTPUT_DIR = os.path.join(PROJECT_DIR, "data")

RAW_POSTS_FILE = os.path.join(OUTPUT_DIR, "kuba_raw_posts.json")
BOARDS_FILE = os.path.join(OUTPUT_DIR, "kuba_cafe_boards.json")
PLACES_FILE = os.path.join(OUTPUT_DIR, "kuba_activity_places.json")

CAFE_URL_NAME = "globalkuba"
CAFE_HOME = f"https://cafe.naver.com/{CAFE_URL_NAME}"
NAVER_LOGIN_URL = "https://nid.naver.com/nidlogin.login"

# SideMenuList API (public for known cafeId, but we need to discover cafeId first)
SIDE_MENU_API = "https://apis.naver.com/cafe-web/cafe2/SideMenuList.json?cafeId={}"

# Article list URL pattern (still works as of 2026)
ARTICLE_LIST_URL = (
    "https://cafe.naver.com/ArticleList.nhn?"
    "search.clubid={clubid}&search.menuid={menuid}"
    "&search.boardtype=L&search.totalCount=151&search.page={page}"
)

MAX_PAGES_PER_BOARD = 30

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            os.path.join(PROJECT_DIR, "crawler.log"), encoding="utf-8"
        ),
    ],
)
logger = logging.getLogger(__name__)


# ============================================================
# Credentials
# ============================================================
def load_credentials() -> tuple[str, str]:
    """Load Naver credentials from .env.secrets."""
    naver_id, naver_pw = "", ""
    secrets_path = os.path.join(PROJECT_DIR, ".env.secrets")
    if os.path.exists(secrets_path):
        with open(secrets_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("NAVER_ID="):
                    naver_id = line.split("=", 1)[1].strip()
                elif line.startswith("NAVER_PW="):
                    naver_pw = line.split("=", 1)[1].strip()
    return naver_id, naver_pw


# ============================================================
# Activity Classification
# ============================================================
ACTIVITY_KEYWORDS = {
    "Field Day": [
        "field day", "필드데이", "체육대회", "운동회", "sports day"
    ],
    "MT / Trip": [
        "mt", "membership training", "엠티",
        "trip", "travel", "여행", "워크샵", "리조트",
        "대성리", "가평", "곤지암", "스키", "ski"
    ],
    "Regular Meeting": [
        "정기모임", "조모임", "회식", "밥조",
        "regular meeting", "뒤풀이", "식당", "맛집"
    ],
    "Language Exchange": [
        "language exchange", "랭익", "langex", "lang-ex", "언어교환"
    ],
    "Culture Experience": [
        "lotte world", "롯데월드", "박물관", "museum",
        "한복", "hanbok", "경복궁", "문화체험", "관광"
    ],
    "OT / Ice Breaking": [
        "ice breaking", "아이스브레이킹", "OT", "오리엔테이션",
        "orientation", "첫 만남", "환영회", "개강"
    ],
    "Mission": [
        "미션", "mission", "보물찾기", "챌린지", "게임"
    ],
    "After Party": [
        "after party", "뒤풀이", "2차", "3차",
        "클럽", "술집", "노래방", "karaoke"
    ],
    "Halloween / Party": [
        "halloween", "할로윈", "costume", "파티", "party"
    ],
}


def classify_activity(title: str, content: str = "") -> str:
    """Classify a post into an activity type."""
    text = (title + " " + content).lower()
    scores = {}
    for category, keywords in ACTIVITY_KEYWORDS.items():
        score = sum(
            2 if kw.lower() in title.lower() else 1
            for kw in keywords
            if kw.lower() in text
        )
        if score > 0:
            scores[category] = score
    return max(scores, key=scores.get) if scores else "Other"


# ============================================================
# Place Extraction from Post Text
# ============================================================
PLACE_PATTERNS = [
    # "장소: OOO" / "Location: OOO"
    r"(?:장소|위치|Location|Place|Where|집합\s*장소|모임\s*장소)\s*[:：]\s*(.+?)(?:\n|$|,|\()",
    # Named places (ending in 공원/카페/식당 etc.)
    r"([가-힣A-Za-z0-9\s]{2,20}(?:공원|광장|운동장|체육관|카페|레스토랑|식당|클럽|수련원|펜션))",
    # Korean addresses (서울시 성북구 안암동...)
    r"((?:서울|경기)(?:시|도|특별시)?\s+[가-힣]+(?:구|시)\s+[가-힣]+(?:동|로|길)\s*[0-9\-]*)",
    # Named venues (ending in 관/홀/센터...)
    r"([가-힣A-Za-z0-9]{2,15}(?:관|홀|센터|빌딩|타워|파크|하우스|룸))",
]


def extract_places(text: str) -> list[str]:
    """Extract place names from text using regex patterns."""
    places = []
    for pattern in PLACE_PATTERNS:
        for m in re.findall(pattern, text, re.IGNORECASE):
            cleaned = m.strip().strip(".,;:!?")
            if 2 <= len(cleaned) <= 30 and cleaned not in places:
                places.append(cleaned)
    return places


def infer_semester(date_str: str) -> str:
    """Infer semester from a date string."""
    for fmt in ["%Y.%m.%d", "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d."]:
        try:
            dt = datetime.strptime(date_str.strip(), fmt)
            return f"{dt.year}-{'1' if dt.month <= 7 else '2'}"
        except ValueError:
            continue
    year_match = re.search(r"(20\d{2})", date_str)
    return f"{year_match.group(1)}-?" if year_match else "Unknown"


# ============================================================
# JS-based text input (bypasses Naver anti-automation)
# ============================================================
def js_set_value(driver, element, text: str) -> bool:
    """Set input value via JavaScript (bypasses Naver's send_keys blocking)."""
    try:
        driver.execute_script(
            """
            var el = arguments[0];
            var text = arguments[1];
            var setter = Object.getOwnPropertyDescriptor(
                window.HTMLInputElement.prototype, 'value'
            ).set;
            setter.call(el, text);
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
            """,
            element,
            text,
        )
        return True
    except Exception as e:
        logger.warning(f"JS value injection failed: {e}")
        return False


# ============================================================
# Main Crawler Class
# ============================================================
class KubaCafeCrawler:
    """Crawls KUBA Naver Cafe (globalkuba)."""

    def __init__(self, headless: bool = False):
        self.driver: Optional[webdriver.Chrome] = None
        self.headless = headless
        self.club_id: Optional[int] = None
        self.boards: list[dict] = []
        self.raw_posts: list[dict] = []
        self.activity_places: list[dict] = []

    # ---------- WebDriver ----------
    def setup_driver(self):
        """Create and configure Chrome WebDriver."""
        opts = Options()
        if self.headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--window-size=1920,1080")
        opts.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
        )
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        opts.add_experimental_option("useAutomationExtension", False)

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=opts)
        self.driver.implicitly_wait(5)

        # Hide webdriver flag
        self.driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        self.driver.execute_cdp_cmd(
            "Network.setUserAgentOverride",
            {
                "userAgent": self.driver.execute_script(
                    "return navigator.userAgent"
                ).replace("Headless", "")
            },
        )
        logger.info("Chrome WebDriver ready")

    # ---------- Login ----------
    def login_naver(self) -> bool:
        """Log in to Naver."""
        naver_id, naver_pw = load_credentials()
        if not naver_id or not naver_pw:
            logger.error(
                "Naver credentials missing. "
                "Set NAVER_ID and NAVER_PW in .env.secrets"
            )
            return False

        logger.info("Navigating to Naver login...")
        self.driver.get(NAVER_LOGIN_URL)
        time.sleep(2)

        try:
            id_field = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, "id"))
            )
            pw_field = self.driver.find_element(By.ID, "pw")

            # JS injection to bypass anti-automation
            id_field.click()
            time.sleep(0.3)
            js_set_value(self.driver, id_field, naver_id)
            time.sleep(0.5)

            pw_field.click()
            time.sleep(0.3)
            js_set_value(self.driver, pw_field, naver_pw)
            time.sleep(0.5)

            # Submit
            self.driver.find_element(By.ID, "log.login").click()
            time.sleep(3)

            # Check for CAPTCHA / 2FA
            if "nidlogin" in self.driver.current_url or "captcha" in self.driver.current_url.lower():
                logger.warning("CAPTCHA or 2FA detected.")
                print("\n" + "=" * 60)
                print("  CAPTCHA / 2FA detected.")
                print("  Please complete verification in the browser.")
                print("=" * 60)
                input("Press Enter after completing... ")
                time.sleep(2)

            # Verify login
            self.driver.get("https://www.naver.com")
            time.sleep(2)
            try:
                self.driver.find_element(
                    By.CSS_SELECTOR,
                    ".MyView-module__link_login___HpHMW, .link_login"
                )
                # Still showing login link -> login failed
                logger.warning("Auto-login may have failed. Trying manual fallback...")
                self.driver.get(NAVER_LOGIN_URL)
                print("\n" + "=" * 60)
                print("  Auto-login failed. Please log in manually.")
                print("=" * 60)
                input("Press Enter after manual login... ")
                time.sleep(2)
            except NoSuchElementException:
                logger.info("Naver login successful")

        except Exception as e:
            logger.error(f"Login error: {e}")
            self.driver.get(NAVER_LOGIN_URL)
            print("\n" + "=" * 60)
            print("  Login failed. Please log in manually.")
            print("=" * 60)
            input("Press Enter after manual login... ")
            time.sleep(2)

        return True

    # ---------- Discover Cafe Structure ----------
    def discover_cafe(self) -> bool:
        """Navigate to cafe and discover club ID + board structure."""
        logger.info("Navigating to KUBA cafe...")
        self.driver.get(CAFE_HOME)
        time.sleep(3)

        # Step 1: Find clubId from page source
        page_src = self.driver.page_source
        club_match = re.search(r"clubid[=:]\s*['\"]?(\d+)", page_src, re.IGNORECASE)
        if not club_match:
            # Try from URL parameters in the page
            club_match = re.search(
                r"search\.clubid=(\d+)", page_src, re.IGNORECASE
            )
        if not club_match:
            # Try JavaScript variable
            try:
                club_id = self.driver.execute_script(
                    "return document.querySelector('[data-clubid]')?.dataset?.clubid "
                    "|| document.querySelector('input[name=clubid]')?.value "
                    "|| null"
                )
                if club_id:
                    self.club_id = int(club_id)
            except Exception:
                pass

        if club_match:
            self.club_id = int(club_match.group(1))

        if not self.club_id:
            # Fallback: try extracting from iframe src
            try:
                iframe = self.driver.find_element(By.ID, "cafe_main")
                iframe_src = iframe.get_attribute("src") or ""
                id_match = re.search(r"clubid=(\d+)", iframe_src)
                if id_match:
                    self.club_id = int(id_match.group(1))
            except Exception:
                pass

        if not self.club_id:
            # Last resort: try all links on page
            links = self.driver.find_elements(By.CSS_SELECTOR, "a[href*='clubid=']")
            for link in links:
                href = link.get_attribute("href") or ""
                m = re.search(r"clubid=(\d+)", href)
                if m:
                    self.club_id = int(m.group(1))
                    break

        if not self.club_id:
            logger.error(
                "Could not discover club ID. "
                "The cafe may require membership or the page structure changed."
            )
            return False

        logger.info(f"Discovered club ID: {self.club_id}")

        # Step 2: Get board list via SideMenuList API
        self._discover_boards_api()

        # Step 3: If API failed, scrape from sidebar
        if not self.boards:
            self._discover_boards_sidebar()

        if self.boards:
            logger.info(f"Discovered {len(self.boards)} boards:")
            for b in self.boards:
                logger.info(f"  [{b['menu_id']}] {b['name']} (type={b['board_type']})")

            # Save boards
            os.makedirs(OUTPUT_DIR, exist_ok=True)
            with open(BOARDS_FILE, "w", encoding="utf-8") as f:
                json.dump(
                    {"club_id": self.club_id, "boards": self.boards},
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            logger.info(f"Board structure saved to {BOARDS_FILE}")
        else:
            logger.warning("No boards discovered. Will try crawling all posts.")

        return True

    def _discover_boards_api(self):
        """Use Naver Cafe SideMenuList API to get board structure."""
        try:
            # Get cookies from Selenium session for authenticated API call
            cookies = {c["name"]: c["value"] for c in self.driver.get_cookies()}

            url = SIDE_MENU_API.format(self.club_id)
            resp = requests.get(
                url,
                cookies=cookies,
                headers={
                    "User-Agent": self.driver.execute_script(
                        "return navigator.userAgent"
                    ),
                    "Referer": CAFE_HOME,
                },
                timeout=10,
            )

            if resp.status_code != 200:
                logger.warning(f"SideMenuList API returned {resp.status_code}")
                return

            data = resp.json()
            result = data.get("message", {}).get("result", {})
            menus = result.get("menus", [])

            for menu in menus:
                menu_type = menu.get("menuType", "")
                if menu_type != "B":
                    # Only include actual boards (B), skip folders (F), links (L), separators (S)
                    continue

                self.boards.append(
                    {
                        "menu_id": menu["menuId"],
                        "name": menu.get("menuName", ""),
                        "menu_type": menu_type,
                        "board_type": menu.get("boardType", "L"),
                        "indent": menu.get("indent", False),
                    }
                )

            logger.info(f"SideMenuList API: found {len(self.boards)} boards")

        except Exception as e:
            logger.warning(f"SideMenuList API failed: {e}")

    def _discover_boards_sidebar(self):
        """Scrape board list from cafe sidebar (fallback)."""
        try:
            # Try switching to cafe_main iframe
            self.driver.switch_to.default_content()
            try:
                WebDriverWait(self.driver, 5).until(
                    EC.frame_to_be_available_and_switch_to_it((By.ID, "cafe_main"))
                )
            except TimeoutException:
                pass

            # Find sidebar menu links
            links = self.driver.find_elements(
                By.CSS_SELECTOR,
                "a[href*='ArticleList.nhn'], a[href*='menuid=']"
            )

            seen_ids = set()
            for link in links:
                href = link.get_attribute("href") or ""
                name = link.text.strip()
                mid = re.search(r"menuid=(\d+)", href)
                if mid and name and mid.group(1) not in seen_ids:
                    seen_ids.add(mid.group(1))
                    self.boards.append(
                        {
                            "menu_id": int(mid.group(1)),
                            "name": name,
                            "menu_type": "B",
                            "board_type": "L",
                            "indent": False,
                        }
                    )

            self.driver.switch_to.default_content()
            logger.info(f"Sidebar scrape: found {len(self.boards)} boards")

        except Exception as e:
            logger.warning(f"Sidebar scrape failed: {e}")

    # ---------- Switch to iframe ----------
    def switch_to_iframe(self) -> bool:
        """Switch to cafe_main iframe."""
        try:
            self.driver.switch_to.default_content()
            WebDriverWait(self.driver, 10).until(
                EC.frame_to_be_available_and_switch_to_it((By.ID, "cafe_main"))
            )
            return True
        except TimeoutException:
            logger.warning("cafe_main iframe not found")
            return False

    # ---------- Crawl Board ----------
    def crawl_board(self, board: dict, max_pages: int = MAX_PAGES_PER_BOARD) -> list[dict]:
        """Collect article links from one board."""
        menu_id = board["menu_id"]
        board_name = board["name"]
        logger.info(f"Crawling board [{board_name}] (menu_id={menu_id})")

        article_links = []

        for page in range(1, max_pages + 1):
            url = ARTICLE_LIST_URL.format(
                clubid=self.club_id, menuid=menu_id, page=page
            )
            self.driver.get(url)
            time.sleep(2)

            if not self.switch_to_iframe():
                continue

            try:
                # Modern Naver Cafe article list selectors (try multiple)
                articles = self.driver.find_elements(
                    By.CSS_SELECTOR,
                    # Multiple selector patterns (old + new cafe UI)
                    ".article-board .td_article a.article, "
                    ".board-list .inner_list a.article, "
                    "a.article[href*='ArticleRead'], "
                    ".article_wrap a.article, "
                    "td.td_article a.article"
                )

                if not articles:
                    logger.info(f"  page {page}: no articles - stopping")
                    break

                page_count = 0
                for article in articles:
                    try:
                        href = article.get_attribute("href")
                        title_text = article.text.strip()
                        if href and title_text:
                            article_links.append(
                                {
                                    "url": href,
                                    "title": title_text,
                                    "board": board_name,
                                    "menu_id": menu_id,
                                }
                            )
                            page_count += 1
                    except StaleElementReferenceException:
                        continue

                logger.info(f"  page {page}: {page_count} articles")

            except Exception as e:
                logger.error(f"  page {page} failed: {e}")

            self.driver.switch_to.default_content()
            time.sleep(1)

        logger.info(f"  [{board_name}] total: {len(article_links)} links")
        return article_links

    # ---------- Crawl Article ----------
    def crawl_article(self, url: str, title_hint: str = "") -> Optional[dict]:
        """Read a single article's content."""
        try:
            self.driver.get(url)
            time.sleep(2)

            if not self.switch_to_iframe():
                return None

            result = {
                "url": url,
                "title": "",
                "content": "",
                "date": "",
                "writer": "",
            }

            # Title (multiple selector patterns)
            for sel in [
                ".title_text",
                ".se-title-text",
                "h3.title_text",
                ".ArticleTitle .title_text",
            ]:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    if el.text.strip():
                        result["title"] = el.text.strip()
                        break
                except NoSuchElementException:
                    continue
            if not result["title"]:
                result["title"] = title_hint

            # Writer
            for sel in [
                ".nickname",
                ".nick",
                ".profile_info .nick_btn",
                ".ArticleWriter .nickname",
            ]:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    if el.text.strip():
                        result["writer"] = el.text.strip()
                        break
                except NoSuchElementException:
                    continue

            # Date
            for sel in [
                ".date",
                ".article_info .date",
                "span.se_publishDate",
                ".ArticleWriter .date",
            ]:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    if el.text.strip():
                        result["date"] = el.text.strip()
                        break
                except NoSuchElementException:
                    continue

            # Content
            for sel in [
                ".se-main-container",
                ".article_viewer",
                "#postContent",
                ".ContentRenderer",
            ]:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    if el.text.strip():
                        result["content"] = el.text.strip()
                        break
                except NoSuchElementException:
                    continue

            self.driver.switch_to.default_content()
            return result

        except Exception as e:
            logger.error(f"Article crawl failed ({url}): {e}")
            return None

    # ---------- Process Post ----------
    def process_post(self, post: dict) -> list[dict]:
        """Extract activity/place records from a post."""
        title = post.get("title", "")
        content = post.get("content", "")
        date = post.get("date", "")
        url = post.get("url", "")

        if not title:
            return []

        activity_type = classify_activity(title, content)
        places = extract_places(content) or extract_places(title)
        semester = infer_semester(date)

        results = []
        for place in places:
            results.append(
                {
                    "activity_type": activity_type,
                    "semester": semester,
                    "place_name": place,
                    "kakao_query": f"서울 {place}" if "서울" not in place else place,
                    "evidence_url": url,
                    "title": title,
                    "date": date,
                    "writer": post.get("writer", ""),
                }
            )

        # Even if no places found, record the activity type
        if not results and activity_type != "Other":
            results.append(
                {
                    "activity_type": activity_type,
                    "semester": semester,
                    "place_name": "",
                    "kakao_query": "",
                    "evidence_url": url,
                    "title": title,
                    "date": date,
                    "writer": post.get("writer", ""),
                }
            )

        return results

    # ---------- Save ----------
    def save_results(self):
        """Save all crawled data."""
        os.makedirs(OUTPUT_DIR, exist_ok=True)

        with open(RAW_POSTS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.raw_posts, f, ensure_ascii=False, indent=2)

        with open(PLACES_FILE, "w", encoding="utf-8") as f:
            json.dump(self.activity_places, f, ensure_ascii=False, indent=2)

        logger.info("=" * 60)
        logger.info("Crawling Results")
        logger.info("=" * 60)
        logger.info(f"Total posts crawled: {len(self.raw_posts)}")
        logger.info(f"Activity/place records: {len(self.activity_places)}")

        if self.activity_places:
            from collections import Counter
            type_counts = Counter(r["activity_type"] for r in self.activity_places)
            logger.info("By activity type:")
            for act_type, count in type_counts.most_common():
                logger.info(f"  {act_type}: {count}")

        logger.info(f"Files saved:")
        logger.info(f"  {RAW_POSTS_FILE}")
        logger.info(f"  {PLACES_FILE}")

    # ---------- Main Run ----------
    def run(self, target_boards: Optional[list[str]] = None):
        """Full crawling pipeline."""
        self.setup_driver()

        try:
            # 1. Login
            if not self.login_naver():
                return

            # 2. Discover cafe structure
            if not self.discover_cafe():
                return

            # 3. Select boards to crawl
            boards_to_crawl = self.boards
            if target_boards:
                boards_to_crawl = [
                    b
                    for b in self.boards
                    if any(t.lower() in b["name"].lower() for t in target_boards)
                ]
                if not boards_to_crawl:
                    logger.warning(
                        f"No boards matching {target_boards}. "
                        f"Available: {[b['name'] for b in self.boards]}"
                    )
                    return

            # 4. Crawl article links from each board
            all_links = []
            for board in boards_to_crawl:
                links = self.crawl_board(board)
                all_links.extend(links)

            logger.info(f"Total article links: {len(all_links)}")

            # 5. Crawl individual articles
            for i, link in enumerate(all_links):
                logger.info(
                    f"[{i + 1}/{len(all_links)}] {link['title'][:40]}..."
                )

                post = self.crawl_article(link["url"], link["title"])
                if post:
                    post["board"] = link["board"]
                    post["menu_id"] = link.get("menu_id")
                    self.raw_posts.append(post)

                    records = self.process_post(post)
                    self.activity_places.extend(records)

                # Save intermediate every 20 articles
                if (i + 1) % 20 == 0:
                    self.save_results()

                time.sleep(1.5)

            # 6. Final save
            self.save_results()

        finally:
            if self.driver:
                self.driver.quit()
                logger.info("WebDriver closed")

    def discover_only(self):
        """Only discover cafe structure (boards), don't crawl articles."""
        self.setup_driver()
        try:
            if not self.login_naver():
                return
            self.discover_cafe()
        finally:
            if self.driver:
                self.driver.quit()


# ============================================================
# Offline Reprocessing
# ============================================================
def reprocess(raw_file: str = RAW_POSTS_FILE):
    """Reprocess existing raw posts without crawling."""
    if not os.path.exists(raw_file):
        logger.error(f"File not found: {raw_file}")
        return

    with open(raw_file, "r", encoding="utf-8") as f:
        posts = json.load(f)

    crawler = KubaCafeCrawler.__new__(KubaCafeCrawler)
    activity_places = []
    for post in posts:
        records = crawler.process_post(post)
        activity_places.extend(records)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(PLACES_FILE, "w", encoding="utf-8") as f:
        json.dump(activity_places, f, ensure_ascii=False, indent=2)

    logger.info(f"Reprocessed {len(posts)} posts -> {len(activity_places)} records")


# ============================================================
# CLI
# ============================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="KUBA Naver Cafe Crawler (globalkuba)"
    )
    parser.add_argument(
        "--headless", action="store_true", help="Run browser in headless mode"
    )
    parser.add_argument(
        "--discover-only",
        action="store_true",
        help="Only discover cafe boards, don't crawl articles",
    )
    parser.add_argument(
        "--reprocess",
        action="store_true",
        help="Reprocess existing raw data without crawling",
    )
    parser.add_argument(
        "--boards",
        type=str,
        help="Comma-separated board names to crawl (partial match)",
    )
    args = parser.parse_args()

    if args.reprocess:
        reprocess()
    elif args.discover_only:
        crawler = KubaCafeCrawler(headless=args.headless)
        crawler.discover_only()
    else:
        target_boards = None
        if args.boards:
            target_boards = [b.strip() for b in args.boards.split(",")]

        crawler = KubaCafeCrawler(headless=args.headless)
        crawler.run(target_boards=target_boards)
