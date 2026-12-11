from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from typing import List, Optional
from urllib.parse import parse_qs, quote, urljoin, urlparse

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
    if is_dailymotion_link(target_url):
        return {
            "success": True,
            "links": [target_url.strip()],
            "source": "direct_dailymotion",
            "error": None,
        }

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
# 6. DAILYMOTION NATIVE AUTO-DOWNLOADER & MERGER
# -------------------------------------------------------------

_DM_JOBS: dict = {}
_DM_LOCK = threading.Lock()
_DM_JOB_TTL_SECONDS = 1800  # 30 minutes
_DM_MAX_FINISHED_AGE = 900  # 15 minutes after ready/error


class DailymotionInspectRequest(BaseModel):
    url: str = Field(..., description="Dailymotion embed or video URL")


class DailymotionDownloadRequest(BaseModel):
    url: str = Field(..., description="Dailymotion embed or video URL")
    format_index: Optional[int] = Field(None, description="Optional index into inspected formats list; defaults to 720p (lowest kbps) > 808p (lowest kbps)")
    filename: Optional[str] = Field(None, description="Preferred base filename without extension")


def get_ffmpeg_exe() -> Optional[str]:
    """Resolves FFmpeg executable from system PATH or imageio-ffmpeg package."""
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg  # type: ignore
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def sanitize_filename(name: str, fallback: str = "episode") -> str:
    """Sanitizes a string into a safe MP4 filename stem."""
    if not name or not isinstance(name, str):
        return fallback
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._-")
    if not cleaned:
        return fallback
    return cleaned[:140]


def extract_dailymotion_video_id(url: str) -> Optional[str]:
    """Extracts the Dailymotion video ID from embed, geo player, watch, or dai.ly URLs."""
    if not url or not isinstance(url, str):
        return None
    raw = url.strip()
    parsed = urlparse(raw)
    qs = parse_qs(parsed.query)
    if "video" in qs and qs["video"]:
        vid = qs["video"][0].strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{5,32}", vid):
            return vid

    patterns = [
        r"/embed/video/([A-Za-z0-9_-]{5,32})",
        r"/video/([A-Za-z0-9_-]{5,32})",
        r"dai\.ly/([A-Za-z0-9_-]{5,32})",
    ]
    for pat in patterns:
        m = re.search(pat, raw, re.I)
        if m:
            return m.group(1)
    return None


_DM_TLS = threading.local()

_DM_CORS_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://geo.dailymotion.com/",
    "Origin": "https://geo.dailymotion.com",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-site",
}

_DM_REFERER_ONLY_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://geo.dailymotion.com/",
}

_DM_APP_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
}


def _create_dm_session(cookies: Optional[dict] = None):
    """Creates a Chrome 124 impersonated session for Dailymotion with optional DM_PROXY & seed cookies."""
    proxy = (os.environ.get("DM_PROXY") or "").strip() or None
    proxies = {"http": proxy, "https": proxy} if proxy else None
    sess = requests.Session(impersonate="chrome124", proxies=proxies)
    if cookies:
        for k, v in cookies.items():
            sess.cookies.set(k, v, domain=".dailymotion.com")
    return sess


def _dm_request_with_retry(url: str, tries: int = 4, timeout: int = 25, binary: bool = False):
    """Fetches a Dailymotion API/CDN resource using Chrome 124 TLS impersonation with retries."""
    headers = getattr(_DM_TLS, "headers", None) or _DM_CORS_HEADERS
    sess = getattr(_DM_TLS, "session", None)
    proxy = (os.environ.get("DM_PROXY") or "").strip() or None
    proxies = {"http": proxy, "https": proxy} if proxy else None

    last_err = None
    last_status = None
    for attempt in range(tries):
        try:
            if sess is not None:
                resp = sess.get(url, timeout=timeout, headers=headers)
            else:
                resp = requests.get(
                    url,
                    impersonate="chrome124",
                    timeout=timeout,
                    headers=headers,
                    proxies=proxies,
                )
            last_status = resp.status_code
            resp.raise_for_status()
            return resp.content if binary else resp.text
        except Exception as e:
            last_err = e
            # Do not retry multiple times on hard HTTP 403/404 within a single header mode
            if last_status in (403, 404):
                break
            if attempt < tries - 1:
                time.sleep(0.4 * (attempt + 1))
    raise RuntimeError(f"Failed fetching Dailymotion resource: {last_err}")


def parse_m3u8_attributes(attr_str: str) -> dict:
    """Parses HLS tag attributes safely, preserving commas inside quoted values."""
    attrs = {}
    for key, val in re.findall(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)', attr_str or ""):
        v = val.strip()
        if len(v) >= 2 and v.startswith('"') and v.endswith('"'):
            v = v[1:-1]
        attrs[key] = v
    return attrs


def _friendly_codec_label(codecs_str: str) -> str:
    """Maps raw HLS CODECS string into human-readable codec name."""
    c = (codecs_str or "").lower()
    if "av01" in c:
        return "AV1"
    if "hev1" in c or "hvc1" in c:
        return "HEVC"
    if "avc1" in c:
        return "H.264"
    if "vp9" in c or "vp09" in c:
        return "VP9"
    return codecs_str or "MP4"


def parse_dailymotion_master_m3u8(master_text: str, master_url: str) -> dict:
    """Parses a Dailymotion master M3U8 manifest into video variants and audio tracks."""
    lines = [line.strip() for line in (master_text or "").splitlines() if line.strip()]
    audio_tracks = []
    video_variants = []

    for idx, line in enumerate(lines):
        if line.startswith("#EXT-X-MEDIA:"):
            attrs = parse_m3u8_attributes(line[len("#EXT-X-MEDIA:"):])
            if attrs.get("TYPE", "").upper() == "AUDIO" and attrs.get("URI"):
                audio_tracks.append({
                    "group_id": attrs.get("GROUP-ID", ""),
                    "name": attrs.get("NAME", "(original)"),
                    "default": attrs.get("DEFAULT", "").upper() == "YES",
                    "autoselect": attrs.get("AUTOSELECT", "").upper() == "YES",
                    "uri": urljoin(master_url, attrs["URI"]),
                })
        elif line.startswith("#EXT-X-STREAM-INF:"):
            attrs = parse_m3u8_attributes(line[len("#EXT-X-STREAM-INF:"):])
            # Next non-comment line is the stream URI
            stream_uri = ""
            for j in range(idx + 1, len(lines)):
                if not lines[j].startswith("#"):
                    stream_uri = urljoin(master_url, lines[j])
                    break
            if not stream_uri:
                continue

            bandwidth = int(attrs.get("BANDWIDTH", "0") or "0")
            kbps = round(bandwidth / 1000) if bandwidth else 0
            res_str = attrs.get("RESOLUTION", "")
            width, height = 0, 0
            if "x" in res_str.lower():
                parts = res_str.lower().split("x", 1)
                try:
                    width = int(parts[0])
                    height = int(parts[1])
                except ValueError:
                    width, height = 0, 0

            name_tag = attrs.get("NAME", "").strip()
            if not height and name_tag.isdigit():
                height = int(name_tag)

            codecs = attrs.get("CODECS", "")
            codec_label = _friendly_codec_label(codecs)

            video_variants.append({
                "index": len(video_variants),
                "width": width,
                "height": height,
                "resolution": f"{width}x{height}" if width and height else (name_tag or "unknown"),
                "name": name_tag or (str(height) if height else "unknown"),
                "bandwidth": bandwidth,
                "kbps": kbps,
                "codecs": codecs,
                "codec_label": codec_label,
                "audio_group": attrs.get("AUDIO", ""),
                "uri": stream_uri,
                "kind": "hls",
                "label": f"{height or name_tag}p • {kbps} kbps ({codec_label})",
            })

    return {
        "audio_tracks": audio_tracks,
        "video_variants": video_variants,
    }


def select_preferred_dailymotion_variant(variants: list) -> tuple[Optional[dict], str]:
    """Selects video stream using rule: 720 (lowest kbps) > 808 (lowest kbps), with sensible fallbacks."""
    if not variants:
        return None, "No video variants available"

    def _bitrate_key(v: dict) -> tuple:
        bw = v.get("bandwidth") or 0
        # Sort unknown bitrate (0) after known positive bitrates
        return (0 if bw > 0 else 1, bw, v.get("index", 0))

    # Tier 1: Exact pixel height 720 (lowest kbps)
    h720 = [v for v in variants if v.get("height") == 720]
    if h720:
        chosen = sorted(h720, key=_bitrate_key)[0]
        return chosen, "Matched 720p (lowest kbps)"

    # Tier 2: Exact pixel height 808 (lowest kbps — standard 2.35:1 1080p ultrawide height)
    h808 = [v for v in variants if v.get("height") == 808]
    if h808:
        chosen = sorted(h808, key=_bitrate_key)[0]
        return chosen, "720p unavailable; matched 808p (lowest kbps)"

    # Fallback 1: Dailymotion stream tag NAME="720" (e.g. 1280x536 if neither 720 nor 808 pixel height exists)
    n720 = [v for v in variants if str(v.get("name", "")).strip() == "720"]
    if n720:
        chosen = sorted(n720, key=_bitrate_key)[0]
        return chosen, "Matched Dailymotion '720' tier (lowest kbps)"

    # Fallback 2: Highest resolution <= 1080p, lowest kbps at that resolution
    hd_or_less = [v for v in variants if 0 < (v.get("height") or 0) <= 1080]
    if hd_or_less:
        chosen = sorted(hd_or_less, key=lambda v: (-v.get("height", 0), _bitrate_key(v)))[0]
        return chosen, f"720p/808p unavailable; fallback to {chosen.get('height')}p"

    # Fallback 3: Lowest overall positive bitrate variant
    chosen = sorted(variants, key=_bitrate_key)[0]
    return chosen, "Fallback to default available format"


def select_default_audio_track(audio_tracks: list, preferred_group_id: Optional[str]) -> Optional[dict]:
    """Selects the default matching audio track (mirroring SaveTheVideo Merge default audio)."""
    if not audio_tracks:
        return None
    if preferred_group_id:
        matching = [a for a in audio_tracks if a.get("group_id") == preferred_group_id]
        if matching:
            defaults = [a for a in matching if a.get("default")]
            return defaults[0] if defaults else matching[0]
    defaults = [a for a in audio_tracks if a.get("default")]
    return defaults[0] if defaults else audio_tracks[0]


def _extract_player_config_stream(embed_html: str) -> Optional[str]:
    """Extracts criticalMetadata.stream.url from geo.dailymotion.com __PLAYER_CONFIG__."""
    m = re.search(r"window\.__PLAYER_CONFIG__\s*=\s*(\{.*\})", embed_html or "")
    if not m:
        return None
    try:
        cfg, _ = json.JSONDecoder().raw_decode(m.group(1))
        return ((cfg.get("criticalMetadata") or {}).get("stream") or {}).get("url")
    except Exception:
        return None


def inspect_dailymotion_url(url: str, include_session_state: bool = False) -> dict:
    """Inspects a Dailymotion URL, resolves available formats, and applies 720 > 808 preference."""
    video_id = extract_dailymotion_video_id(url)
    if not video_id:
        return {
            "success": False,
            "error": "Could not extract a valid Dailymotion video ID from this URL.",
        }

    sess = _create_dm_session()
    prev_sess = getattr(_DM_TLS, "session", None)
    prev_headers = getattr(_DM_TLS, "headers", None)
    _DM_TLS.session = sess
    _DM_TLS.headers = _DM_CORS_HEADERS
    winning_headers = _DM_CORS_HEADERS

    try:
        meta_url = (
            f"https://www.dailymotion.com/player/metadata/video/{quote(video_id)}"
            f"?embedder=https://luciferdonghua.in/&integration=inline"
        )
        try:
            meta_text = _dm_request_with_retry(meta_url, tries=3, timeout=20, binary=False)
            meta = json.loads(meta_text)
        except Exception as e:
            return {
                "success": False,
                "error": f"Failed to fetch Dailymotion metadata: {str(e)}",
            }

        if isinstance(meta, dict) and meta.get("error"):
            err_msg = meta["error"].get("message") if isinstance(meta["error"], dict) else str(meta["error"])
            return {"success": False, "error": f"Dailymotion error: {err_msg}"}

        title = meta.get("title") or f"Dailymotion_{video_id}"
        duration = meta.get("duration") or 0
        qualities = meta.get("qualities") or {}

        variants = []
        audio_tracks = []
        last_manifest_err = None

        auto_list = qualities.get("auto") or []
        primary_master_url = auto_list[0].get("url") if (auto_list and isinstance(auto_list, list)) else None

        # Fast-path primary manifest attempt
        if primary_master_url:
            try:
                master_text = _dm_request_with_retry(primary_master_url, tries=3, timeout=20, binary=False)
                parsed = parse_dailymotion_master_m3u8(master_text, primary_master_url)
                variants = parsed["video_variants"]
                audio_tracks = parsed["audio_tracks"]
            except Exception as e:
                last_manifest_err = str(e)

        # Multi-strategy recovery if primary manifest failed (e.g. HTTP 403 due to missing session cookies or headers)
        if not variants and last_manifest_err:
            # Strategy A: Retrying primary URL without Origin header
            _DM_TLS.headers = _DM_REFERER_ONLY_HEADERS
            try:
                master_text = _dm_request_with_retry(primary_master_url, tries=2, timeout=20, binary=False)
                parsed = parse_dailymotion_master_m3u8(master_text, primary_master_url)
                if parsed["video_variants"]:
                    variants = parsed["video_variants"]
                    audio_tracks = parsed["audio_tracks"]
                    winning_headers = _DM_REFERER_ONLY_HEADERS
            except Exception as e:
                last_manifest_err = str(e)

        if not variants and last_manifest_err:
            # Strategy B: Warm up geo.dailymotion.com embed session (ts/v1st cookies) + __PLAYER_CONFIG__ & dmTs/dmV1st metadata
            embed_page_url = url.strip() if "/player/" in url else f"https://geo.dailymotion.com/player.html?video={quote(video_id)}"
            try:
                _DM_TLS.headers = {
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": "https://luciferdonghua.in/",
                    "Sec-Fetch-Dest": "iframe",
                    "Sec-Fetch-Mode": "navigate",
                    "Sec-Fetch-Site": "cross-site",
                }
                embed_html = _dm_request_with_retry(embed_page_url, tries=2, timeout=20, binary=False)
                cookies_dict = sess.cookies.get_dict()
                candidate_urls = []

                cfg_stream = _extract_player_config_stream(embed_html)
                if cfg_stream:
                    candidate_urls.append(cfg_stream)

                dm_ts = cookies_dict.get("ts")
                dm_v1st = cookies_dict.get("v1st")
                if dm_ts and dm_v1st:
                    seeded_meta_url = (
                        f"https://www.dailymotion.com/player/metadata/video/{quote(video_id)}"
                        f"?embedder=https://luciferdonghua.in/&integration=inline"
                        f"&dmTs={quote(str(dm_ts))}&dmV1st={quote(str(dm_v1st))}"
                    )
                    _DM_TLS.headers = _DM_CORS_HEADERS
                    seeded_meta = json.loads(_dm_request_with_retry(seeded_meta_url, tries=2, timeout=20, binary=False))
                    s_auto = (seeded_meta.get("qualities") or {}).get("auto") or []
                    if s_auto and isinstance(s_auto, list) and s_auto[0].get("url"):
                        candidate_urls.append(s_auto[0]["url"])

                for cand_url in candidate_urls:
                    for hdr_mode in (_DM_CORS_HEADERS, _DM_REFERER_ONLY_HEADERS):
                        _DM_TLS.headers = hdr_mode
                        try:
                            m_text = _dm_request_with_retry(cand_url, tries=1, timeout=20, binary=False)
                            parsed = parse_dailymotion_master_m3u8(m_text, cand_url)
                            if parsed["video_variants"]:
                                variants = parsed["video_variants"]
                                audio_tracks = parsed["audio_tracks"]
                                winning_headers = hdr_mode
                                break
                        except Exception as e:
                            last_manifest_err = str(e)
                    if variants:
                        break
            except Exception as e:
                last_manifest_err = str(e)

        if not variants and last_manifest_err:
            # Strategy C: Mobile app client endpoint (app=com.dailymotion.neon) with clean non-Origin headers
            try:
                app_sess = _create_dm_session()
                _DM_TLS.session = app_sess
                _DM_TLS.headers = _DM_APP_HEADERS
                neon_meta_url = f"https://www.dailymotion.com/player/metadata/video/{quote(video_id)}?app=com.dailymotion.neon"
                neon_meta = json.loads(_dm_request_with_retry(neon_meta_url, tries=2, timeout=20, binary=False))
                n_auto = (neon_meta.get("qualities") or {}).get("auto") or []
                if n_auto and isinstance(n_auto, list) and n_auto[0].get("url"):
                    n_url = n_auto[0]["url"]
                    m_text = _dm_request_with_retry(n_url, tries=2, timeout=20, binary=False)
                    parsed = parse_dailymotion_master_m3u8(m_text, n_url)
                    if parsed["video_variants"]:
                        variants = parsed["video_variants"]
                        audio_tracks = parsed["audio_tracks"]
                        sess = app_sess
                        winning_headers = _DM_APP_HEADERS
            except Exception as e:
                last_manifest_err = str(e)

        # Progressive fallback if no HLS auto manifest variants were found
        if not variants:
            for q_key, q_items in qualities.items():
                if q_key == "auto" or not isinstance(q_items, list):
                    continue
                for item in q_items:
                    if item.get("url"):
                        h = int(q_key) if str(q_key).isdigit() else 0
                        variants.append({
                            "index": len(variants),
                            "width": 0,
                            "height": h,
                            "resolution": f"{h}p" if h else q_key,
                            "name": str(q_key),
                            "bandwidth": 0,
                            "kbps": 0,
                            "codecs": item.get("type", "video/mp4"),
                            "codec_label": "MP4",
                            "audio_group": "",
                            "uri": item["url"],
                            "kind": "progressive",
                            "label": f"{q_key}p (Direct MP4)",
                        })

        if not variants and last_manifest_err:
            is_403 = "403" in str(last_manifest_err)
            if is_403:
                return {
                    "success": False,
                    "blocked_by_cdn": True,
                    "error": (
                        "Dailymotion CDN returned HTTP 403 for this cloud server IP. "
                        "Use 'Open in SaveTheVideo' below on the hosted site, or run TheAnimeLink locally on your PC to use direct MP4 merge."
                    ),
                }
            return {"success": False, "error": f"Failed to load Dailymotion HLS manifest: {last_manifest_err}"}

        if not variants:
            return {"success": False, "error": "No downloadable video streams were exposed by Dailymotion."}

        preferred, reason = select_preferred_dailymotion_variant(variants)
        default_audio = select_default_audio_track(audio_tracks, preferred.get("audio_group") if preferred else None)

        result = {
            "success": True,
            "video_id": video_id,
            "title": title,
            "duration": duration,
            "selected_index": preferred["index"] if preferred else 0,
            "selection_reason": reason,
            "selected_format": preferred,
            "default_audio": default_audio,
            "audio_tracks": audio_tracks,
            "formats": variants,
            "ffmpeg_available": get_ffmpeg_exe() is not None,
        }
        if include_session_state:
            result["_session_cookies"] = sess.cookies.get_dict()
            result["_winning_headers"] = winning_headers
        return result
    finally:
        _DM_TLS.session = prev_sess
        _DM_TLS.headers = prev_headers


def _cleanup_expired_dm_jobs():
    """Removes old finished or stale Dailymotion download jobs and their temp directories."""
    now = time.time()
    to_remove = []
    with _DM_LOCK:
        for jid, job in list(_DM_JOBS.items()):
            age = now - job.get("created_at", now)
            finished_at = job.get("finished_at")
            if age > _DM_JOB_TTL_SECONDS or (finished_at and (now - finished_at) > _DM_MAX_FINISHED_AGE):
                to_remove.append((jid, job.get("temp_dir")))
                _DM_JOBS.pop(jid, None)
    for _, tdir in to_remove:
        if tdir and os.path.isdir(tdir):
            shutil.rmtree(tdir, ignore_errors=True)


def _update_dm_job(job_id: str, **fields):
    with _DM_LOCK:
        if job_id in _DM_JOBS:
            _DM_JOBS[job_id].update(fields)


def _is_dm_job_cancelled(job_id: str) -> bool:
    with _DM_LOCK:
        job = _DM_JOBS.get(job_id)
        return bool(job and job.get("cancelled"))


def _parse_child_m3u8(playlist_text: str, playlist_url: str) -> tuple[Optional[str], list]:
    """Extracts optional #EXT-X-MAP init segment URI and ordered segment URLs from a media playlist."""
    init_uri = None
    segment_uris = []
    for raw_line in (playlist_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-MAP:"):
            attrs = parse_m3u8_attributes(line[len("#EXT-X-MAP:"):])
            if attrs.get("URI"):
                init_uri = urljoin(playlist_url, attrs["URI"])
        elif not line.startswith("#"):
            segment_uris.append(urljoin(playlist_url, line))
    return init_uri, segment_uris


def _download_hls_track(
    playlist_url: str,
    dest_path: str,
    job_id: str,
    on_segment_done,
    seed_cookies: Optional[dict] = None,
    headers: Optional[dict] = None,
) -> int:
    """Downloads an HLS track (init + segments) using bounded concurrency and writes sequentially to disk."""
    pl_text = _dm_request_with_retry(playlist_url, tries=4, timeout=25, binary=False)
    init_uri, seg_uris = _parse_child_m3u8(pl_text, playlist_url)
    if not seg_uris:
        raise RuntimeError("Empty HLS segment playlist returned by Dailymotion.")

    items = []
    if init_uri:
        items.append((0, init_uri))
    offset = 1 if init_uri else 0
    for idx, su in enumerate(seg_uris):
        items.append((idx + offset, su))

    total_bytes = 0
    seg_dir = f"{dest_path}_parts"
    os.makedirs(seg_dir, exist_ok=True)
    worker_tls = threading.local()

    def fetch_slot(slot_idx: int, uri: str) -> int:
        if _is_dm_job_cancelled(job_id):
            raise RuntimeError("Download cancelled by user.")
        # Each worker thread keeps its own curl_cffi Session seeded with inspect cookies
        if not getattr(worker_tls, "session", None):
            worker_tls.session = _create_dm_session(seed_cookies)
        _DM_TLS.session = worker_tls.session
        _DM_TLS.headers = headers or _DM_CORS_HEADERS
        data = _dm_request_with_retry(uri, tries=4, timeout=35, binary=True)
        part_path = os.path.join(seg_dir, f"{slot_idx:06d}.part")
        with open(part_path, "wb") as pf:
            pf.write(data)
        return len(data)

    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(fetch_slot, slot_idx, uri) for slot_idx, uri in items]
            for fut in as_completed(futures):
                if _is_dm_job_cancelled(job_id):
                    raise RuntimeError("Download cancelled by user.")
                chunk_bytes = fut.result()
                total_bytes += chunk_bytes
                on_segment_done(chunk_bytes)

        with open(dest_path, "wb") as out_f:
            for slot_idx, _ in items:
                part_path = os.path.join(seg_dir, f"{slot_idx:06d}.part")
                with open(part_path, "rb") as pf:
                    shutil.copyfileobj(pf, out_f)
                os.remove(part_path)
    finally:
        shutil.rmtree(seg_dir, ignore_errors=True)

    return total_bytes


def _run_dailymotion_download_job(
    job_id: str,
    url: str,
    format_index: Optional[int],
    custom_filename: Optional[str],
):
    """Background worker that downloads selected Dailymotion video + default audio and merges to MP4."""
    temp_dir = tempfile.mkdtemp(prefix=f"tal_dm_{job_id}_")
    _update_dm_job(job_id, temp_dir=temp_dir, status="inspecting", stage="Inspecting Dailymotion streams...", progress=2)

    try:
        try:
            info = inspect_dailymotion_url(url, include_session_state=True)
        except TypeError:
            # Compatibility if inspect_dailymotion_url is patched in unit tests without kwargs
            info = inspect_dailymotion_url(url)
        if not info.get("success"):
            raise RuntimeError(info.get("error") or "Failed to inspect Dailymotion video.")

        seed_cookies = info.get("_session_cookies") or {}
        win_headers = info.get("_winning_headers") or _DM_CORS_HEADERS
        _DM_TLS.session = _create_dm_session(seed_cookies)
        _DM_TLS.headers = win_headers

        if _is_dm_job_cancelled(job_id):
            raise RuntimeError("Download cancelled by user.")

        formats = info["formats"]
        chosen = None
        reason = info.get("selection_reason", "")
        if format_index is not None and 0 <= format_index < len(formats):
            chosen = formats[format_index]
            reason = "User-selected format"
        else:
            chosen = info.get("selected_format") or formats[0]

        audio_tracks = info.get("audio_tracks") or []
        audio_track = select_default_audio_track(audio_tracks, chosen.get("audio_group"))

        stem = sanitize_filename(custom_filename or info.get("title") or f"dailymotion_{info.get('video_id')}", fallback="episode")
        final_filename = f"{stem}.mp4"
        output_path = os.path.join(temp_dir, "merged_output.mp4")

        _update_dm_job(
            job_id,
            status="downloading",
            selected_label=chosen.get("label", ""),
            selection_reason=reason,
            filename=final_filename,
            stage=f"Downloading {chosen.get('label', 'video')}...",
            progress=5,
        )

        # Direct progressive fallback (if no HLS)
        if chosen.get("kind") == "progressive":
            raw_bytes = _dm_request_with_retry(chosen["uri"], tries=3, timeout=120, binary=True)
            with open(output_path, "wb") as f:
                f.write(raw_bytes)
            _update_dm_job(
                job_id,
                status="ready",
                progress=100,
                stage="Ready to save!",
                downloaded_mb=round(len(raw_bytes) / (1024 * 1024), 2),
                output_path=output_path,
                file_size=len(raw_bytes),
                download_url=f"/api/dailymotion/file/{job_id}",
                finished_at=time.time(),
            )
            return

        # Pre-count total segments across video + audio for accurate live progress
        v_pl_text = _dm_request_with_retry(chosen["uri"], tries=4, timeout=25, binary=False)
        v_init, v_segs = _parse_child_m3u8(v_pl_text, chosen["uri"])
        total_parts = len(v_segs) + (1 if v_init else 0)

        a_parts = 0
        if audio_track and audio_track.get("uri"):
            a_pl_text = _dm_request_with_retry(audio_track["uri"], tries=4, timeout=25, binary=False)
            a_init, a_segs = _parse_child_m3u8(a_pl_text, audio_track["uri"])
            a_parts = len(a_segs) + (1 if a_init else 0)
            total_parts += a_parts

        state = {"done_parts": 0, "bytes": 0, "lock": threading.Lock()}

        def on_part(byte_count: int):
            with state["lock"]:
                state["done_parts"] += 1
                state["bytes"] += byte_count
                done = state["done_parts"]
                total = max(total_parts, 1)
                pct = min(88, 6 + int((done / total) * 82))
                mb = round(state["bytes"] / (1024 * 1024), 1)
            _update_dm_job(
                job_id,
                progress=pct,
                downloaded_mb=mb,
                stage=f"Downloading video & default audio ({done}/{total} parts, {mb} MB)...",
            )

        video_track_path = os.path.join(temp_dir, "video_track.mp4")
        _download_hls_track(chosen["uri"], video_track_path, job_id, on_part, seed_cookies=seed_cookies, headers=win_headers)

        audio_track_path = None
        if audio_track and audio_track.get("uri"):
            audio_track_path = os.path.join(temp_dir, "audio_track.mp4")
            _download_hls_track(audio_track["uri"], audio_track_path, job_id, on_part, seed_cookies=seed_cookies, headers=win_headers)

        if _is_dm_job_cancelled(job_id):
            raise RuntimeError("Download cancelled by user.")

        _update_dm_job(job_id, status="merging", progress=92, stage="Merging video + audio into MP4...")

        ffmpeg_exe = get_ffmpeg_exe()
        if not ffmpeg_exe:
            if not audio_track_path:
                shutil.move(video_track_path, output_path)
            else:
                raise RuntimeError("FFmpeg is not installed on this server to merge audio and video.")
        else:
            cmd = [ffmpeg_exe, "-y", "-i", video_track_path]
            if audio_track_path:
                cmd.extend(["-i", audio_track_path, "-map", "0:v:0", "-map", "1:a:0"])
            cmd.extend(["-c", "copy", "-movflags", "+faststart", output_path])
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if proc.returncode != 0 or not os.path.exists(output_path):
                err_tail = (proc.stderr or "")[-400:]
                raise RuntimeError(f"FFmpeg merge failed (code {proc.returncode}): {err_tail}")

        # Remove raw track inputs immediately after merge to keep disk footprint minimal
        for p in (video_track_path, audio_track_path):
            if p and os.path.exists(p):
                os.remove(p)

        final_size = os.path.getsize(output_path)
        _update_dm_job(
            job_id,
            status="ready",
            progress=100,
            stage="Merged MP4 Ready!",
            downloaded_mb=round(final_size / (1024 * 1024), 2),
            output_path=output_path,
            file_size=final_size,
            download_url=f"/api/dailymotion/file/{job_id}",
            finished_at=time.time(),
        )
    except Exception as exc:
        _update_dm_job(
            job_id,
            status="error",
            progress=0,
            stage="Download failed",
            error=str(exc),
            finished_at=time.time(),
        )
    finally:
        _DM_TLS.session = None
        _DM_TLS.headers = None


@app.post("/api/dailymotion/inspect")
def dailymotion_inspect_endpoint(payload: DailymotionInspectRequest):
    """Inspects a Dailymotion URL and returns formats plus the auto-selected 720 > 808 option."""
    return inspect_dailymotion_url(payload.url)


@app.post("/api/dailymotion/download")
def dailymotion_download_endpoint(payload: DailymotionDownloadRequest):
    """Starts an asynchronous background Dailymotion download + FFmpeg MP4 merge job."""
    _cleanup_expired_dm_jobs()
    vid = extract_dailymotion_video_id(payload.url)
    if not vid:
        return {"success": False, "error": "Invalid Dailymotion URL."}

    job_id = uuid.uuid4().hex[:12]
    with _DM_LOCK:
        _DM_JOBS[job_id] = {
            "job_id": job_id,
            "video_id": vid,
            "status": "queued",
            "progress": 0,
            "stage": "Queued...",
            "downloaded_mb": 0,
            "selected_label": "",
            "selection_reason": "",
            "filename": "",
            "file_size": 0,
            "download_url": "",
            "output_path": "",
            "temp_dir": "",
            "error": None,
            "cancelled": False,
            "created_at": time.time(),
            "finished_at": None,
        }

    t = threading.Thread(
        target=_run_dailymotion_download_job,
        args=(job_id, payload.url, payload.format_index, payload.filename),
        daemon=True,
    )
    t.start()

    return {"success": True, "job_id": job_id}


@app.get("/api/dailymotion/status/{job_id}")
def dailymotion_status_endpoint(job_id: str):
    """Returns current progress and download URL (when ready) for a Dailymotion merge job."""
    with _DM_LOCK:
        job = _DM_JOBS.get(job_id)
        if not job:
            return {"success": False, "status": "not_found", "error": "Download job expired or not found."}
        return {
            "success": True,
            "job_id": job["job_id"],
            "status": job["status"],
            "progress": job["progress"],
            "stage": job["stage"],
            "downloaded_mb": job["downloaded_mb"],
            "selected_label": job["selected_label"],
            "selection_reason": job["selection_reason"],
            "filename": job["filename"],
            "file_size": job["file_size"],
            "download_url": job["download_url"],
            "error": job["error"],
        }


@app.get("/api/dailymotion/file/{job_id}")
def dailymotion_file_endpoint(job_id: str):
    """Serves the merged MP4 file as a browser download attachment."""
    with _DM_LOCK:
        job = _DM_JOBS.get(job_id)
        if not job or job.get("status") != "ready":
            return {"success": False, "error": "Merged file is not ready or has expired."}
        output_path = job.get("output_path", "")
        filename = job.get("filename") or "episode.mp4"

    if not output_path or not os.path.exists(output_path):
        return {"success": False, "error": "Merged output file no longer exists on disk."}

    return FileResponse(
        path=output_path,
        media_type="video/mp4",
        filename=filename,
    )


@app.post("/api/dailymotion/cancel/{job_id}")
def dailymotion_cancel_endpoint(job_id: str):
    """Cancels an in-progress Dailymotion download job."""
    with _DM_LOCK:
        job = _DM_JOBS.get(job_id)
        if not job:
            return {"success": False, "error": "Job not found."}
        job["cancelled"] = True
    return {"success": True, "job_id": job_id}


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
