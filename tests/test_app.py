import os
import sys
import unittest
from unittest.mock import MagicMock, patch

# Ensure root directory is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from app import (
    app,
    is_dailymotion_link,
    extract_dailymotion_fallback,
    extract_dailymotion_video_id,
    parse_dailymotion_master_m3u8,
    select_preferred_dailymotion_variant,
    select_default_audio_track,
    extract_video_links,
    search_donghua,
    get_series_details,
    parse_weekly_schedule,
    get_weekly_schedule,
    _SCHEDULE_CACHE,
)

client = TestClient(app)


class TestTheAnimeLinkExtractor(unittest.TestCase):

    def test_static_index_serving(self):
        """Verify root / serves HTML application."""
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("TheAnimeLink", response.text)
        self.assertIn("Universal Donghua Hub", response.text)

    def test_static_assets_serving(self):
        """Verify static CSS and JS are served properly."""
        index_res = client.get("/")
        self.assertEqual(index_res.status_code, 200)
        self.assertIn("modal-dm-auto-box", index_res.text)
        self.assertIn("modal-dm-download-btn", index_res.text)
        self.assertIn("batch-mode-select", index_res.text)
        self.assertIn("v=2.7.0", index_res.text)

        css_res = client.get("/static/style.css")
        self.assertEqual(css_res.status_code, 200)
        self.assertIn("--bg-base", css_res.text)
        self.assertIn(".ep-btn.today-episode", css_res.text)
        self.assertIn(".dm-auto-box", css_res.text)

        js_res = client.get("/static/script.js")
        self.assertEqual(js_res.status_code, 200)
        self.assertIn("theanimelink_bookmarks", js_res.text)
        self.assertIn("isEpisodeReleasedToday", js_res.text)
        self.assertIn("syncWithCloud", js_res.text)
        self.assertIn("runDailymotionDownloadJob", js_res.text)

    def test_extract_dailymotion_fallback_regex(self):
        """Verify regex extraction of quoted Dailymotion URLs, bad link filtering, and prioritization."""
        sample_html = r"""
        <script>
            var player1 = "https://www.dailymotion.com/embed/video/x80xyz";
            var badScript = "https://geo.dailymotion.com/player/xbj0x.js";
            var badCrawler = "https://www.dailymotion.com/crawler/video/xb43b0y";
            var topPriority = "https://geo.dailymotion.com/player/xbj0x.html?video=k60cyxZWPfcWNSJtE4i";
            var duplicate = "https://www.dailymotion.com/embed/video/x80xyz";
        </script>
        """
        extracted = extract_dailymotion_fallback(sample_html)
        # Should filter out .js and crawler, leaving topPriority and player1
        self.assertEqual(len(extracted), 2)
        self.assertEqual(extracted[0], "https://geo.dailymotion.com/player/xbj0x.html?video=k60cyxZWPfcWNSJtE4i")
        self.assertEqual(extracted[1], "https://www.dailymotion.com/embed/video/x80xyz")

    def test_invalid_url_format(self):
        """Verify error response on invalid URL."""
        res = client.post("/api/extract", json={"url": "not-a-valid-url"})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertFalse(data["success"])
        self.assertIn("Invalid URL format", data["error"])

    @patch("app.requests.get")
    def test_stage1_pembed_div_iframe(self, mock_get):
        """Verify Stage 1 extraction from #pembed div iframe."""
        mock_response = MagicMock()
        mock_response.text = """
        <html>
            <body>
                <div id="pembed">
                    <div>
                        <iframe src="https://www.dailymotion.com/embed/video/k5678" width="100%" height="100%"></iframe>
                    </div>
                </div>
            </body>
        </html>
        """
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        response = client.post("/api/extract", json={"url": "https://anime-site.com/watch/ep-1"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source"], "iframe_selector")
        self.assertEqual(data["links"], ["https://www.dailymotion.com/embed/video/k5678"])

    @patch("app.requests.get")
    def test_stage1_pembed_iframe_relative_url(self, mock_get):
        """Verify Stage 1 extraction with relative iframe src resolved to absolute URL."""
        mock_response = MagicMock()
        mock_response.text = """
        <html>
            <body>
                <div id="pembed">
                    <iframe src="/player/stream?id=999"></iframe>
                </div>
            </body>
        </html>
        """
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        response = client.post("/api/extract", json={"url": "https://anime-site.com/watch/ep-2"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source"], "iframe_selector")
        self.assertEqual(data["links"], ["https://anime-site.com/player/stream?id=999"])

    @patch("app.requests.get")
    def test_stage2_dailymotion_fallback(self, mock_get):
        """Verify Stage 2 extraction when #pembed is missing but HTML contains Dailymotion link."""
        mock_response = MagicMock()
        mock_response.text = """
        <html>
            <body>
                <script>
                    const videoSrc = "https://www.dailymotion.com/embed/video/x998877";
                </script>
            </body>
        </html>
        """
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        response = client.post("/api/extract", json={"url": "https://anime-site.com/watch/ep-3"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source"], "dailymotion_fallback")
        self.assertEqual(data["links"], ["https://www.dailymotion.com/embed/video/x998877"])

    @patch("app.requests.get")
    def test_pembed_non_dm_with_dm_in_html_prioritizes_dailymotion(self, mock_get):
        """Verify that when #pembed has a non-Dailymotion stream, but Dailymotion is present elsewhere,
        Dailymotion gets top priority (index 0) and the #pembed stream is kept as fallback."""
        mock_response = MagicMock()
        mock_response.text = """
        <html>
            <body>
                <div id="pembed">
                    <div>
                        <iframe src="https://otherstream.com/embed/xyz789"></iframe>
                    </div>
                </div>
                <script>
                    var streamSource = "https://geo.dailymotion.com/player/xbj0x.html?video=k777888";
                </script>
            </body>
        </html>
        """
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        response = client.post("/api/extract", json={"url": "https://anime-site.com/watch/ep-mixed"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source"], "dailymotion_fallback")
        # Dailymotion must be first for default SaveTheVideo follow-up
        self.assertEqual(data["links"][0], "https://geo.dailymotion.com/player/xbj0x.html?video=k777888")
        # Non-Dailymotion #pembed link is preserved
        self.assertEqual(data["links"][1], "https://otherstream.com/embed/xyz789")

    def test_is_dailymotion_link_validation(self):
        """Verify is_dailymotion_link correctly identifies valid streams and discards junk/assets."""
        self.assertTrue(is_dailymotion_link("https://www.dailymotion.com/embed/video/x123"))
        self.assertTrue(is_dailymotion_link("https://geo.dailymotion.com/player/xbj0x.html?video=k123"))
        self.assertTrue(is_dailymotion_link("https://www.dailymotion.com/video/x123"))

        # Invalid/junk links
        self.assertFalse(is_dailymotion_link("https://geo.dailymotion.com/player/xbj0x.js"))
        self.assertFalse(is_dailymotion_link("https://www.dailymotion.com/crawler/video/x123"))
        self.assertFalse(is_dailymotion_link("https://static1.dailymotion.com/images/logo.png"))
        self.assertFalse(is_dailymotion_link("https://youtube.com/watch?v=123"))
        self.assertFalse(is_dailymotion_link(""))

    @patch("app.requests.get")
    def test_no_links_found(self, mock_get):
        """Verify graceful error when neither iframe nor Dailymotion link is present."""
        mock_response = MagicMock()
        mock_response.text = "<html><body><h1>No videos here</h1></body></html>"
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        response = client.post("/api/extract", json={"url": "https://anime-site.com/empty"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data["success"])
        self.assertIn("No embedded iframe (#pembed) or Dailymotion video source links", data["error"])
        self.assertEqual(data["links"], [])

    @patch("app.requests.get")
    def test_search_donghua_endpoint(self, mock_get):
        """Verify /api/search dynamically parses search cards."""
        mock_response = MagicMock()
        mock_response.text = """
        <div class="listupd">
            <article class="bs">
                <div class="bsx">
                    <a href="https://luciferdonghua.in/anime/perfect-world-new/" class="tip" title="Perfect World">
                        <div class="limit">
                            <div class="status">Ongoing</div>
                            <div class="typez">ONA</div>
                            <img src="https://example.com/poster.webp" />
                        </div>
                        <div class="tt">
                            <h2>Perfect World [Wanmei Shijie]</h2>
                        </div>
                    </a>
                </div>
            </article>
        </div>
        """
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        response = client.get("/api/search?q=perfect+world")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(len(data["results"]), 1)
        self.assertEqual(data["results"][0]["title"], "Perfect World [Wanmei Shijie]")
        self.assertEqual(data["results"][0]["url"], "https://luciferdonghua.in/anime/perfect-world-new/")
        self.assertEqual(data["results"][0]["status"], "Ongoing")
        self.assertEqual(data["results"][0]["type"], "ONA")

    @patch("app.requests.get")
    def test_series_details_endpoint(self, mock_get):
        """Verify /api/series dynamically parses series metadata and episodes."""
        mock_response = MagicMock()
        mock_response.text = """
        <h1 class="entry-title">Renegade Immortal</h1>
        <div class="thumb"><img src="https://example.com/ri.webp" /></div>
        <div class="desc"><p>A story about Wang Lin...</p></div>
        <div class="spe">
            <span><b>Status:</b> Ongoing</span>
            <span><b>Studio:</b> Foch Film</span>
        </div>
        <div class="genxed">
            <a href="/genres/action/">Action</a>
            <a href="/genres/fantasy/">Fantasy</a>
        </div>
        <div class="eplister">
            <ul>
                <li>
                    <a href="/renegade-immortal-episode-52/">
                        <div class="epl-num">52 [4K]</div>
                        <div class="epl-title">Renegade Immortal Episode 52 English Sub</div>
                        <div class="epl-date">September 1, 2026</div>
                    </a>
                </li>
                <li>
                    <a href="/renegade-immortal-episode-01/">
                        <div class="epl-num">01</div>
                        <div class="epl-title">Renegade Immortal Episode 01 English Sub</div>
                        <div class="epl-date">September 1, 2023</div>
                    </a>
                </li>
            </ul>
        </div>
        """
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        response = client.get("/api/series?url=https://luciferdonghua.in/anime/renegade-immortal/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["title"], "Renegade Immortal")
        self.assertEqual(data["status"], "Ongoing")
        self.assertEqual(data["studio"], "Foch Film")
        self.assertIn("Action", data["genres"])
        self.assertEqual(data["episodes_count"], 2)
        self.assertEqual(data["episodes"][0]["num"], "52")
        self.assertEqual(data["episodes"][0]["raw_num"], "52 [4K]")
        self.assertEqual(data["episodes"][0]["url"], "https://luciferdonghua.in/renegade-immortal-episode-52/")
        self.assertEqual(data["episodes"][1]["num"], "01")

    def test_parse_weekly_schedule(self):
        """Verify parsing of the weekly release schedule from HTML."""
        sample_html = """
        <div class="bixbox lucifer-sched-box" id="lucifer-schedule">
            <div class="releases lucifer-sched-title"><h3><span>Weekly Schedule</span></h3></div>
            <div class="lucifer-sched">
                <div class="lucifer-day-tabs">
                    <div class="lucifer-day-tab" data-day="mon"><div class="d">Mon</div><div class="n">5 ep</div></div>
                    <div class="lucifer-day-tab" data-day="thu"><div class="d">Today</div><div class="n">6 ep</div></div>
                    <div class="lucifer-day-tab" data-day="sat"><div class="d">Sat</div><div class="n">9 ep</div></div>
                </div>
                <div class="lucifer-swrap">
                    <div class="lucifer-day-list" data-day="mon">
                        <a class="lucifer-sched-item" href="/anime/the-eternal-supreme-li-yunxiao/">
                            <img src="/wp-content/uploads/poster1.webp" alt="">
                            <span class="si-body">
                                <span class="si-t">The Eternal Supreme (2026)</span>
                                <span class="si-s">Episode 20 expected</span>
                            </span>
                            <span class="lucifer-badge out">Monday</span>
                        </a>
                    </div>
                    <div class="lucifer-day-list" data-day="thu">
                        <a class="lucifer-sched-item" href="/anime/jade-dynasty-final-season-4/">
                            <img src="/wp-content/uploads/poster2.webp" alt="">
                            <span class="si-body">
                                <span class="si-t">Jade Dynasty Season 4</span>
                                <span class="si-s">Episode 7 expected</span>
                            </span>
                            <span class="lucifer-badge today">Airing today</span>
                        </a>
                    </div>
                </div>
            </div>
        </div>
        """
        data = parse_weekly_schedule(sample_html, base_url="https://luciferdonghua.in/")
        self.assertTrue(data["success"])
        self.assertEqual(data["today"], "thu")
        self.assertEqual(len(data["days"]), 3)

        # Mon checks
        mon = next(d for d in data["days"] if d["key"] == "mon")
        self.assertEqual(mon["label"], "Mon")
        self.assertEqual(mon["count"], "5 ep")
        self.assertFalse(mon["is_today"])
        self.assertEqual(len(mon["items"]), 1)
        self.assertEqual(mon["items"][0]["title"], "The Eternal Supreme (2026)")
        self.assertEqual(mon["items"][0]["url"], "https://luciferdonghua.in/anime/the-eternal-supreme-li-yunxiao/")
        self.assertEqual(mon["items"][0]["poster"], "https://luciferdonghua.in/wp-content/uploads/poster1.webp")
        self.assertEqual(mon["items"][0]["expected"], "Episode 20 expected")
        self.assertFalse(mon["items"][0]["is_airing_today"])

        # Thu checks (Today)
        thu = next(d for d in data["days"] if d["key"] == "thu")
        self.assertEqual(thu["label"], "Today")
        self.assertTrue(thu["is_today"])
        self.assertEqual(len(thu["items"]), 1)
        self.assertEqual(thu["items"][0]["title"], "Jade Dynasty Season 4")
        self.assertTrue(thu["items"][0]["is_airing_today"])

    @patch("app.fetch_html")
    def test_schedule_api_endpoint(self, mock_fetch):
        """Verify GET /api/schedule returns proper JSON."""
        mock_fetch.return_value = ("""
        <div id="lucifer-schedule">
            <div class="lucifer-day-tabs">
                <div class="lucifer-day-tab" data-day="wed"><div class="d">Today</div><div class="n">2 ep</div></div>
            </div>
            <div class="lucifer-day-list" data-day="wed">
                <a class="lucifer-sched-item" href="https://luciferdonghua.in/anime/spirit-realm-walker/">
                    <img src="https://luciferdonghua.in/poster.webp" alt="">
                    <span class="si-body">
                        <span class="si-t">Spirit Realm Walker</span>
                        <span class="si-s">Episode 5 expected</span>
                    </span>
                    <span class="lucifer-badge today">Airing today</span>
                </a>
            </div>
        </div>
        """, None)

        res = client.get("/api/schedule?refresh=true")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["today"], "wed")
        self.assertEqual(len(data["days"]), 1)
        self.assertEqual(data["days"][0]["items"][0]["title"], "Spirit Realm Walker")

    @patch("app.fetch_html")
    def test_schedule_cache_mechanism(self, mock_fetch):
        """Verify in-memory caching prevents duplicate fetches within TTL."""
        mock_fetch.return_value = ("""
        <div id="lucifer-schedule">
            <div class="lucifer-day-tabs">
                <div class="lucifer-day-tab" data-day="fri"><div class="d">Fri</div><div class="n">1 ep</div></div>
            </div>
            <div class="lucifer-day-list" data-day="fri">
                <a class="lucifer-sched-item" href="/anime/test/">
                    <span class="si-body"><span class="si-t">Test Anime</span></span>
                </a>
            </div>
        </div>
        """, None)

        # Force refresh first
        res1 = client.get("/api/schedule?refresh=true")
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(mock_fetch.call_count, 1)

        # Second call without refresh=true should hit memory cache
        res2 = client.get("/api/schedule")
        self.assertEqual(res2.status_code, 200)
        self.assertTrue(res2.json().get("cached"))
        # mock_fetch should NOT be called again
        self.assertEqual(mock_fetch.call_count, 1)

    def test_sync_push_and_pull(self):
        """Verify cloud sync push and pull workflow."""
        sync_key = "test-user-sync-1"
        payload = {
            "key": sync_key,
            "bookmarks": [
                {
                    "title": "Battle Through The Heavens",
                    "url": "https://luciferdonghua.in/anime/btth/",
                    "poster": "https://luciferdonghua.in/btth.jpg",
                }
            ],
            "progress": {
                "https://luciferdonghua.in/anime/btth/": {
                    "downloaded_eps": ["1", "2"],
                    "last_ep_num": "2",
                    "last_downloaded_at": 1000,
                }
            },
        }

        # 1. Push data
        push_res = client.post("/api/sync/push", json=payload)
        self.assertEqual(push_res.status_code, 200)
        push_data = push_res.json()
        self.assertTrue(push_data["success"])
        self.assertEqual(push_data["bookmarks_count"], 1)

        # 2. Pull data
        pull_res = client.get(f"/api/sync/pull?key={sync_key}")
        self.assertEqual(pull_res.status_code, 200)
        pull_data = pull_res.json()
        self.assertTrue(pull_data["success"])
        self.assertTrue(pull_data["found"])
        self.assertEqual(len(pull_data["data"]["bookmarks"]), 1)
        self.assertEqual(pull_data["data"]["bookmarks"][0]["title"], "Battle Through The Heavens")
        self.assertIn("1", pull_data["data"]["progress"]["https://luciferdonghua.in/anime/btth/"]["downloaded_eps"])

    def test_sync_merge_logic(self):
        """Verify non-destructive merging across multiple devices."""
        sync_key = "test-merge-devices"

        # Device 1 (Mobile) pushes Anime A & Ep 1, 2
        mobile_payload = {
            "key": sync_key,
            "bookmarks": [{"title": "Anime A", "url": "https://luciferdonghua.in/anime/a/"}],
            "progress": {
                "https://luciferdonghua.in/anime/a/": {
                    "downloaded_eps": ["1", "2"],
                    "last_ep_num": "2",
                    "last_downloaded_at": 1000,
                }
            },
        }
        res1 = client.post("/api/sync/push", json=mobile_payload)
        self.assertEqual(res1.status_code, 200)

        # Device 2 (Laptop) pushes Anime B & Ep 3 for Anime A
        laptop_payload = {
            "key": sync_key,
            "bookmarks": [{"title": "Anime B", "url": "https://luciferdonghua.in/anime/b/"}],
            "progress": {
                "https://luciferdonghua.in/anime/a/": {
                    "downloaded_eps": ["3"],
                    "last_ep_num": "3",
                    "last_downloaded_at": 2000,
                }
            },
        }
        res2 = client.post("/api/sync/push", json=laptop_payload)
        self.assertEqual(res2.status_code, 200)

        # Pull merged vault
        pull_res = client.get(f"/api/sync/pull?key={sync_key}")
        vault = pull_res.json()["data"]

        # Both bookmarks must exist!
        bm_titles = [b["title"] for b in vault["bookmarks"]]
        self.assertIn("Anime A", bm_titles)
        self.assertIn("Anime B", bm_titles)

        # Downloaded episodes for Anime A must be union of 1, 2, 3!
        downloaded = vault["progress"]["https://luciferdonghua.in/anime/a/"]["downloaded_eps"]
        self.assertIn("1", downloaded)
        self.assertIn("2", downloaded)
        self.assertIn("3", downloaded)
        self.assertEqual(vault["progress"]["https://luciferdonghua.in/anime/a/"]["last_ep_num"], "3")

    def test_sync_legend_mobile_laptop_reconciliation(self):
        """Simulate user's exact scenario:
        1. Laptop pairs with key 'legend', bookmarks BTTH, watches Ep 1-5.
        2. Mobile pairs with key 'legend', watches Ep 6 (with 'timestamp'), bookmarks Renegade Immortal.
        3. Mobile pushes/re-syncs: cloud stores union of 1-6 and last_ep_num='6'.
        4. Laptop re-syncs: laptop's older watch log does NOT overwrite Ep 6,
           and cloud returns concatenated bookmarks and all episodes 1-6.
        """
        import uuid
        sync_key = f"legend-{uuid.uuid4().hex[:6]}"

        # Step 1: Laptop watches Ep 1-5
        laptop_push = client.post("/api/sync/push", json={
            "key": sync_key,
            "bookmarks": [{"title": "BTTH", "url": "https://luciferdonghua.in/anime/btth/"}],
            "progress": {
                "https://luciferdonghua.in/anime/btth/": {
                    "downloaded_eps": ["1", "2", "3", "4", "5"],
                    "last_ep_num": "5",
                    "timestamp": 1000,
                }
            }
        })
        self.assertEqual(laptop_push.status_code, 200)
        self.assertEqual(laptop_push.json()["data"]["progress"]["https://luciferdonghua.in/anime/btth/"]["last_ep_num"], "5")

        # Step 2: Mobile watches Ep 6 and bookmarks Renegade Immortal
        mobile_push = client.post("/api/sync/push", json={
            "key": sync_key,
            "bookmarks": [
                {"title": "BTTH", "url": "https://luciferdonghua.in/anime/btth/"},
                {"title": "Renegade Immortal", "url": "https://luciferdonghua.in/anime/renegade/"}
            ],
            "progress": {
                "https://luciferdonghua.in/anime/btth/": {
                    "downloaded_eps": ["1", "2", "3", "4", "5", "6"],
                    "last_ep_num": "6",
                    "timestamp": 2000,
                }
            }
        })
        self.assertEqual(mobile_push.status_code, 200)
        mobile_data = mobile_push.json()["data"]

        # Verify cloud concatenated bookmarks and episodes
        bm_titles = [b["title"] for b in mobile_data["bookmarks"]]
        self.assertIn("BTTH", bm_titles)
        self.assertIn("Renegade Immortal", bm_titles)
        self.assertEqual(mobile_data["progress"]["https://luciferdonghua.in/anime/btth/"]["downloaded_eps"], ["1", "2", "3", "4", "5", "6"])
        self.assertEqual(mobile_data["progress"]["https://luciferdonghua.in/anime/btth/"]["last_ep_num"], "6")

        # Step 3: Laptop re-syncs with its earlier local state
        laptop_resync = client.post("/api/sync/push", json={
            "key": sync_key,
            "bookmarks": [{"title": "BTTH", "url": "https://luciferdonghua.in/anime/btth/"}],
            "progress": {
                "https://luciferdonghua.in/anime/btth/": {
                    "downloaded_eps": ["1", "2", "3", "4", "5"],
                    "last_ep_num": "5",
                    "timestamp": 1000,
                }
            }
        })
        self.assertEqual(laptop_resync.status_code, 200)
        laptop_data = laptop_resync.json()["data"]

        # Critical assertion: laptop's older state DID NOT overwrite mobile's Ep 6!
        self.assertEqual(laptop_data["progress"]["https://luciferdonghua.in/anime/btth/"]["last_ep_num"], "6")
        self.assertIn("6", laptop_data["progress"]["https://luciferdonghua.in/anime/btth/"]["downloaded_eps"])
        # All bookmarks preserved
        resync_bms = [b["title"] for b in laptop_data["bookmarks"]]
        self.assertIn("BTTH", resync_bms)
        self.assertIn("Renegade Immortal", resync_bms)

    def test_sync_invalid_key(self):
        """Verify validation errors on invalid sync keys."""
        # Empty/single-char key pull
        res1 = client.get("/api/sync/pull?key=x")
        self.assertFalse(res1.json()["success"])

        # Push with 1-char key
        res2 = client.post("/api/sync/push", json={"key": "x", "bookmarks": [], "progress": {}})
        self.assertEqual(res2.status_code, 422)  # Pydantic validation min_length=2

    def test_extract_dailymotion_video_id_variants(self):
        """Verify extracting Dailymotion IDs across geo player, embed, watch, and dai.ly URLs."""
        self.assertEqual(
            extract_dailymotion_video_id("https://geo.dailymotion.com/player/xdcdz.html?video=k7DhLBB5XnbJ3eNd8YK"),
            "k7DhLBB5XnbJ3eNd8YK",
        )
        self.assertEqual(
            extract_dailymotion_video_id("https://www.dailymotion.com/embed/video/xc0xugu?autoplay=1"),
            "xc0xugu",
        )
        self.assertEqual(
            extract_dailymotion_video_id("https://www.dailymotion.com/video/x8abcde"),
            "x8abcde",
        )
        self.assertEqual(
            extract_dailymotion_video_id("https://dai.ly/x9xyz12"),
            "x9xyz12",
        )
        self.assertIsNone(extract_dailymotion_video_id("https://example.com/watch?v=123"))

    def test_extract_video_links_direct_dailymotion_url(self):
        """Passing a Dailymotion URL directly into /api/extract recognizes it as direct_dailymotion."""
        dm_url = "https://geo.dailymotion.com/player/xdcdz.html?video=k7DhLBB5XnbJ3eNd8YK"
        res = client.post("/api/extract", json={"url": dm_url})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source"], "direct_dailymotion")
        self.assertEqual(data["links"], [dm_url])

    def test_dailymotion_variant_selection_720_over_808_and_lowest_kbps(self):
        """Verify strict priority: 720 (lowest kbps) > 808 (lowest kbps), and default audio."""
        # Case A: Both 720p and 808p exist -> must pick 720p lowest kbps!
        manifest_both = """#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="0_aac_q2",NAME="(original)",AUTOSELECT=YES,DEFAULT=YES,URI="https://cdn.example/audio.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=6221600,CODECS="mp4a.40.2,avc1.640028",RESOLUTION=1920x808,NAME="1080",AUDIO="0_aac_q2"
https://cdn.example/v_808_h264.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=3191600,CODECS="mp4a.40.2,av01.0.08M.08",RESOLUTION=1920x808,NAME="1080",AUDIO="0_aac_q2"
https://cdn.example/v_808_av1.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2400000,CODECS="mp4a.40.2,avc1.64001f",RESOLUTION=1280x720,NAME="720",AUDIO="0_aac_q2"
https://cdn.example/v_720_h264.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=1350000,CODECS="mp4a.40.2,av01.0.05M.08",RESOLUTION=1280x720,NAME="720",AUDIO="0_aac_q2"
https://cdn.example/v_720_av1.m3u8
"""
        parsed_a = parse_dailymotion_master_m3u8(manifest_both, "https://cdn.example/master.m3u8")
        chosen_a, _ = select_preferred_dailymotion_variant(parsed_a["video_variants"])
        self.assertEqual(chosen_a["height"], 720)
        self.assertEqual(chosen_a["kbps"], 1350)
        self.assertIn("v_720_av1.m3u8", chosen_a["uri"])

        audio_a = select_default_audio_track(parsed_a["audio_tracks"], chosen_a["audio_group"])
        self.assertIsNotNone(audio_a)
        self.assertTrue(audio_a["default"])

        # Case B: Ultrawide donghua (no 720 height, only 536 & two 808s) -> must pick 808 lowest kbps!
        manifest_ultrawide = """#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="0_aac_q2",NAME="(original)",AUTOSELECT=YES,DEFAULT=YES,URI="https://cdn.example/audio.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=2149280,CODECS="mp4a.40.2,avc1.64001f",RESOLUTION=1280x536,NAME="720",AUDIO="0_aac_q2"
https://cdn.example/v_536_h264.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=6221600,CODECS="mp4a.40.2,avc1.640028",RESOLUTION=1920x808,NAME="1080",AUDIO="0_aac_q2"
https://cdn.example/v_808_h264.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=3191600,CODECS="mp4a.40.2,av01.0.08M.08",RESOLUTION=1920x808,NAME="1080",AUDIO="0_aac_q2"
https://cdn.example/v_808_av1.m3u8
"""
        parsed_b = parse_dailymotion_master_m3u8(manifest_ultrawide, "https://cdn.example/master.m3u8")
        chosen_b, reason_b = select_preferred_dailymotion_variant(parsed_b["video_variants"])
        self.assertEqual(chosen_b["height"], 808)
        self.assertEqual(chosen_b["kbps"], 3192)
        self.assertIn("808p", reason_b)

        # Case C: Standard 16:9 (only 720 & 1080, no 808) -> must pick 720 lowest kbps!
        manifest_standard = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=5500000,CODECS="mp4a.40.2,avc1.640028",RESOLUTION=1920x1080,NAME="1080"
https://cdn.example/v_1080.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2200000,CODECS="mp4a.40.2,avc1.64001f",RESOLUTION=1280x720,NAME="720"
https://cdn.example/v_720_high.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=1200000,CODECS="mp4a.40.2,av01.0.05M.08",RESOLUTION=1280x720,NAME="720"
https://cdn.example/v_720_low.m3u8
"""
        parsed_c = parse_dailymotion_master_m3u8(manifest_standard, "https://cdn.example/master.m3u8")
        chosen_c, _ = select_preferred_dailymotion_variant(parsed_c["video_variants"])
        self.assertEqual(chosen_c["height"], 720)
        self.assertEqual(chosen_c["kbps"], 1200)

    @patch("app._dm_request_with_retry")
    def test_dailymotion_inspect_endpoint_mocked(self, mock_dm_req):
        """Verify POST /api/dailymotion/inspect parses metadata + HLS and auto-selects 808p lowest kbps."""
        import json

        fake_meta = json.dumps({
            "title": "Test Donghua Ep 1",
            "duration": 1200,
            "qualities": {
                "auto": [{"type": "application/x-mpegURL", "url": "https://cdn.example/master.m3u8"}]
            },
        })
        fake_master = """#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="0_aac_q2",NAME="(original)",AUTOSELECT=YES,DEFAULT=YES,URI="https://cdn.example/aac_q2.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=6221600,CODECS="mp4a.40.2,avc1.640028",RESOLUTION=1920x808,NAME="1080",AUDIO="0_aac_q2"
https://cdn.example/h264_808.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=3191600,CODECS="mp4a.40.2,av01.0.08M.08",RESOLUTION=1920x808,NAME="1080",AUDIO="0_aac_q2"
https://cdn.example/av1_808.m3u8
"""
        mock_dm_req.side_effect = [fake_meta, fake_master]

        res = client.post(
            "/api/dailymotion/inspect",
            json={"url": "https://geo.dailymotion.com/player/xdcdz.html?video=k7DhLBB5XnbJ3eNd8YK"},
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["title"], "Test Donghua Ep 1")
        self.assertEqual(data["selected_index"], 1)
        self.assertEqual(data["selected_format"]["height"], 808)
        self.assertEqual(data["selected_format"]["kbps"], 3192)
        self.assertEqual(data["default_audio"]["group_id"], "0_aac_q2")

    @patch("app.inspect_dailymotion_url")
    @patch("app._dm_request_with_retry")
    def test_dailymotion_download_job_pipeline_mocked(self, mock_dm_req, mock_inspect):
        """Verify POST /api/dailymotion/download -> /status -> /file serves merged MP4 attachment."""
        import time

        mock_inspect.return_value = {
            "success": True,
            "video_id": "k7DhLBB5XnbJ3eNd8YK",
            "title": "Demo Episode",
            "selected_index": 0,
            "selection_reason": "Matched 720p (lowest kbps)",
            "selected_format": {
                "index": 0,
                "label": "720p • 1500 kbps (AV1)",
                "audio_group": "",
                "kind": "progressive",
                "uri": "https://cdn.example/demo.mp4",
            },
            "audio_tracks": [],
            "formats": [
                {
                    "index": 0,
                    "label": "720p • 1500 kbps (AV1)",
                    "audio_group": "",
                    "kind": "progressive",
                    "uri": "https://cdn.example/demo.mp4",
                }
            ],
        }
        mock_dm_req.return_value = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"

        start_res = client.post(
            "/api/dailymotion/download",
            json={
                "url": "https://geo.dailymotion.com/player/xdcdz.html?video=k7DhLBB5XnbJ3eNd8YK",
                "filename": "BTTH - Ep 219",
            },
        )
        self.assertEqual(start_res.status_code, 200)
        start_data = start_res.json()
        self.assertTrue(start_data["success"])
        job_id = start_data["job_id"]

        # Poll briefly for background thread completion
        status_data = {}
        for _ in range(30):
            st_res = client.get(f"/api/dailymotion/status/{job_id}")
            self.assertEqual(st_res.status_code, 200)
            status_data = st_res.json()
            if status_data.get("status") in ("ready", "error"):
                break
            time.sleep(0.05)

        self.assertEqual(status_data.get("status"), "ready")
        self.assertEqual(status_data.get("filename"), "BTTH - Ep 219.mp4")

        file_res = client.get(f"/api/dailymotion/file/{job_id}")
        self.assertEqual(file_res.status_code, 200)
        self.assertEqual(file_res.headers.get("content-type"), "video/mp4")
        cd = file_res.headers.get("content-disposition", "")
        self.assertTrue("BTTH - Ep 219.mp4" in cd or "BTTH%20-%20Ep%20219.mp4" in cd)
        self.assertIn(b"ftypmp42", file_res.content)

    def test_dailymotion_hls_ffmpeg_merge_real_remux(self):
        """Verify HLS fMP4 track download + FFmpeg stream-copy muxing pipeline end-to-end."""
        import subprocess
        import tempfile
        import time
        from app import get_ffmpeg_exe

        ffmpeg_exe = get_ffmpeg_exe()
        if not ffmpeg_exe:
            self.skipTest("ffmpeg not installed in test environment")

        # Generate tiny valid 1-second video fMP4 and audio fMP4 segments using ffmpeg lavfi
        with tempfile.TemporaryDirectory() as tmpd:
            vid_mp4 = os.path.join(tmpd, "v.mp4")
            aud_mp4 = os.path.join(tmpd, "a.mp4")
            subprocess.run(
                [ffmpeg_exe, "-y", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=1", "-c:v", "libx264", "-movflags", "frag_keyframe+empty_moov+default_base_moof", vid_mp4],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [ffmpeg_exe, "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "1", "-c:a", "aac", "-movflags", "frag_keyframe+empty_moov+default_base_moof", aud_mp4],
                check=True,
                capture_output=True,
            )
            with open(vid_mp4, "rb") as vf:
                vid_bytes = vf.read()
            with open(aud_mp4, "rb") as af:
                aud_bytes = af.read()

        fake_v_pl = "#EXTM3U\n#EXTINF:1.0,\nseg0.m4s\n"
        fake_a_pl = "#EXTM3U\n#EXTINF:1.0,\naseg0.m4s\n"

        def fake_fetch(url, tries=4, timeout=25, binary=False):
            if "video.m3u8" in url:
                return fake_v_pl
            if "audio.m3u8" in url:
                return fake_a_pl
            if "seg0.m4s" in url and "aseg0" not in url:
                return vid_bytes
            if "aseg0.m4s" in url:
                return aud_bytes
            raise AssertionError(f"Unexpected URL: {url}")

        mock_inspect_data = {
            "success": True,
            "video_id": "k7DhLBB5XnbJ3eNd8YK",
            "title": "Mux Test",
            "selected_index": 0,
            "selection_reason": "Matched 720p (lowest kbps)",
            "selected_format": {
                "index": 0,
                "label": "720p • 1200 kbps (H.264)",
                "audio_group": "0_aac",
                "kind": "hls",
                "uri": "https://cdn.example/video.m3u8",
            },
            "audio_tracks": [
                {"group_id": "0_aac", "name": "(original)", "default": True, "uri": "https://cdn.example/audio.m3u8"}
            ],
            "formats": [
                {
                    "index": 0,
                    "label": "720p • 1200 kbps (H.264)",
                    "audio_group": "0_aac",
                    "kind": "hls",
                    "uri": "https://cdn.example/video.m3u8",
                }
            ],
        }

        with patch("app.inspect_dailymotion_url", return_value=mock_inspect_data), patch("app._dm_request_with_retry", side_effect=fake_fetch):
            start_res = client.post(
                "/api/dailymotion/download",
                json={"url": "https://geo.dailymotion.com/player/xdcdz.html?video=k7DhLBB5XnbJ3eNd8YK"},
            )
            self.assertEqual(start_res.status_code, 200)
            job_id = start_res.json()["job_id"]

            status_data = {}
            for _ in range(50):
                st_res = client.get(f"/api/dailymotion/status/{job_id}")
                status_data = st_res.json()
                if status_data.get("status") in ("ready", "error"):
                    break
                time.sleep(0.05)

            self.assertEqual(status_data.get("status"), "ready", f"Unexpected error: {status_data}")
            self.assertGreater(status_data.get("file_size", 0), 100)
            file_res = client.get(f"/api/dailymotion/file/{job_id}")
            self.assertEqual(file_res.status_code, 200)
            self.assertGreater(len(file_res.content), 100)

    @patch("app._dm_request_with_retry")
    def test_dailymotion_403_recovery_strategies(self, mock_dm_req):
        """Verify 403 on primary cdndirector URL falls back to no-Origin / geo __PLAYER_CONFIG__ / app=neon."""
        import json

        meta_json = json.dumps({
            "title": "Fallback Test",
            "duration": 900,
            "qualities": {"auto": [{"type": "application/x-mpegURL", "url": "https://cdndirector.dailymotion.com/primary.m3u8"}]},
        })
        neon_meta_json = json.dumps({
            "title": "Fallback Test",
            "duration": 900,
            "qualities": {"auto": [{"type": "application/x-mpegURL", "url": "https://cdndirector.dailymotion.com/neon.m3u8"}]},
        })
        neon_master = """#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="0_aac_q2",NAME="(original)",DEFAULT=YES,URI="https://cdn.example/a.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=1800000,CODECS="mp4a.40.2,avc1.64001f",RESOLUTION=1280x720,NAME="720",AUDIO="0_aac_q2"
https://cdn.example/v720.m3u8
"""

        def side_effect(url, tries=4, timeout=25, binary=False):
            if "embedder=" in url:
                return meta_json
            if "primary.m3u8" in url:
                raise RuntimeError("Failed fetching Dailymotion resource: HTTP Error 403:")
            if "geo.dailymotion.com/player" in url:
                return "<html>no config</html>"
            if "app=com.dailymotion.neon" in url:
                return neon_meta_json
            if "neon.m3u8" in url:
                return neon_master
            raise AssertionError(f"Unexpected call: {url}")

        mock_dm_req.side_effect = side_effect
        res = client.post(
            "/api/dailymotion/inspect",
            json={"url": "https://geo.dailymotion.com/player/xdcdz.html?video=k7DhLBB5XnbJ3eNd8YK"},
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["selected_format"]["height"], 720)
        self.assertEqual(data["selected_format"]["kbps"], 1800)

    @patch("app._dm_request_with_retry")
    def test_dailymotion_403_all_strategies_blocked_returns_helpful_message(self, mock_dm_req):
        """Verify if every Dailymotion manifest endpoint returns HTTP 403, blocked_by_cdn=True and actionable guidance."""
        import json

        meta_json = json.dumps({
            "title": "Blocked Test",
            "duration": 900,
            "qualities": {"auto": [{"type": "application/x-mpegURL", "url": "https://cdndirector.dailymotion.com/primary.m3u8"}]},
        })

        def side_effect(url, tries=4, timeout=25, binary=False):
            if "player/metadata/video" in url:
                return meta_json
            if "geo.dailymotion.com/player" in url:
                return "<html></html>"
            raise RuntimeError("Failed fetching Dailymotion resource: HTTP Error 403:")

        mock_dm_req.side_effect = side_effect
        res = client.post(
            "/api/dailymotion/inspect",
            json={"url": "https://geo.dailymotion.com/player/xdcdz.html?video=k7DhLBB5XnbJ3eNd8YK"},
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertFalse(data["success"])
        self.assertTrue(data.get("blocked_by_cdn"))
        self.assertIn("403", data["error"])
        self.assertIn("SaveTheVideo", data["error"])


if __name__ == "__main__":
    unittest.main()
