import json
import os
import re
import threading
import time
from typing import List, Optional
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup
from curl_cffi import requests
from curl_cffi.requests import exceptions
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

app = FastAPI(
    title="TheAnimeLink Universal Hub",
    description="Universal Donghua streaming & episode extractor with Chrome 124 JA3 impersonation.",
    version="2.0.0",
)

# Enable CORS for local testing/development flexibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BROWSER_HEADERS = {
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Ch-Ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}


def fetch_html(url: str, timeout: int = 15) -> tuple[Optional[str], Optional[str]]:
    """Fetches raw HTML using curl_cffi with Chrome 124 TLS/JA3 impersonation."""
    url = url.strip()
    parsed = urlparse(url)
    if not parsed.scheme or parsed.scheme not in ("http", "https"):
        return None, "Invalid URL format. Please provide a valid HTTP/HTTPS URL."

    try:
        response = requests.get(
            url,
            impersonate="chrome124",
            timeout=timeout,
            headers=BROWSER_HEADERS,
        )
        response.raise_for_status()
        return response.text, None
    except exceptions.Timeout:
        return None, "Request timed out while connecting to the target webpage (15s timeout)."
    except (requests.errors.RequestsError, exceptions.RequestException) as e:
        return None, f"Network/connection error: {str(e)}"
    except Exception as e:
        return None, f"Failed to fetch webpage: {str(e)}"


# -------------------------------------------------------------
# 1. VIDEO STREAM EXTRACTION LOGIC
# -------------------------------------------------------------

class ExtractRequest(BaseModel):
    url: str = Field(..., description="Target webpage URL to extract video sources from")


class ExtractResponse(BaseModel):
    success: bool
    links: List[str] = Field(default_factory=list)
    source: Optional[str] = None
    error: Optional[str] = None


def clean_episode_number(raw_num: str) -> str:
    """Cleans up cluttered episode labels by removing [4K], [HD], etc."""
    if not raw_num:
        return ""
    # Remove quality / tag brackets like [4K], [HD], [UHD], [FHD], [1080p], [END], [Sub]
    cleaned = re.sub(
        r'\[\s*(?:4k|8k|2k|hd|fhd|uhd|1080p?|720p?|480p?|sub|dub|raw|end)\s*\]',
        '',
        raw_num,
        flags=re.IGNORECASE,
    )
    # Remove redundant "Episode" or "Eps" prefixes if already present
    cleaned = re.sub(r'^(?:episode|eps?\.?)\s*', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned or raw_num.strip()


def is_dailymotion_link(url: str) -> bool:
    """Checks if a URL is a valid Dailymotion video player or stream link."""
    if not url or not isinstance(url, str):
        return False
    if not re.search(r'dailymotion\.com', url, re.I):
        return False
    # Discard non-HTTP, static asset files, and crawler links
    if not url.startswith("http"):
        return False
    if re.search(r'\.(?:js|css|json|png|jpg|jpeg|svg|webp)(?:\?|$)', url, re.I):
        return False
    if "/crawler/" in url:
        return False
    return True


def extract_dailymotion_fallback(html: str) -> List[str]:
    """Finds, filters, and ranks Dailymotion player links (excluding scripts and crawlers)."""
    pattern = r'["\']([^"\']*dailymotion\.com[^"\']*)["\']'
    raw_matches = re.findall(pattern, html)
    bare_pattern = r'(https?:[\\/]+[a-zA-Z0-9\.\-_]*dailymotion\.com[^\s"\'<>]+)'
    raw_matches.extend(re.findall(bare_pattern, html))

    cleaned_links: List[str] = []
    for match in raw_matches:
        clean_url = match.replace(r"\/", "/").strip()
        if clean_url.startswith("//"):
            clean_url = f"https:{clean_url}"

        if not is_dailymotion_link(clean_url):
            continue

        cleaned_links.append(clean_url)

    # Rank the links so genuine players with video= or /embed/video/ come first
    def link_priority(url: str) -> int:
        # Priority 0: Geo player with video parameter (exact stream player)
        if re.search(r'[?&]video=', url, re.I):
            return 0
        # Priority 1: Standard /embed/video/
        if "/embed/video/" in url:
            return 1
        # Priority 2: Other HTML player embeds or video watch URLs
        if re.search(r'/player/.*\.html', url, re.I) or "/video/" in url:
            return 2
        # Priority 3: Other valid links
        return 3

    # Deduplicate while preserving order of highest priority
    unique_candidates = list(dict.fromkeys(cleaned_links))
    ranked_links = sorted(unique_candidates, key=link_priority)
    return ranked_links


def extract_video_links(target_url: str) -> dict:
    """Extracts stream links with priority for #pembed Dailymotion, then global Dailymotion, then #pembed fallback."""
    raw_html, error = fetch_html(target_url)
    if error or not raw_html:
        return {
            "success": False,
            "error": error or "Received empty response from the target webpage.",
            "links": [],
            "source": None,
        }

    soup = BeautifulSoup(raw_html, "html.parser")

    # Step 1: Look for stream link inside #pembed
    pembed_links: List[str] = []
    pembed_el = soup.select_one("#pembed")
    if pembed_el:
        if pembed_el.name == "iframe" and (pembed_el.get("src") or pembed_el.get("data-src")):
            s = (pembed_el.get("src") or pembed_el.get("data-src") or "").strip()
            if s and not s.startswith(("about:", "javascript:")):
                resolved = urljoin(target_url, s)
                if resolved.startswith("//"):
                    resolved = f"https:{resolved}"
                pembed_links.append(resolved)
        else:
            for ifr in pembed_el.select("iframe"):
                s = (ifr.get("src") or ifr.get("data-src") or "").strip()
                if s and not s.startswith(("about:", "javascript:")):
                    resolved = urljoin(target_url, s)
                    if resolved.startswith("//"):
                        resolved = f"https:{resolved}"
                    pembed_links.append(resolved)
            for meta in pembed_el.select("meta[itemprop='embedUrl'], meta[content]"):
                content = (meta.get("content") or "").strip()
                if content and is_dailymotion_link(content):
                    pembed_links.append(content)
            if not pembed_links:
                for tag in pembed_el.select("embed[src], source[src], video[src], a[href]"):
                    s = (tag.get("src") or tag.get("href") or "").strip()
                    if s and not s.startswith(("about:", "javascript:")):
                        resolved = urljoin(target_url, s)
                        if resolved.startswith("//"):
                            resolved = f"https:{resolved}"
                        pembed_links.append(resolved)
                        break

    # Check if any link inside #pembed is Dailymotion
    dm_in_pembed = [l for l in pembed_links if is_dailymotion_link(l)]
    if dm_in_pembed:
        # Dailymotion found inside #pembed -> Stop at that and return it for SaveTheVideo
        return {
            "success": True,
            "links": dm_in_pembed,
            "source": "iframe_selector",
            "error": None,
        }

    # Step 2: Dailymotion isn't inside #pembed -> search entire HTML for Dailymotion
    dm_links = extract_dailymotion_fallback(raw_html)
    if dm_links:
        resolved_dm_links = [urljoin(target_url, link) for link in dm_links]
        # Dailymotion given top priority, followed by whatever non-Dailymotion stream was in #pembed
        combined = list(dict.fromkeys(resolved_dm_links + pembed_links))
        return {
            "success": True,
            "links": combined,
            "source": "dailymotion_fallback",
            "error": None,
        }

    # Step 3: No Dailymotion found anywhere -> give whatsoever was inside #pembed
    if pembed_links:
        return {
            "success": True,
            "links": pembed_links,
            "source": "iframe_selector",
            "error": None,
        }

    # Step 4: Neither Dailymotion nor #pembed found
    return {
        "success": False,
        "error": "No embedded iframe (#pembed) or Dailymotion video source links were found on the page.",
        "links": [],
        "source": None,
    }


@app.post("/api/extract", response_model=ExtractResponse)
def extract_endpoint(payload: ExtractRequest):
    """API endpoint to extract video links from a target URL."""
    result = extract_video_links(payload.url)
    return ExtractResponse(**result)


# -------------------------------------------------------------
# 2. SEARCH ENDPOINT (Universal Donghua Search)
# -------------------------------------------------------------

def search_donghua(query: str) -> dict:
    """Searches luciferdonghua.in for any query and extracts results."""
    query = query.strip()
    if not query:
        return {"success": False, "error": "Search query cannot be empty.", "results": []}

    search_url = f"https://luciferdonghua.in/?s={quote(query)}"
    raw_html, error = fetch_html(search_url)
    if error or not raw_html:
        return {"success": False, "error": error or "Failed to search.", "results": []}

    soup = BeautifulSoup(raw_html, "html.parser")
    results = []
    seen_urls = set()

    for article in soup.select(".listupd article.bs, .listupd .bsx"):
        a_tag = article.select_one("a.tip") or article.select_one("a")
        if not a_tag:
            continue
        href = a_tag.get("href", "").strip()
        if not href or href in seen_urls:
            continue
        seen_urls.add(href)

        # Title extraction (prefer .tt h2 to avoid duplicate text in .tt)
        h2 = article.select_one(".tt h2")
        title_el = h2 or article.select_one(".tt")
        if h2:
            title_text = h2.get_text(strip=True)
        elif title_el:
            title_text = title_el.get_text(strip=True)
        else:
            title_text = a_tag.get("title", "").strip()

        # Poster image
        img = article.select_one(".limit img") or article.select_one("img")
        poster = ""
        if img:
            poster = img.get("src") or img.get("data-src") or ""

        # Status badge (e.g. Ongoing, Completed)
        epx = article.select_one(".bt .epx") or article.select_one(".status")
        status_text = epx.get_text(strip=True) if epx else ""

        # Type badge (e.g. ONA, Special, DONGHUA)
        typez = article.select_one(".typez")
        type_text = typez.get_text(strip=True) if typez else ""

        if href and title_text:
            results.append({
                "title": title_text,
                "url": href,
                "poster": poster,
                "status": status_text,
                "type": type_text,
            })

    return {
        "success": True,
        "query": query,
        "results_count": len(results),
        "results": results,
    }


@app.get("/api/search")
def search_endpoint(q: str = Query(..., description="Anime name to search")):
    """Search for anime on luciferdonghua.in."""
    return search_donghua(q)


# -------------------------------------------------------------
# 3. SERIES & EPISODES ENDPOINT (Dynamic Episode Count)
# -------------------------------------------------------------

def get_series_details(series_url: str) -> dict:
    """Fetches series details and all available episodes dynamically."""
    series_url = series_url.strip()
    raw_html, error = fetch_html(series_url)
    if error or not raw_html:
        return {"success": False, "error": error or "Failed to load series page.", "episodes": []}

    soup = BeautifulSoup(raw_html, "html.parser")

    # Title
    title_el = soup.select_one("h1.entry-title") or soup.select_one(".entry-title")
    title = title_el.get_text(strip=True) if title_el else "Unknown Title"

    # Poster
    poster_el = (
        soup.select_one(".thumb img")
        or soup.select_one(".thumbook img")
        or soup.select_one(".bigcover img")
    )
    poster = ""
    if poster_el:
        poster = poster_el.get("src") or poster_el.get("data-src") or ""

    # Synopsis
    desc_el = soup.select_one(".entry-content") or soup.select_one(".desc") or soup.select_one(".mindesc")
    synopsis = desc_el.get_text(strip=True) if desc_el else ""

    # Genres
    genres = [a.get_text(strip=True) for a in soup.select(".genxed a")]

    # Status & Studio from .spe span
    status_text = ""
    studio_text = ""
    for span in soup.select(".spe span"):
        text = span.get_text(" ", strip=True)
        if "Status:" in text:
            status_text = text.split("Status:", 1)[1].strip()
        elif "Studio:" in text:
            studio_text = text.split("Studio:", 1)[1].strip()

    # Episodes list from .eplister
    episodes = []
    seen_eps = set()
    for li in soup.select(".eplister ul li"):
        a = li.select_one("a")
        if not a or not a.get("href"):
            continue
        ep_url = urljoin(series_url, a["href"].strip())
        if ep_url in seen_eps:
            continue
        seen_eps.add(ep_url)

        num_el = li.select_one(".epl-num")
        title_el = li.select_one(".epl-title")
        date_el = li.select_one(".epl-date")

        raw_num = num_el.get_text(strip=True) if num_el else ""
        num = clean_episode_number(raw_num)
        ep_title = title_el.get_text(strip=True) if title_el else ""
        date = date_el.get_text(strip=True) if date_el else ""

        episodes.append({
            "num": num,
            "raw_num": raw_num,
            "title": ep_title,
            "url": ep_url,
            "date": date,
        })

    return {
        "success": True,
        "title": title,
        "url": series_url,
        "poster": poster,
        "status": status_text,
        "studio": studio_text,
        "genres": genres,
        "synopsis": synopsis,
        "episodes_count": len(episodes),
        "episodes": episodes,
    }


@app.get("/api/series")
def series_endpoint(url: str = Query(..., description="Series page URL to extract episodes from")):
    """Get anime series details and complete episode list."""
    return get_series_details(url)


# -------------------------------------------------------------
# 4. WEEKLY SCHEDULE ENDPOINT (Home Schedule Scraper & Cache)
# -------------------------------------------------------------

DAY_NAME_MAP = {
    "mon": "Monday",
    "tue": "Tuesday",
    "wed": "Wednesday",
    "thu": "Thursday",
    "fri": "Friday",
    "sat": "Saturday",
    "sun": "Sunday",
}

_SCHEDULE_CACHE = {
    "data": None,
    "timestamp": 0.0,
}
SCHEDULE_CACHE_TTL = 900  # 15 minutes (in seconds)


def parse_weekly_schedule(html_content: str, base_url: str = "https://luciferdonghua.in/") -> dict:
    """Parses the weekly release schedule from luciferdonghua.in HTML."""
    if not html_content:
        return {"success": False, "error": "Empty HTML content.", "days": [], "today": ""}

    soup = BeautifulSoup(html_content, "html.parser")
    sched_box = soup.select_one("#lucifer-schedule") or soup.select_one(".lucifer-sched-box")
    if not sched_box:
        return {"success": False, "error": "Weekly schedule section not found on page.", "days": [], "today": ""}

    days = []
    today_key = ""

    # Parse day selector tabs
    day_tabs = sched_box.select(".lucifer-day-tabs .lucifer-day-tab")
    for tab in day_tabs:
        day_key = tab.get("data-day", "").strip().lower()
        if not day_key:
            continue
        d_el = tab.select_one(".d")
        n_el = tab.select_one(".n")
        d_text = d_el.get_text(strip=True) if d_el else day_key.capitalize()
        count_text = n_el.get_text(strip=True) if n_el else ""

        is_today = "today" in d_text.lower()
        if is_today or (not today_key and "on" in tab.get("class", [])):
            today_key = day_key

        days.append({
            "key": day_key,
            "short_name": day_key.capitalize(),
            "full_name": DAY_NAME_MAP.get(day_key, day_key.capitalize()),
            "label": d_text,
            "count": count_text,
            "is_today": is_today,
            "items": [],
        })

    day_map = {d["key"]: d for d in days}

    # Parse items in each day list
    day_lists = sched_box.select(".lucifer-day-list")
    for d_list in day_lists:
        d_key = d_list.get("data-day", "").strip().lower()
        target_day = day_map.get(d_key)
        if not target_day:
            target_day = {
                "key": d_key,
                "short_name": d_key.capitalize(),
                "full_name": DAY_NAME_MAP.get(d_key, d_key.capitalize()),
                "label": d_key.capitalize(),
                "count": "",
                "is_today": False,
                "items": [],
            }
            days.append(target_day)
            day_map[d_key] = target_day

        for item_a in d_list.select(".lucifer-sched-item"):
            href = item_a.get("href", "").strip()
            if not href:
                continue
            full_url = urljoin(base_url, href)

            img = item_a.select_one("img")
            poster = ""
            if img:
                poster = img.get("src") or img.get("data-src") or ""
                poster = urljoin(base_url, poster)

            t_el = item_a.select_one(".si-t")
            s_el = item_a.select_one(".si-s")
            badge_el = item_a.select_one(".lucifer-badge")

            title = t_el.get_text(strip=True) if t_el else "Unknown Title"
            expected = s_el.get_text(strip=True) if s_el else ""
            badge = badge_el.get_text(strip=True) if badge_el else ""
            is_airing = "today" in badge.lower() or (badge_el and "today" in badge_el.get("class", []))

            if is_airing and not today_key:
                today_key = d_key

            target_day["items"].append({
                "title": title,
                "url": full_url,
                "poster": poster,
                "expected": expected,
                "badge": badge,
                "is_airing_today": is_airing,
            })

    # Default today if still not set
    if not today_key and days:
        today_key = days[0]["key"]

    return {
        "success": True,
        "today": today_key,
        "days": days,
    }


def get_weekly_schedule(force_refresh: bool = False) -> dict:
    """Fetches and caches the weekly broadcast schedule with 15-minute TTL."""
    global _SCHEDULE_CACHE
    now = time.time()
    if not force_refresh and _SCHEDULE_CACHE["data"] and (now - _SCHEDULE_CACHE["timestamp"] < SCHEDULE_CACHE_TTL):
        return {**_SCHEDULE_CACHE["data"], "cached": True}

    raw_html, error = fetch_html("https://luciferdonghua.in/")
    if error or not raw_html:
        # If fetch fails but we have stale cache, gracefully return stale cache
        if _SCHEDULE_CACHE["data"]:
            return {**_SCHEDULE_CACHE["data"], "cached": True, "stale": True}
        return {"success": False, "error": error or "Failed to load schedule from LuciferDonghua.", "days": [], "today": ""}

    schedule_data = parse_weekly_schedule(raw_html, base_url="https://luciferdonghua.in/")
    if schedule_data.get("success"):
        _SCHEDULE_CACHE["data"] = schedule_data
        _SCHEDULE_CACHE["timestamp"] = now
        return {**schedule_data, "cached": False}

    if _SCHEDULE_CACHE["data"]:
        return {**_SCHEDULE_CACHE["data"], "cached": True, "stale": True}
    return schedule_data


@app.get("/api/schedule")
def schedule_endpoint(refresh: bool = Query(False, description="Force refresh the schedule cache")):
    """Get the weekly broadcast schedule for Donghua releases."""
    return get_weekly_schedule(force_refresh=refresh)


# -------------------------------------------------------------
# 5. CROSS-DEVICE CLOUD SYNC LOGIC & ENDPOINTS
# -------------------------------------------------------------

SYNC_STORE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sync_store.json")
_SYNC_LOCK = threading.Lock()


def normalize_sync_key(key: str) -> str:
    """Normalizes sync key: lowercase alphanumeric, hyphens, underscores (2-64 chars)."""
    if not key:
        return ""
    clean = re.sub(r"[^a-z0-9_\-]", "", key.strip().lower())
    return clean


def read_sync_store() -> dict:
    """Safely reads the JSON sync store."""
    if not os.path.exists(SYNC_STORE_PATH):
        return {}
    try:
        with open(SYNC_STORE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def write_sync_store(data: dict) -> bool:
    """Safely writes to the JSON sync store with atomic rename."""
    try:
        os.makedirs(os.path.dirname(SYNC_STORE_PATH), exist_ok=True)
        temp_path = f"{SYNC_STORE_PATH}.tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(temp_path, SYNC_STORE_PATH)
        return True
    except Exception as e:
        print(f"Error writing sync store: {e}")
        return False


class SyncPushRequest(BaseModel):
    key: str = Field(..., min_length=2, max_length=64, description="Secret Sync Passcode/Key")
    bookmarks: Optional[List[dict]] = Field(default_factory=list)
    progress: Optional[dict] = Field(default_factory=dict)


def ep_sort_key(val):
    match = re.search(r'\d+', str(val))
    return (int(match.group()) if match else float('inf'), str(val))


def merge_sync_data(existing: dict, incoming_bookmarks: list, incoming_progress: dict) -> dict:
    """Smart non-destructive bi-directional concatenation/merge of bookmarks and watch progress."""
    now_ms = int(time.time() * 1000)
    existing = existing or {}
    incoming_bookmarks = incoming_bookmarks or []
    incoming_progress = incoming_progress or {}

    # 1. Merge bookmarks by url (preserving all unique bookmarks from both)
    bm_map = {}
    for bm in existing.get("bookmarks", []):
        url = bm.get("url")
        if url:
            bm_map[url] = bm

    for bm in incoming_bookmarks:
        url = bm.get("url")
        if url:
            if url in bm_map:
                # Merge fields, preferring non-empty incoming fields
                merged_item = {**bm_map[url]}
                for k, v in bm.items():
                    if v:
                        merged_item[k] = v
                bm_map[url] = merged_item
            else:
                bm_map[url] = bm

    merged_bookmarks = list(bm_map.values())

    # 2. Merge progress per series
    prog_map = {}
    # First, copy all existing cloud progress
    for series_url, cur in existing.get("progress", {}).items():
        if not series_url:
            continue
        cur_eps = {str(e).strip() for e in cur.get("downloaded_eps", []) if str(e).strip()}
        cur_time = cur.get("timestamp") or cur.get("last_downloaded_at") or 0
        prog_map[series_url] = {
            "downloaded_eps": sorted(list(cur_eps), key=ep_sort_key),
            "last_ep_num": str(cur.get("last_ep_num") or ""),
            "last_ep_title": cur.get("last_ep_title") or "",
            "last_ep_url": cur.get("last_ep_url") or "",
            "last_downloaded_at": cur_time,
            "timestamp": cur_time,
        }

    # Second, merge incoming progress from device
    for series_url, inc_data in incoming_progress.items():
        if not series_url or not isinstance(inc_data, dict):
            continue
        inc_eps = {str(e).strip() for e in inc_data.get("downloaded_eps", []) if str(e).strip()}
        inc_time = inc_data.get("timestamp") or inc_data.get("last_downloaded_at") or 0

        if series_url not in prog_map:
            best_time = inc_time or now_ms
            prog_map[series_url] = {
                "downloaded_eps": sorted(list(inc_eps), key=ep_sort_key),
                "last_ep_num": str(inc_data.get("last_ep_num") or ""),
                "last_ep_title": inc_data.get("last_ep_title") or "",
                "last_ep_url": inc_data.get("last_ep_url") or "",
                "last_downloaded_at": best_time,
                "timestamp": best_time,
            }
        else:
            cur = prog_map[series_url]
            cur_eps = set(cur.get("downloaded_eps", []))
            all_eps = sorted(list(cur_eps | inc_eps), key=ep_sort_key)

            cur_time = cur.get("timestamp") or cur.get("last_downloaded_at") or 0

            # Determine latest episode based on highest timestamp
            if inc_time >= cur_time and inc_data.get("last_ep_num"):
                latest_ep = str(inc_data.get("last_ep_num"))
                latest_title = inc_data.get("last_ep_title") or cur.get("last_ep_title") or ""
                latest_url = inc_data.get("last_ep_url") or cur.get("last_ep_url") or ""
            else:
                latest_ep = str(cur.get("last_ep_num") or inc_data.get("last_ep_num") or "")
                latest_title = cur.get("last_ep_title") or inc_data.get("last_ep_title") or ""
                latest_url = cur.get("last_ep_url") or inc_data.get("last_ep_url") or ""

            best_time = max(cur_time, inc_time) or now_ms
            prog_map[series_url] = {
                "downloaded_eps": all_eps,
                "last_ep_num": latest_ep,
                "last_ep_title": latest_title,
                "last_ep_url": latest_url,
                "last_downloaded_at": best_time,
                "timestamp": best_time,
            }

    return {
        "bookmarks": merged_bookmarks,
        "progress": prog_map,
        "synced_at": now_ms,
    }


@app.get("/api/sync/pull")
def sync_pull_endpoint(key: str = Query(..., description="Secret sync key")):
    """Pulls cloud bookmarks and download history for a given sync key."""
    clean_key = normalize_sync_key(key)
    if len(clean_key) < 2:
        return {"success": False, "error": "Invalid sync key. Minimum 2 alphanumeric characters required."}

    with _SYNC_LOCK:
        store = read_sync_store()
        vault = store.get(clean_key)

    if not vault:
        return {
            "success": True,
            "found": False,
            "key": clean_key,
            "data": None,
            "message": "No existing cloud sync vault found for this key. Ready to create.",
        }

    return {
        "success": True,
        "found": True,
        "key": clean_key,
        "data": vault,
    }


@app.post("/api/sync/push")
def sync_push_endpoint(req: SyncPushRequest):
    """Pushes and non-destructively merges device bookmarks & progress into the cloud vault."""
    clean_key = normalize_sync_key(req.key)
    if len(clean_key) < 2:
        return {"success": False, "error": "Invalid sync key. Minimum 2 alphanumeric characters required."}

    with _SYNC_LOCK:
        store = read_sync_store()
        existing_vault = store.get(clean_key, {"bookmarks": [], "progress": {}})
        merged_vault = merge_sync_data(existing_vault, req.bookmarks or [], req.progress or {})
        store[clean_key] = merged_vault
        write_sync_store(store)

    return {
        "success": True,
        "key": clean_key,
        "synced_at": merged_vault["synced_at"],
        "bookmarks_count": len(merged_vault["bookmarks"]),
        "series_progress_count": len(merged_vault["progress"]),
        "data": merged_vault,
    }


# -------------------------------------------------------------
# 6. STATIC FILE SERVING
# -------------------------------------------------------------

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def serve_index():
    """Serve the single-page frontend application."""
    index_file = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(
            index_file,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
            },
        )
    return {"message": "TheAnimeLink API is running. Frontend index.html not found."}


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "0.0.0.0")
    uvicorn.run("app:app", host=host, port=port, reload=False)
