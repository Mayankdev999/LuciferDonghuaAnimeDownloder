document.addEventListener('DOMContentLoaded', () => {
    // --- State & DOM References ---
    const tabs = document.querySelectorAll('.tab-btn');
    const tabContents = document.querySelectorAll('.tab-content');
    const seriesView = document.getElementById('series-view');
    const backToListBtn = document.getElementById('back-to-list-btn');

    // Status & Toast
    const statusContainer = document.getElementById('status-container');
    const statusBox = document.getElementById('status-box');
    const statusIcon = document.getElementById('status-icon');
    const statusTitle = document.getElementById('status-title');
    const statusMessage = document.getElementById('status-message');
    const toast = document.getElementById('toast');
    let toastTimeout = null;

    // Bookmarks Tab
    const bookmarksGrid = document.getElementById('bookmarks-grid');
    const bookmarksEmpty = document.getElementById('bookmarks-empty');
    const bookmarksCount = document.getElementById('bookmarks-count');

    // Search Tab
    const searchForm = document.getElementById('search-form');
    const searchInput = document.getElementById('search-input');
    const searchClearBtn = document.getElementById('search-clear-btn');
    const searchSubmitBtn = document.getElementById('search-submit-btn');
    const searchResultsWrapper = document.getElementById('search-results-wrapper');
    const searchGrid = document.getElementById('search-grid');
    const searchCount = document.getElementById('search-count');
    const quickPickChips = document.querySelectorAll('.quick-pick-chip');

    // Weekly Schedule Elements
    const weeklyScheduleContainer = document.getElementById('weekly-schedule-container');
    const scheduleDayTabs = document.getElementById('schedule-day-tabs');
    const scheduleGrid = document.getElementById('schedule-grid');
    const scheduleEmpty = document.getElementById('schedule-empty');
    const scheduleLoading = document.getElementById('schedule-loading');
    const scheduleRefreshBtn = document.getElementById('schedule-refresh-btn');
    let weeklyScheduleData = null;
    let currentScheduleDayKey = '';

    // Direct URL Tab
    const extractForm = document.getElementById('extract-form');
    const targetUrlInput = document.getElementById('target-url');
    const extractSubmitBtn = document.getElementById('submit-btn');
    const pasteBtn = document.getElementById('paste-btn');
    const clearBtn = document.getElementById('clear-btn');
    const directResultsSection = document.getElementById('direct-results-section');
    const directResultsCount = document.getElementById('direct-results-count');
    const directResultsSource = document.getElementById('direct-results-source');
    const directOpenAllBtn = document.getElementById('direct-open-all-btn');
    const directLinksList = document.getElementById('direct-links-list');

    // Series View Elements
    const seriesPoster = document.getElementById('series-poster');
    const seriesTitle = document.getElementById('series-title');
    const seriesBookmarkBtn = document.getElementById('series-bookmark-btn');
    const seriesBookmarkText = document.getElementById('series-bookmark-text');
    const seriesMetaChips = document.getElementById('series-meta-chips');
    const seriesSynopsis = document.getElementById('series-synopsis');
    const synopsisToggleBtn = document.getElementById('synopsis-toggle-btn');
    const seriesProgressBox = document.getElementById('series-progress-box');
    const seriesProgressText = document.getElementById('series-progress-text');
    const episodesTotalCount = document.getElementById('episodes-total-count');
    const episodeFilterInput = document.getElementById('episode-filter-input');
    const sortOrderBtn = document.getElementById('sort-order-btn');
    const sortBtnText = document.getElementById('sort-btn-text');
    const episodesGrid = document.getElementById('episodes-grid');

    // Batch Panel
    const batchDownloadModalBtn = document.getElementById('batch-download-modal-btn');
    const batchPanel = document.getElementById('batch-panel');
    const batchCloseBtn = document.getElementById('batch-close-btn');
    const batchFromInput = document.getElementById('batch-from-input');
    const batchToInput = document.getElementById('batch-to-input');
    const batchModeSelect = document.getElementById('batch-mode-select');
    const batchExecuteBtn = document.getElementById('batch-execute-btn');
    const batchNext5Btn = document.getElementById('batch-next-5-btn');
    const batchStatus = document.getElementById('batch-status');

    // Episode Action Modal
    const episodeModal = document.getElementById('episode-modal');
    const modalCloseBtn = document.getElementById('modal-close-btn');
    const modalEpisodeTitle = document.getElementById('modal-episode-title');
    const modalSeriesName = document.getElementById('modal-series-name');
    const modalLoading = document.getElementById('modal-loading');
    const modalSuccess = document.getElementById('modal-success');
    const modalFailed = document.getElementById('modal-failed');
    const modalErrorMsg = document.getElementById('modal-error-msg');
    const modalSourceBadge = document.getElementById('modal-source-badge');
    const modalStreamUrl = document.getElementById('modal-stream-url');
    const modalOpenStvBtn = document.getElementById('modal-open-stv-btn');
    const modalCopyLinkBtn = document.getElementById('modal-copy-link-btn');
    const modalCopyLinkText = document.getElementById('modal-copy-link-text');
    const modalOpenOriginalBtn = document.getElementById('modal-open-original-btn');
    const modalDmAutoBox = document.getElementById('modal-dm-auto-box');
    const modalDmStatusMsg = document.getElementById('modal-dm-status-msg');
    const modalDmFormatSelect = document.getElementById('modal-dm-format-select');
    const modalDmAutostartChk = document.getElementById('modal-dm-autostart-chk');
    const modalDmDownloadBtn = document.getElementById('modal-dm-download-btn');
    const modalDmDownloadText = document.getElementById('modal-dm-download-text');
    const modalDmCancelBtn = document.getElementById('modal-dm-cancel-btn');
    const modalDmProgressWrap = document.getElementById('modal-dm-progress-wrap');
    const modalDmProgressFill = document.getElementById('modal-dm-progress-fill');
    const modalDmProgressStage = document.getElementById('modal-dm-progress-stage');
    const modalDmProgressPct = document.getElementById('modal-dm-progress-pct');

    // Cloud Sync Elements
    const syncModalBtn = document.getElementById('sync-modal-btn');
    const syncBtnLabel = document.getElementById('sync-btn-label');
    const syncBtnIndicator = document.getElementById('sync-btn-indicator');
    const syncQuickResyncBtn = document.getElementById('sync-quick-resync-btn');
    const syncModal = document.getElementById('sync-modal');
    const syncModalCloseBtn = document.getElementById('sync-modal-close-btn');
    const syncStatusBox = document.getElementById('sync-status-box');
    const syncStatusTitle = document.getElementById('sync-status-title');
    const syncStatusDesc = document.getElementById('sync-status-desc');
    const syncKeyInput = document.getElementById('sync-key-input');
    const syncGenerateBtn = document.getElementById('sync-generate-btn');
    const syncSaveBtn = document.getElementById('sync-save-btn');
    const syncSaveText = document.getElementById('sync-save-text');
    const syncDisconnectBtn = document.getElementById('sync-disconnect-btn');

    // Memory variables
    let currentSeriesData = null;
    let currentEpisodes = [];
    let isDescending = true; // Default: latest first
    let previousActiveTab = 'bookmarks-tab';
    let directLinks = [];
    let currentModalStreamUrl = '';
    let currentModalEpisode = null;
    let isSyncing = false;
    let activeModalSessionToken = 0;
    let activeModalDmJobId = null;

    // LocalStorage Keys
    const LS_BOOKMARKS_KEY = 'theanimelink_bookmarks';
    const LS_PROGRESS_KEY = 'theanimelink_progress_v2';
    const LS_SYNC_KEY = 'theanimelink_sync_key';
    const LS_DM_AUTOSTART_KEY = 'theanimelink_dm_autostart';

    // ----------------------------------------------------------------
    // 1. LOCALSTORAGE MANAGERS (Per-Anime Progress & Bookmarks)
    // ----------------------------------------------------------------

    function getBookmarks() {
        try {
            return JSON.parse(localStorage.getItem(LS_BOOKMARKS_KEY)) || [];
        } catch (e) {
            return [];
        }
    }

    function isBookmarked(url) {
        const bookmarks = getBookmarks();
        return bookmarks.some(b => b.url === url);
    }

    function toggleBookmark(anime) {
        let bookmarks = getBookmarks();
        const index = bookmarks.findIndex(b => b.url === anime.url);

        if (index > -1) {
            bookmarks.splice(index, 1);
            showToast(`Removed "${anime.title}" from Bookmarks`);
        } else {
            bookmarks.unshift({
                url: anime.url,
                title: anime.title,
                poster: anime.poster,
                status: anime.status || '',
                type: anime.type || ''
            });
            showToast(`⭐ Bookmarked "${anime.title}"`);
        }

        localStorage.setItem(LS_BOOKMARKS_KEY, JSON.stringify(bookmarks));
        updateBookmarksCountBadge();
        renderBookmarksTab();
        updateSeriesBookmarkButton();
        syncWithCloud(false); // Immediately sync bookmark change to cloud
    }

    function getAllProgress() {
        try {
            return JSON.parse(localStorage.getItem(LS_PROGRESS_KEY)) || {};
        } catch (e) {
            return {};
        }
    }

    function getAnimeProgress(animeUrl) {
        const progress = getAllProgress();
        return progress[animeUrl] || null;
    }

    // Records an episode watch/download in per-anime history & immediately auto-syncs
    function setAnimeProgress(animeUrl, episode) {
        if (!animeUrl || !episode) return;
        const progress = getAllProgress();
        const existing = progress[animeUrl] || { downloaded_eps: [] };

        const strNum = String(episode.num || '').trim();
        const downloadedSet = new Set((existing.downloaded_eps || []).map(e => String(e).trim()).filter(Boolean));
        if (strNum) downloadedSet.add(strNum);

        const now = Date.now();
        progress[animeUrl] = {
            downloaded_eps: Array.from(downloadedSet),
            last_ep_num: strNum || existing.last_ep_num || '',
            last_ep_title: episode.title || existing.last_ep_title || '',
            last_ep_url: episode.url || existing.last_ep_url || '',
            last_downloaded_at: now,
            timestamp: now
        };

        localStorage.setItem(LS_PROGRESS_KEY, JSON.stringify(progress));

        updateSeriesProgressBadge();
        renderBookmarksTab();

        // Immediately auto-sync with cloud so other devices get it without delay
        syncWithCloud(false);
    }

    function isEpisodeDownloaded(animeUrl, epNum) {
        const progress = getAnimeProgress(animeUrl);
        if (!progress || !progress.downloaded_eps) return false;
        const strNum = String(epNum).trim();
        return progress.downloaded_eps.some(e => String(e).trim() === strNum);
    }

    // ----------------------------------------------------------------
    // 1.5. CLOUD SYNC ENGINE (Bi-Directional Concatenation & Multi-Device Sync)
    // ----------------------------------------------------------------

    function getSyncKey() {
        return (localStorage.getItem(LS_SYNC_KEY) || '').trim().toLowerCase();
    }

    function setSyncKey(key) {
        const clean = (key || '').trim().toLowerCase().replace(/[^a-z0-9_\-]/g, '');
        if (clean) {
            localStorage.setItem(LS_SYNC_KEY, clean);
        } else {
            localStorage.removeItem(LS_SYNC_KEY);
        }
        updateSyncUI();
        return clean;
    }

    function removeSyncKey() {
        localStorage.removeItem(LS_SYNC_KEY);
        updateSyncUI();
    }

    function updateSyncUI() {
        if (!syncModalBtn) return;
        const key = getSyncKey();

        if (key) {
            syncModalBtn.classList.add('connected');
            syncBtnLabel.textContent = `Synced: ${key}`;
            syncBtnIndicator.classList.remove('hidden');
            if (syncQuickResyncBtn) syncQuickResyncBtn.classList.remove('hidden');

            if (syncStatusBox) syncStatusBox.className = 'sync-status-box connected';
            if (syncStatusTitle) syncStatusTitle.textContent = `Connected: "${key}"`;
            if (syncStatusDesc) syncStatusDesc.textContent = 'Bookmarks and watched episode history are actively synced in real-time with the cloud.';
            if (syncKeyInput) syncKeyInput.value = key;
            if (syncSaveText) syncSaveText.textContent = '🔄 Re-Sync Now';
            if (syncDisconnectBtn) syncDisconnectBtn.classList.remove('hidden');
        } else {
            syncModalBtn.classList.remove('connected');
            syncBtnLabel.textContent = 'Sync Devices';
            syncBtnIndicator.classList.add('hidden');
            if (syncQuickResyncBtn) syncQuickResyncBtn.classList.add('hidden');

            if (syncStatusBox) syncStatusBox.className = 'sync-status-box disconnected';
            if (syncStatusTitle) syncStatusTitle.textContent = 'Not Connected to Cloud';
            if (syncStatusDesc) syncStatusDesc.textContent = 'Enter or generate a Sync Key below to sync with your other devices.';
            if (syncKeyInput) syncKeyInput.value = '';
            if (syncSaveText) syncSaveText.textContent = 'Connect & Sync Now';
            if (syncDisconnectBtn) syncDisconnectBtn.classList.add('hidden');
        }
    }

    async function syncWithCloud(showFeedback = false) {
        const key = getSyncKey();
        if (!key) return;

        if (isSyncing) return;
        isSyncing = true;

        if (showFeedback && syncSaveBtn) {
            syncSaveBtn.disabled = true;
            syncSaveText.textContent = 'Syncing...';
        }
        if (syncQuickResyncBtn) {
            syncQuickResyncBtn.classList.add('syncing');
        }
        if (syncModalBtn) {
            syncModalBtn.classList.add('syncing');
        }

        const localBookmarks = getBookmarks();
        const localProgress = getAllProgress();

        try {
            const res = await fetch('/api/sync/push', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                keepalive: true,
                body: JSON.stringify({
                    key: key,
                    bookmarks: localBookmarks,
                    progress: localProgress
                })
            });
            const data = await res.json();

            if (res.ok && data.success && data.data) {
                const mergedBookmarks = data.data.bookmarks || [];
                const mergedProgress = data.data.progress || {};

                localStorage.setItem(LS_BOOKMARKS_KEY, JSON.stringify(mergedBookmarks));
                localStorage.setItem(LS_PROGRESS_KEY, JSON.stringify(mergedProgress));

                // Re-render UI everywhere
                updateBookmarksCountBadge();
                renderBookmarksTab();
                updateSeriesBookmarkButton();
                updateSeriesProgressBadge();
                renderEpisodeGrid();
                updateSyncUI();

                if (showFeedback) {
                    showToast(`✓ Synced ${mergedBookmarks.length} bookmarks & watch history!`);
                }
            } else if (showFeedback) {
                showToast(data.error || 'Failed to sync with cloud.');
            }
        } catch (e) {
            console.warn('Sync with cloud failed:', e);
            if (showFeedback) {
                showToast('Could not reach cloud sync server. Will retry automatically.');
            }
        } finally {
            isSyncing = false;
            if (syncQuickResyncBtn) {
                syncQuickResyncBtn.classList.remove('syncing');
            }
            if (syncModalBtn) {
                syncModalBtn.classList.remove('syncing');
            }
            if (syncSaveBtn) {
                syncSaveBtn.disabled = false;
                syncSaveText.textContent = getSyncKey() ? '🔄 Re-Sync Now' : 'Connect & Sync Now';
            }
        }
    }

    // Modal & Quick-Sync event listeners
    if (syncQuickResyncBtn) {
        syncQuickResyncBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            syncWithCloud(true);
        });
    }

    if (syncModalBtn) {
        syncModalBtn.addEventListener('click', (e) => {
            if (e.target.closest('#sync-quick-resync-btn')) {
                return;
            }
            updateSyncUI();
            syncModal.classList.remove('hidden');
            if (!getSyncKey() && syncKeyInput) {
                syncKeyInput.focus();
            }
        });
    }

    if (syncModalCloseBtn) {
        syncModalCloseBtn.addEventListener('click', () => {
            syncModal.classList.add('hidden');
        });
    }

    if (syncModal) {
        syncModal.addEventListener('click', (e) => {
            if (e.target === syncModal) {
                syncModal.classList.add('hidden');
            }
        });
    }

    if (syncGenerateBtn) {
        syncGenerateBtn.addEventListener('click', () => {
            const rand = Math.floor(100 + Math.random() * 900);
            const words = ['donghua', 'anime', 'sync', 'stream', 'cloud', 'lucifer', 'legend'];
            const word = words[Math.floor(Math.random() * words.length)];
            syncKeyInput.value = `${word}-${rand}`;
            syncKeyInput.focus();
        });
    }

    if (syncSaveBtn) {
        syncSaveBtn.addEventListener('click', async () => {
            const entered = (syncKeyInput.value || '').trim().toLowerCase().replace(/[^a-z0-9_\-]/g, '');
            if (entered.length < 2) {
                showToast('Please enter at least 2 characters for your Sync Key');
                syncKeyInput.focus();
                return;
            }

            setSyncKey(entered);
            await syncWithCloud(true);
            setTimeout(() => {
                syncModal.classList.add('hidden');
            }, 800);
        });
    }

    if (syncDisconnectBtn) {
        syncDisconnectBtn.addEventListener('click', () => {
            if (confirm('Disconnect this Sync Key? Your bookmarks and watch history will stay on this device, but new changes won\'t sync to other devices until you reconnect.')) {
                removeSyncKey();
                showToast('Disconnected from cloud sync.');
                syncModal.classList.add('hidden');
            }
        });
    }

    function updateBookmarksCountBadge() {
        const bookmarks = getBookmarks();
        if (bookmarks.length > 0) {
            bookmarksCount.textContent = bookmarks.length;
            bookmarksCount.classList.remove('hidden');
        } else {
            bookmarksCount.classList.add('hidden');
        }
    }

    // ----------------------------------------------------------------
    // 2. TAB SWITCHING LOGIC
    // ----------------------------------------------------------------

    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            const targetTabId = tab.getAttribute('data-tab');
            switchTab(targetTabId);
        });
    });

    document.querySelectorAll('.switch-to-search-btn').forEach(btn => {
        btn.addEventListener('click', () => switchTab('search-tab'));
    });

    function switchTab(tabId) {
        seriesView.classList.add('hidden');

        tabs.forEach(t => t.classList.toggle('active', t.getAttribute('data-tab') === tabId));
        tabContents.forEach(c => {
            if (c.id === tabId) {
                c.classList.remove('hidden');
                c.classList.add('active');
            } else {
                c.classList.add('hidden');
                c.classList.remove('active');
            }
        });

        previousActiveTab = tabId;
        hideStatus();

        if (tabId === 'bookmarks-tab') {
            renderBookmarksTab();
        }
    }

    backToListBtn.addEventListener('click', () => {
        seriesView.classList.add('hidden');
        switchTab(previousActiveTab);
        if (window.location.hash) {
            history.pushState("", document.title, window.location.pathname + window.location.search);
        }
    });

    // Native browser Back button support
    window.addEventListener('popstate', (e) => {
        if (!seriesView.classList.contains('hidden')) {
            seriesView.classList.add('hidden');
            switchTab(previousActiveTab);
        }
    });

    // ----------------------------------------------------------------
    // 3. BOOKMARKS TAB RENDERING
    // ----------------------------------------------------------------

    function renderBookmarksTab() {
        const bookmarks = getBookmarks();
        bookmarksGrid.innerHTML = '';

        if (bookmarks.length === 0) {
            bookmarksEmpty.classList.remove('hidden');
            bookmarksGrid.classList.add('hidden');
            return;
        }

        bookmarksEmpty.classList.add('hidden');
        bookmarksGrid.classList.remove('hidden');

        bookmarks.forEach(anime => {
            const card = createAnimeCard(anime, true);
            bookmarksGrid.appendChild(card);
        });
    }

    // ----------------------------------------------------------------
    // 4. ANIME CARD BUILDER (Generic for Search & Bookmarks)
    // ----------------------------------------------------------------

    function createAnimeCard(anime) {
        const card = document.createElement('div');
        card.className = 'anime-card';

        const progress = getAnimeProgress(anime.url);
        const bookmarked = isBookmarked(anime.url);

        let progressHtml = '';
        if (progress && progress.last_ep_num) {
            progressHtml = `
                <div class="card-progress-pill" title="Last downloaded episode">
                    <span>✓ Ep ${escapeHtml(progress.last_ep_num)}</span>
                </div>
            `;
        }

        let statusBadge = '';
        if (anime.status) {
            statusBadge = `<span class="card-badge status-badge">${escapeHtml(anime.status)}</span>`;
        }

        const fallbackPosterSvg = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='100' height='140'><rect fill='%23171c2a' width='100' height='140'/><text fill='%2364748b' x='50%' y='50%' dominant-baseline='middle' text-anchor='middle' font-size='12'>No Poster</text></svg>";

        card.innerHTML = `
            <div class="anime-poster-wrapper">
                <img src="${escapeHtml(anime.poster || fallbackPosterSvg)}" alt="${escapeHtml(anime.title)}" loading="lazy" onerror="this.src='${fallbackPosterSvg}'">
                ${statusBadge}
                <button type="button" class="card-bookmark-btn ${bookmarked ? 'bookmarked' : ''}" title="${bookmarked ? 'Remove Bookmark' : 'Bookmark Series'}">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="${bookmarked ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2">
                        <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon>
                    </svg>
                </button>
                ${progressHtml}
            </div>
            <div class="anime-card-content">
                <h4 class="anime-card-title" title="${escapeHtml(anime.title)}">${escapeHtml(anime.title)}</h4>
            </div>
        `;

        card.addEventListener('click', (e) => {
            if (e.target.closest('.card-bookmark-btn')) return;
            openSeries(anime.url, anime);
        });

        const bBtn = card.querySelector('.card-bookmark-btn');
        bBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleBookmark(anime);
        });

        return card;
    }

    // ----------------------------------------------------------------
    // 5. SEARCH LOGIC & QUICK PICKS
    // ----------------------------------------------------------------

    // Quick pick chips listener (1-tap search)
    quickPickChips.forEach(chip => {
        chip.addEventListener('click', () => {
            searchInput.value = chip.textContent.trim();
            searchClearBtn.classList.remove('hidden');
            searchForm.requestSubmit();
        });
    });

    searchInput.addEventListener('input', () => {
        const hasText = searchInput.value.trim().length > 0;
        searchClearBtn.classList.toggle('hidden', !hasText);
        if (!hasText) {
            searchResultsWrapper.classList.add('hidden');
            searchGrid.innerHTML = '';
            if (weeklyScheduleContainer) {
                weeklyScheduleContainer.classList.remove('hidden');
            }
        }
    });

    searchClearBtn.addEventListener('click', () => {
        searchInput.value = '';
        searchClearBtn.classList.add('hidden');
        searchResultsWrapper.classList.add('hidden');
        searchGrid.innerHTML = '';
        if (weeklyScheduleContainer) {
            weeklyScheduleContainer.classList.remove('hidden');
        }
        searchInput.focus();
    });

    searchForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const query = searchInput.value.trim();
        if (!query) return;

        setSearchLoading(true);
        hideStatus();
        if (weeklyScheduleContainer) {
            weeklyScheduleContainer.classList.add('hidden');
        }
        searchResultsWrapper.classList.add('hidden');
        searchGrid.innerHTML = '';

        try {
            const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
            const data = await res.json();

            if (!res.ok || !data.success) {
                showStatus('error', 'Search Error', data.error || 'Failed to fetch search results.');
                return;
            }

            if (data.results && data.results.length > 0) {
                searchCount.textContent = `${data.results.length} Results Found for "${query}"`;
                data.results.forEach(anime => {
                    const card = createAnimeCard(anime);
                    searchGrid.appendChild(card);
                });
                searchResultsWrapper.classList.remove('hidden');
            } else {
                showStatus('warning', 'No Results', `No anime series found matching "${query}".`);
            }
        } catch (err) {
            showStatus('error', 'Network Error', err.message || 'Failed to connect to backend.');
        } finally {
            setSearchLoading(false);
        }
    });

    function setSearchLoading(isLoading) {
        searchSubmitBtn.disabled = isLoading;
        searchSubmitBtn.querySelector('.btn-text').textContent = isLoading ? 'Searching...' : 'Search';
        searchSubmitBtn.querySelector('.spinner').classList.toggle('hidden', !isLoading);
    }

    // ----------------------------------------------------------------
    // 5.5. WEEKLY SCHEDULE (Broadcast Schedule)
    // ----------------------------------------------------------------

    async function fetchWeeklySchedule(forceRefresh = false) {
        if (!weeklyScheduleContainer) return;

        if (!weeklyScheduleData) {
            scheduleLoading.classList.remove('hidden');
            scheduleEmpty.classList.add('hidden');
            scheduleGrid.classList.add('hidden');
        }

        if (forceRefresh && scheduleRefreshBtn) {
            scheduleRefreshBtn.disabled = true;
            scheduleRefreshBtn.querySelector('.refresh-text').textContent = 'Updating...';
        }

        try {
            const res = await fetch(`/api/schedule?refresh=${forceRefresh ? 'true' : 'false'}`);
            const data = await res.json();

            if (data.success && data.days && data.days.length > 0) {
                weeklyScheduleData = data;
                if (!currentScheduleDayKey) {
                    currentScheduleDayKey = data.today || data.days[0].key;
                }
                renderScheduleTabs();
                renderScheduleDay(currentScheduleDayKey);
                if (forceRefresh) {
                    showToast('Schedule updated successfully!');
                }
            } else {
                if (!weeklyScheduleData) {
                    scheduleEmpty.classList.remove('hidden');
                    scheduleGrid.classList.add('hidden');
                }
            }
        } catch (err) {
            console.error('Failed to load schedule:', err);
            if (!weeklyScheduleData) {
                scheduleEmpty.classList.remove('hidden');
                scheduleGrid.classList.add('hidden');
            }
        } finally {
            scheduleLoading.classList.add('hidden');
            if (scheduleRefreshBtn) {
                scheduleRefreshBtn.disabled = false;
                scheduleRefreshBtn.querySelector('.refresh-text').textContent = 'Refresh';
            }
        }
    }

    function renderScheduleTabs() {
        if (!weeklyScheduleData || !scheduleDayTabs) return;
        scheduleDayTabs.innerHTML = '';

        weeklyScheduleData.days.forEach(day => {
            const tab = document.createElement('div');
            tab.className = `schedule-day-tab ${day.key === currentScheduleDayKey ? 'active' : ''} ${day.is_today ? 'is-today' : ''}`;
            tab.dataset.day = day.key;

            tab.innerHTML = `
                <span class="day-name">${escapeHtml(day.short_name || day.key)}</span>
                <span class="day-count">${escapeHtml(day.count || '')}</span>
                ${day.is_today ? '<span class="today-indicator">TODAY</span>' : ''}
            `;

            tab.addEventListener('click', () => {
                currentScheduleDayKey = day.key;
                document.querySelectorAll('.schedule-day-tab').forEach(t => {
                    t.classList.toggle('active', t.dataset.day === day.key);
                });
                renderScheduleDay(day.key);
            });

            scheduleDayTabs.appendChild(tab);
        });
    }

    function renderScheduleDay(dayKey) {
        if (!weeklyScheduleData || !scheduleGrid) return;
        scheduleGrid.innerHTML = '';

        const day = weeklyScheduleData.days.find(d => d.key === dayKey);
        if (!day || !day.items || day.items.length === 0) {
            scheduleEmpty.classList.remove('hidden');
            scheduleGrid.classList.add('hidden');
            return;
        }

        scheduleEmpty.classList.add('hidden');
        scheduleGrid.classList.remove('hidden');

        day.items.forEach(item => {
            const card = createScheduleCard(item);
            scheduleGrid.appendChild(card);
        });
    }

    function createScheduleCard(item) {
        const card = document.createElement('div');
        card.className = 'anime-card schedule-anime-card';

        const bookmarked = isBookmarked(item.url);
        const progress = getAnimeProgress(item.url);

        let progressHtml = '';
        if (progress && progress.last_ep_num) {
            progressHtml = `
                <div class="card-progress-pill" title="Last downloaded episode">
                    <span>✓ Ep ${escapeHtml(progress.last_ep_num)}</span>
                </div>
            `;
        }

        let badgeHtml = '';
        if (item.is_airing_today) {
            badgeHtml = `<span class="card-badge airing-today-badge">🔥 Airing Today</span>`;
        } else if (item.badge) {
            badgeHtml = `<span class="card-badge status-badge">${escapeHtml(item.badge)}</span>`;
        }

        let expectedHtml = '';
        if (item.expected) {
            expectedHtml = `
                <div class="schedule-card-expected" title="${escapeHtml(item.expected)}">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>
                    <span>${escapeHtml(item.expected)}</span>
                </div>
            `;
        }

        const fallbackPosterSvg = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='100' height='140'><rect fill='%23171c2a' width='100' height='140'/><text fill='%2364748b' x='50%' y='50%' dominant-baseline='middle' text-anchor='middle' font-size='12'>No Poster</text></svg>";

        card.innerHTML = `
            <div class="anime-poster-wrapper">
                <img src="${escapeHtml(item.poster || fallbackPosterSvg)}" alt="${escapeHtml(item.title)}" loading="lazy" onerror="this.src='${fallbackPosterSvg}'">
                ${badgeHtml}
                <button type="button" class="card-bookmark-btn ${bookmarked ? 'bookmarked' : ''}" title="${bookmarked ? 'Remove Bookmark' : 'Bookmark Series'}">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="${bookmarked ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2">
                        <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon>
                    </svg>
                </button>
                ${progressHtml}
            </div>
            <div class="anime-card-content">
                <h4 class="anime-card-title" title="${escapeHtml(item.title)}">${escapeHtml(item.title)}</h4>
                ${expectedHtml}
            </div>
        `;

        card.addEventListener('click', (e) => {
            if (e.target.closest('.card-bookmark-btn')) return;
            openSeries(item.url, { title: item.title, poster: item.poster });
        });

        const bBtn = card.querySelector('.card-bookmark-btn');
        bBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleBookmark({
                title: item.title,
                url: item.url,
                poster: item.poster,
                status: item.badge || (item.is_airing_today ? 'Airing Today' : ''),
            });
            // Update bookmark icon on this card
            const isNowBookmarked = isBookmarked(item.url);
            bBtn.classList.toggle('bookmarked', isNowBookmarked);
            bBtn.setAttribute('title', isNowBookmarked ? 'Remove Bookmark' : 'Bookmark Series');
            bBtn.querySelector('svg').setAttribute('fill', isNowBookmarked ? 'currentColor' : 'none');
        });

        return card;
    }

    if (scheduleRefreshBtn) {
        scheduleRefreshBtn.addEventListener('click', () => fetchWeeklySchedule(true));
    }

    // ----------------------------------------------------------------
    // 6. SERIES & EPISODES VIEWER
    // ----------------------------------------------------------------

    async function openSeries(seriesUrl, fallbackMeta = null) {
        tabContents.forEach(c => c.classList.add('hidden'));
        seriesView.classList.remove('hidden');
        hideStatus();
        window.scrollTo({ top: 0, behavior: 'smooth' });

        // Update browser history state
        history.pushState({ view: 'series', url: seriesUrl }, '', '#series');

        // Placeholder loading state
        seriesTitle.textContent = fallbackMeta ? fallbackMeta.title : 'Loading Series...';
        seriesPoster.src = fallbackMeta ? fallbackMeta.poster : '';
        seriesMetaChips.innerHTML = '';
        seriesSynopsis.textContent = 'Fetching complete episode list from LuciferDonghua...';
        synopsisToggleBtn.classList.add('hidden');
        episodesGrid.innerHTML = '<div style="grid-column: 1/-1; padding: 30px; color: var(--text-muted); text-align: center;">Loading episodes...</div>';
        episodesTotalCount.textContent = '...';
        batchPanel.classList.add('hidden');
        episodeFilterInput.value = '';

        try {
            const res = await fetch(`/api/series?url=${encodeURIComponent(seriesUrl)}`);
            const data = await res.json();

            if (!res.ok || !data.success) {
                showStatus('error', 'Failed to Load Series', data.error || 'Could not parse episodes.');
                return;
            }

            currentSeriesData = data;
            currentEpisodes = data.episodes || [];
            isDescending = true;
            sortBtnText.textContent = 'Newest First';
            sortOrderBtn.classList.remove('ascending');

            seriesTitle.textContent = data.title;
            if (data.poster) seriesPoster.src = data.poster;
            
            // Synopsis with Read more toggle
            const synopsisText = data.synopsis || 'No synopsis available.';
            seriesSynopsis.textContent = synopsisText;
            if (synopsisText.length > 160) {
                seriesSynopsis.classList.add('collapsed');
                synopsisToggleBtn.textContent = 'Read more ▼';
                synopsisToggleBtn.classList.remove('hidden');
            } else {
                seriesSynopsis.classList.remove('collapsed');
                synopsisToggleBtn.classList.add('hidden');
            }

            // Meta chips
            let chipsHtml = '';
            if (data.status) {
                const statusClass = data.status.toLowerCase().includes('ongoing') ? 'status-ongoing' : 'status-completed';
                chipsHtml += `<span class="meta-chip ${statusClass}">${escapeHtml(data.status)}</span>`;
            }
            if (data.studio) {
                chipsHtml += `<span class="meta-chip">Studio: ${escapeHtml(data.studio)}</span>`;
            }
            if (data.genres && data.genres.length > 0) {
                data.genres.slice(0, 4).forEach(g => {
                    chipsHtml += `<span class="meta-chip">${escapeHtml(g)}</span>`;
                });
            }
            seriesMetaChips.innerHTML = chipsHtml;

            updateSeriesBookmarkButton();
            updateSeriesProgressBadge();
            renderEpisodeGrid();

        } catch (err) {
            showStatus('error', 'Network Error', err.message || 'Failed to fetch series.');
        }
    }

    // Synopsis expand / collapse
    synopsisToggleBtn.addEventListener('click', () => {
        const isCollapsed = seriesSynopsis.classList.contains('collapsed');
        if (isCollapsed) {
            seriesSynopsis.classList.remove('collapsed');
            synopsisToggleBtn.textContent = 'Read less ▲';
        } else {
            seriesSynopsis.classList.add('collapsed');
            synopsisToggleBtn.textContent = 'Read more ▼';
        }
    });

    function updateSeriesBookmarkButton() {
        if (!currentSeriesData) return;
        const bookmarked = isBookmarked(currentSeriesData.url);
        seriesBookmarkBtn.classList.toggle('bookmarked', bookmarked);
        seriesBookmarkText.textContent = bookmarked ? 'Bookmarked ⭐' : 'Bookmark Series';
    }

    seriesBookmarkBtn.addEventListener('click', () => {
        if (!currentSeriesData) return;
        toggleBookmark(currentSeriesData);
    });

    function updateSeriesProgressBadge() {
        if (!currentSeriesData) return;
        const progress = getAnimeProgress(currentSeriesData.url);
        if (progress && progress.last_ep_num) {
            const count = progress.downloaded_eps ? progress.downloaded_eps.length : 1;
            seriesProgressText.textContent = `Ep ${progress.last_ep_num} (Total grabbed: ${count})`;
            seriesProgressBox.classList.remove('hidden');
        } else {
            seriesProgressBox.classList.add('hidden');
        }
    }

    // Sort order button toggle
    sortOrderBtn.addEventListener('click', () => {
        isDescending = !isDescending;
        sortBtnText.textContent = isDescending ? 'Newest First' : 'Oldest First';
        sortOrderBtn.classList.toggle('ascending', !isDescending);
        renderEpisodeGrid();
    });

    // Episode filter input
    episodeFilterInput.addEventListener('input', () => {
        renderEpisodeGrid();
    });

    const MONTH_NAME_MAP = {
        jan: 0, january: 0,
        feb: 1, february: 1,
        mar: 2, march: 2,
        apr: 3, april: 3,
        may: 4,
        jun: 5, june: 5,
        jul: 6, july: 6,
        aug: 7, august: 7,
        sep: 8, september: 8,
        oct: 9, october: 9,
        nov: 10, november: 10,
        dec: 11, december: 11
    };

    function parseEpisodeDate(dateStr) {
        if (!dateStr || typeof dateStr !== 'string') return null;
        const s = dateStr.trim().toLowerCase();
        if (s.includes('today') || s.includes('hours ago') || s.includes('mins ago') || s.includes('minute')) {
            const now = new Date();
            return { year: now.getFullYear(), month: now.getMonth(), day: now.getDate() };
        }

        // 1. "Month Day, Year" e.g. "November 10, 2026"
        const m1 = s.match(/([a-z]+)\s+(\d{1,2}),?\s+(\d{4})/);
        if (m1 && MONTH_NAME_MAP[m1[1]] !== undefined) {
            return {
                year: parseInt(m1[3], 10),
                month: MONTH_NAME_MAP[m1[1]],
                day: parseInt(m1[2], 10)
            };
        }

        // 2. "Day Month Year" e.g. "10 November 2026"
        const m2 = s.match(/(\d{1,2})\s+([a-z]+),?\s+(\d{4})/);
        if (m2 && MONTH_NAME_MAP[m2[2]] !== undefined) {
            return {
                year: parseInt(m2[3], 10),
                month: MONTH_NAME_MAP[m2[2]],
                day: parseInt(m2[1], 10)
            };
        }

        // 3. ISO / slash format "YYYY-MM-DD" or "YYYY/MM/DD"
        const m3 = s.match(/(\d{4})[-/](\d{1,2})[-/](\d{1,2})/);
        if (m3) {
            return {
                year: parseInt(m3[1], 10),
                month: parseInt(m3[2], 10) - 1,
                day: parseInt(m3[3], 10)
            };
        }

        return null;
    }

    function isEpisodeReleasedToday(ep, altText) {
        const candidates = [ep ? ep.date : '', altText || ''];
        const now = new Date();
        const curYear = now.getFullYear();
        const curMonth = now.getMonth();
        const curDay = now.getDate();

        for (const str of candidates) {
            const parsed = parseEpisodeDate(str);
            if (parsed && parsed.year === curYear && parsed.month === curMonth && parsed.day === curDay) {
                return true;
            }
        }
        return false;
    }

    function renderEpisodeGrid() {
        episodesGrid.innerHTML = '';
        if (!currentEpisodes || currentEpisodes.length === 0) {
            episodesGrid.innerHTML = '<div style="grid-column: 1/-1; text-align: center; color: var(--text-dim); padding: 20px;">No episodes found.</div>';
            episodesTotalCount.textContent = '0';
            return;
        }

        let displayList = isDescending ? [...currentEpisodes] : [...currentEpisodes].reverse();

        const filterVal = episodeFilterInput.value.trim().toLowerCase();
        if (filterVal) {
            displayList = displayList.filter(ep => {
                const numMatch = ep.num && ep.num.toLowerCase().includes(filterVal);
                const titleMatch = ep.title && ep.title.toLowerCase().includes(filterVal);
                return numMatch || titleMatch;
            });
        }

        if (filterVal) {
            episodesTotalCount.textContent = `${displayList.length} of ${currentEpisodes.length}`;
        } else {
            episodesTotalCount.textContent = currentEpisodes.length;
        }

        if (displayList.length === 0) {
            episodesGrid.innerHTML = `<div style="grid-column: 1/-1; text-align: center; color: var(--text-dim); padding: 24px;">No episodes match "${escapeHtml(filterVal)}".</div>`;
            return;
        }

        const progress = getAnimeProgress(currentSeriesData.url);
        const lastDownloadedEpNum = progress ? progress.last_ep_num : null;

        displayList.forEach(ep => {
            const epBtn = document.createElement('button');
            epBtn.type = 'button';
            epBtn.className = 'ep-btn';

            // Clean hover tooltip
            const releaseInfo = ep.date ? ` (Released: ${ep.date})` : '';
            const tooltipText = `Episode ${ep.num}${releaseInfo}`;
            epBtn.title = tooltipText;
            epBtn.setAttribute('alt', tooltipText);

            // Check if released today (same day, month, and year)
            const isToday = isEpisodeReleasedToday(ep, tooltipText);
            if (isToday) {
                epBtn.classList.add('today-episode');
            }

            // Check if downloaded or last downloaded
            const isDownloaded = isEpisodeDownloaded(currentSeriesData.url, ep.num);
            const isLast = (lastDownloadedEpNum && ep.num === lastDownloadedEpNum);

            if (isLast) {
                epBtn.classList.add('last-downloaded');
            } else if (isDownloaded) {
                epBtn.classList.add('downloaded');
            }

            epBtn.innerHTML = `<span class="ep-num">Ep ${escapeHtml(ep.num || '?')}</span>`;
            epBtn.addEventListener('click', () => openEpisodeActionModal(ep));
            episodesGrid.appendChild(epBtn);
        });
    }

    // ----------------------------------------------------------------
    // 7. EPISODE ACTION MODAL, DAILYMOTION MERGER & STREAM EXTRACTION
    // ----------------------------------------------------------------

    function isDailymotionUrl(url) {
        if (!url || typeof url !== 'string') return false;
        return /(?:dailymotion\.com|dai\.ly)/i.test(url);
    }

    function triggerBrowserDownload(downloadUrl, filename) {
        const a = document.createElement('a');
        a.href = downloadUrl;
        if (filename) a.download = filename;
        a.rel = 'noopener noreferrer';
        document.body.appendChild(a);
        a.click();
        a.remove();
    }

    async function runDailymotionDownloadJob({ url, formatIndex = null, filename = null, onProgress = null, onJobCreated = null, shouldAbort = null }) {
        const startRes = await fetch('/api/dailymotion/download', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url, format_index: formatIndex, filename })
        });
        const startData = await startRes.json();
        if (!startRes.ok || !startData.success || !startData.job_id) {
            throw new Error(startData.error || 'Failed to queue Dailymotion download.');
        }

        const jobId = startData.job_id;
        if (onJobCreated) onJobCreated(jobId);

        while (true) {
            if (shouldAbort && shouldAbort()) {
                throw new Error('Cancelled');
            }
            const statusRes = await fetch(`/api/dailymotion/status/${encodeURIComponent(jobId)}`);
            const statusData = await statusRes.json();
            if (!statusRes.ok || !statusData.success) {
                throw new Error(statusData.error || 'Lost track of Dailymotion download job.');
            }
            if (onProgress) onProgress(statusData);

            if (statusData.status === 'ready') {
                return statusData;
            }
            if (statusData.status === 'error') {
                throw new Error(statusData.error || 'Dailymotion merge/download failed.');
            }
            await new Promise(r => setTimeout(r, 700));
        }
    }

    function resetModalDailymotionUI() {
        activeModalDmJobId = null;
        if (modalDmAutoBox) modalDmAutoBox.classList.add('hidden');
        if (modalDmStatusMsg) {
            modalDmStatusMsg.className = 'dm-status-msg';
            modalDmStatusMsg.textContent = 'Detecting available Dailymotion video formats...';
        }
        if (modalDmFormatSelect) {
            modalDmFormatSelect.innerHTML = '';
            modalDmFormatSelect.classList.add('hidden');
        }
        if (modalDmDownloadBtn) modalDmDownloadBtn.disabled = false;
        if (modalDmDownloadText) modalDmDownloadText.textContent = 'Download Merged MP4';
        if (modalDmCancelBtn) modalDmCancelBtn.classList.add('hidden');
        if (modalDmProgressWrap) modalDmProgressWrap.classList.add('hidden');
        if (modalDmProgressFill) modalDmProgressFill.style.width = '0%';
        if (modalDmProgressStage) modalDmProgressStage.textContent = 'Starting...';
        if (modalDmProgressPct) modalDmProgressPct.textContent = '0%';
        if (modalOpenStvBtn) {
            modalOpenStvBtn.className = 'submit-btn full-width';
        }
    }

    async function startModalDailymotionDownload(sessionToken) {
        if (!currentModalStreamUrl || !isDailymotionUrl(currentModalStreamUrl)) return;

        const fmtVal = modalDmFormatSelect && !modalDmFormatSelect.classList.contains('hidden')
            ? parseInt(modalDmFormatSelect.value, 10)
            : null;
        const preferredName = currentSeriesData && currentModalEpisode
            ? `${currentSeriesData.title} - Ep ${currentModalEpisode.num || ''}`
            : null;

        if (modalDmDownloadBtn) modalDmDownloadBtn.disabled = true;
        if (modalDmDownloadText) modalDmDownloadText.textContent = 'Preparing & Merging MP4...';
        if (modalDmCancelBtn) modalDmCancelBtn.classList.remove('hidden');
        if (modalDmProgressWrap) modalDmProgressWrap.classList.remove('hidden');
        if (modalDmProgressFill) modalDmProgressFill.style.width = '3%';
        if (modalDmProgressStage) modalDmProgressStage.textContent = 'Connecting to Dailymotion...';
        if (modalDmProgressPct) modalDmProgressPct.textContent = '3%';

        if (currentSeriesData && currentModalEpisode) {
            setAnimeProgress(currentSeriesData.url, currentModalEpisode);
            renderEpisodeGrid();
        }

        try {
            const readyJob = await runDailymotionDownloadJob({
                url: currentModalStreamUrl,
                formatIndex: Number.isInteger(fmtVal) ? fmtVal : null,
                filename: preferredName,
                shouldAbort: () => sessionToken !== activeModalSessionToken,
                onJobCreated: (jid) => {
                    if (sessionToken === activeModalSessionToken) {
                        activeModalDmJobId = jid;
                    }
                },
                onProgress: (st) => {
                    if (sessionToken !== activeModalSessionToken) return;
                    const pct = Math.max(2, Math.min(100, st.progress || 0));
                    if (modalDmProgressFill) modalDmProgressFill.style.width = `${pct}%`;
                    if (modalDmProgressPct) modalDmProgressPct.textContent = `${pct}%`;
                    if (modalDmProgressStage) modalDmProgressStage.textContent = st.stage || 'Processing...';
                }
            });

            if (sessionToken !== activeModalSessionToken) return;

            if (modalDmProgressFill) modalDmProgressFill.style.width = '100%';
            if (modalDmProgressPct) modalDmProgressPct.textContent = '100%';
            if (modalDmProgressStage) modalDmProgressStage.textContent = `✓ ${readyJob.filename} (${readyJob.downloaded_mb} MB)`;
            if (modalDmCancelBtn) modalDmCancelBtn.classList.add('hidden');
            if (modalDmDownloadBtn) modalDmDownloadBtn.disabled = false;
            if (modalDmDownloadText) modalDmDownloadText.textContent = '✓ Saved! Download MP4 Again';

            triggerBrowserDownload(readyJob.download_url, readyJob.filename);
            showToast(`Downloading ${readyJob.filename}`);
        } catch (err) {
            if (sessionToken !== activeModalSessionToken || err.message === 'Cancelled') return;
            if (modalDmStatusMsg) {
                modalDmStatusMsg.className = 'dm-status-msg error';
                modalDmStatusMsg.textContent = `Auto-download failed: ${err.message}. You can still use SaveTheVideo below.`;
            }
            if (modalDmCancelBtn) modalDmCancelBtn.classList.add('hidden');
            if (modalDmDownloadBtn) modalDmDownloadBtn.disabled = false;
            if (modalDmDownloadText) modalDmDownloadText.textContent = 'Retry Merged MP4';
        }
    }

    async function inspectModalDailymotion(streamUrl, sessionToken) {
        if (!modalDmAutoBox) return;
        modalDmAutoBox.classList.remove('hidden');
        if (modalOpenStvBtn) {
            modalOpenStvBtn.className = 'action-btn secondary full-width';
        }
        if (modalDmAutostartChk) {
            modalDmAutostartChk.checked = localStorage.getItem(LS_DM_AUTOSTART_KEY) === 'true';
        }

        try {
            const res = await fetch('/api/dailymotion/inspect', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: streamUrl })
            });
            const info = await res.json();
            if (sessionToken !== activeModalSessionToken) return;

            if (!res.ok || !info.success || !info.formats || info.formats.length === 0) {
                if (modalDmStatusMsg) {
                    modalDmStatusMsg.className = 'dm-status-msg error';
                    modalDmStatusMsg.textContent = info.error || 'Could not inspect Dailymotion qualities automatically.';
                }
                if (info.blocked_by_cdn && modalOpenStvBtn) {
                    modalOpenStvBtn.className = 'submit-btn full-width';
                }
                if (modalDmDownloadText) {
                    modalDmDownloadText.textContent = info.blocked_by_cdn ? 'Retry Direct MP4' : 'Download Merged MP4';
                }
                return;
            }

            if (modalDmFormatSelect) {
                modalDmFormatSelect.innerHTML = '';
                info.formats.forEach((fmt) => {
                    const opt = document.createElement('option');
                    opt.value = fmt.index;
                    const isPicked = fmt.index === info.selected_index;
                    opt.textContent = isPicked ? `★ ${fmt.label} (Auto-Picked)` : fmt.label;
                    if (isPicked) opt.selected = true;
                    modalDmFormatSelect.appendChild(opt);
                });
                modalDmFormatSelect.classList.remove('hidden');
            }

            if (modalDmStatusMsg) {
                modalDmStatusMsg.className = 'dm-status-msg';
                const selLabel = info.selected_format ? info.selected_format.label : 'Auto';
                modalDmStatusMsg.textContent = `✓ ${info.selection_reason}: ${selLabel} + Default Audio`;
            }

            if (modalDmAutostartChk && modalDmAutostartChk.checked) {
                startModalDailymotionDownload(sessionToken);
            }
        } catch (err) {
            if (sessionToken !== activeModalSessionToken) return;
            if (modalDmStatusMsg) {
                modalDmStatusMsg.className = 'dm-status-msg error';
                modalDmStatusMsg.textContent = 'Could not reach Dailymotion metadata. You can click Download to retry or use SaveTheVideo.';
            }
        }
    }

    async function openEpisodeActionModal(episode) {
        if (!episode || !episode.url) return;
        currentModalEpisode = episode;
        activeModalSessionToken += 1;
        const sessionToken = activeModalSessionToken;

        // Show modal immediately so user sees responsiveness
        if (episodeModal) {
            episodeModal.classList.remove('hidden');
        }

        if (modalEpisodeTitle) modalEpisodeTitle.textContent = `Episode ${episode.num || '?'}`;
        if (modalSeriesName) modalSeriesName.textContent = currentSeriesData ? currentSeriesData.title : '';
        if (modalOpenOriginalBtn) modalOpenOriginalBtn.href = episode.url;

        // Reset modal state
        resetModalDailymotionUI();
        if (modalLoading) modalLoading.classList.remove('hidden');
        if (modalSuccess) modalSuccess.classList.add('hidden');
        if (modalFailed) modalFailed.classList.add('hidden');
        if (modalCopyLinkText) modalCopyLinkText.textContent = 'Copy Direct Stream URL';
        currentModalStreamUrl = '';

        try {
            const res = await fetch('/api/extract', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: episode.url })
            });
            const data = await res.json();
            if (sessionToken !== activeModalSessionToken) return;

            modalLoading.classList.add('hidden');

            if (res.ok && data.success && data.links && data.links.length > 0) {
                // Priority #1 stream link
                currentModalStreamUrl = data.links[0];
                const saveTheVideoUrl = `https://www.savethevideo.com/home?url=${encodeURIComponent(currentModalStreamUrl)}`;

                modalSourceBadge.textContent = data.source === 'iframe_selector' ? 'DOM iframe Player' : 'Dailymotion Player Embed';
                modalStreamUrl.textContent = currentModalStreamUrl;
                modalOpenStvBtn.href = saveTheVideoUrl;

                modalSuccess.classList.remove('hidden');

                // Mark episode as downloaded in individual history & auto-sync to cloud
                if (currentSeriesData) {
                    setAnimeProgress(currentSeriesData.url, episode);
                    renderEpisodeGrid();
                }

                // Contingent on Dailymotion link: inspect & enable in-site automated download + merge
                if (isDailymotionUrl(currentModalStreamUrl)) {
                    inspectModalDailymotion(currentModalStreamUrl, sessionToken);
                }
            } else {
                modalErrorMsg.textContent = data.error || 'No direct video stream found on this episode page. You can still watch it on LuciferDonghua below.';
                modalFailed.classList.remove('hidden');
            }
        } catch (err) {
            if (sessionToken !== activeModalSessionToken) return;
            modalLoading.classList.add('hidden');
            modalErrorMsg.textContent = 'Network error while extracting video link. Please try opening on LuciferDonghua.';
            modalFailed.classList.remove('hidden');
        }
    }

    if (modalDmAutostartChk) {
        modalDmAutostartChk.addEventListener('change', () => {
            localStorage.setItem(LS_DM_AUTOSTART_KEY, modalDmAutostartChk.checked ? 'true' : 'false');
        });
    }

    if (modalDmDownloadBtn) {
        modalDmDownloadBtn.addEventListener('click', () => {
            startModalDailymotionDownload(activeModalSessionToken);
        });
    }

    if (modalDmCancelBtn) {
        modalDmCancelBtn.addEventListener('click', async () => {
            const jid = activeModalDmJobId;
            activeModalSessionToken += 1;
            if (jid) {
                fetch(`/api/dailymotion/cancel/${encodeURIComponent(jid)}`, { method: 'POST' }).catch(() => {});
            }
            if (modalDmCancelBtn) modalDmCancelBtn.classList.add('hidden');
            if (modalDmDownloadBtn) modalDmDownloadBtn.disabled = false;
            if (modalDmDownloadText) modalDmDownloadText.textContent = 'Download Merged MP4';
            if (modalDmProgressStage) modalDmProgressStage.textContent = 'Cancelled';
        });
    }

    // Modal action click listeners to guarantee watched progress is recorded & synced
    if (modalOpenOriginalBtn) {
        modalOpenOriginalBtn.addEventListener('click', () => {
            if (currentSeriesData && currentModalEpisode) {
                setAnimeProgress(currentSeriesData.url, currentModalEpisode);
                renderEpisodeGrid();
            }
        });
    }

    if (modalOpenStvBtn) {
        modalOpenStvBtn.addEventListener('click', () => {
            if (currentSeriesData && currentModalEpisode) {
                setAnimeProgress(currentSeriesData.url, currentModalEpisode);
                renderEpisodeGrid();
            }
        });
    }

    // Copy stream link inside modal
    modalCopyLinkBtn.addEventListener('click', async () => {
        if (!currentModalStreamUrl) return;
        const success = await copyToClipboard(currentModalStreamUrl);
        if (success) {
            modalCopyLinkText.textContent = '✓ Copied Stream URL!';
            showToast('Stream URL copied to clipboard');
            setTimeout(() => {
                modalCopyLinkText.textContent = 'Copy Direct Stream URL';
            }, 2200);
        }
    });

    // Close modal handlers
    function closeEpisodeModal() {
        if (activeModalDmJobId && modalDmCancelBtn && !modalDmCancelBtn.classList.contains('hidden')) {
            fetch(`/api/dailymotion/cancel/${encodeURIComponent(activeModalDmJobId)}`, { method: 'POST' }).catch(() => {});
        }
        activeModalSessionToken += 1;
        activeModalDmJobId = null;
        episodeModal.classList.add('hidden');
    }

    modalCloseBtn.addEventListener('click', closeEpisodeModal);

    episodeModal.addEventListener('click', (e) => {
        if (e.target === episodeModal) {
            closeEpisodeModal();
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !episodeModal.classList.contains('hidden')) {
            closeEpisodeModal();
        }
    });

    // ----------------------------------------------------------------
    // 8. BATCH RANGE DOWNLOADER
    // ----------------------------------------------------------------

    batchDownloadModalBtn.addEventListener('click', () => {
        batchPanel.classList.toggle('hidden');
    });

    batchCloseBtn.addEventListener('click', () => {
        batchPanel.classList.add('hidden');
    });

    function parseEpNumInt(ep) {
        if (!ep || !ep.num) return null;
        const match = ep.num.match(/\d+/);
        return match ? parseInt(match[0], 10) : null;
    }

    // Next 5 Unwatched
    batchNext5Btn.addEventListener('click', () => {
        if (!currentEpisodes || currentEpisodes.length === 0) return;

        const progress = getAnimeProgress(currentSeriesData.url);
        let startEp = 1;

        if (progress && progress.last_ep_num) {
            const parsedLast = parseInt(progress.last_ep_num.match(/\d+/)?.[0] || '0', 10);
            if (parsedLast > 0) startEp = parsedLast + 1;
        }

        batchFromInput.value = startEp;
        batchToInput.value = startEp + 4;
        showBatchStatus(`Selected Ep ${startEp} to ${startEp + 4}. Click "Open Range" to process.`);
    });

    // Execute Batch Range
    batchExecuteBtn.addEventListener('click', async () => {
        const fromNum = parseInt(batchFromInput.value, 10);
        const toNum = parseInt(batchToInput.value, 10);

        if (isNaN(fromNum) || isNaN(toNum) || fromNum > toNum) {
            showBatchStatus('Please enter a valid From and To episode range.', true);
            return;
        }

        const episodesInRange = currentEpisodes.filter(ep => {
            const n = parseEpNumInt(ep);
            return n !== null && n >= fromNum && n <= toNum;
        });

        episodesInRange.sort((a, b) => parseEpNumInt(a) - parseEpNumInt(b));

        if (episodesInRange.length === 0) {
            showBatchStatus(`No episodes found between #${fromNum} and #${toNum}.`, true);
            return;
        }

        const mode = batchModeSelect ? batchModeSelect.value : 'auto_mp4';
        showBatchStatus(`Processing ${episodesInRange.length} episodes (${mode === 'auto_mp4' ? 'Auto-Download MP4' : 'SaveTheVideo Tabs'})...`);
        batchExecuteBtn.disabled = true;

        for (let i = 0; i < episodesInRange.length; i++) {
            const ep = episodesInRange[i];
            showBatchStatus(`Extracting Ep ${ep.num} (${i + 1}/${episodesInRange.length})...`);
            
            try {
                const res = await fetch('/api/extract', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ url: ep.url })
                });
                const data = await res.json();
                if (res.ok && data.success && data.links && data.links.length > 0) {
                    const streamLink = data.links[0];
                    if (mode === 'auto_mp4' && isDailymotionUrl(streamLink)) {
                        const fname = `${currentSeriesData.title} - Ep ${ep.num || ''}`;
                        const readyJob = await runDailymotionDownloadJob({
                            url: streamLink,
                            filename: fname,
                            onProgress: (st) => {
                                showBatchStatus(`Ep ${ep.num} (${i + 1}/${episodesInRange.length}): ${st.stage || 'Processing'} (${st.progress || 0}%)`);
                            }
                        });
                        triggerBrowserDownload(readyJob.download_url, readyJob.filename);
                        setAnimeProgress(currentSeriesData.url, ep);
                        renderEpisodeGrid();
                    } else {
                        const saveTheVideoUrl = `https://www.savethevideo.com/home?url=${encodeURIComponent(streamLink)}`;
                        window.open(saveTheVideoUrl, '_blank', 'noopener,noreferrer');
                        setAnimeProgress(currentSeriesData.url, ep);
                    }
                }
            } catch (err) {
                console.error(err);
                showBatchStatus(`Ep ${ep.num} error: ${err.message}`, true);
            }
            await new Promise(r => setTimeout(r, 800));
        }

        showBatchStatus(`✓ Done! Processed ${episodesInRange.length} episodes.`);
        batchExecuteBtn.disabled = false;
        renderEpisodeGrid();
        syncWithCloud(false);
    });

    function showBatchStatus(msg, isError = false) {
        batchStatus.textContent = msg;
        batchStatus.style.color = isError ? '#fca5a5' : '#a7f3d0';
        batchStatus.classList.remove('hidden');
    }

    // ----------------------------------------------------------------
    // 9. DIRECT URL EXTRACTOR
    // ----------------------------------------------------------------

    targetUrlInput.addEventListener('input', () => {
        clearBtn.classList.toggle('hidden', targetUrlInput.value.trim().length === 0);
    });

    clearBtn.addEventListener('click', () => {
        targetUrlInput.value = '';
        clearBtn.classList.add('hidden');
        targetUrlInput.focus();
    });

    pasteBtn.addEventListener('click', async () => {
        try {
            const text = await navigator.clipboard.readText();
            if (text) {
                targetUrlInput.value = text.trim();
                clearBtn.classList.remove('hidden');
                targetUrlInput.focus();
            }
        } catch (err) {
            showToast('Unable to read clipboard. Please paste manually.');
        }
    });

    extractForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const url = targetUrlInput.value.trim();
        if (!url) return;

        setDirectLoading(true);
        hideStatus();
        directResultsSection.classList.add('hidden');
        directLinksList.innerHTML = '';
        directLinks = [];

        try {
            const response = await fetch('/api/extract', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url })
            });
            const data = await response.json();

            if (!response.ok || !data.success) {
                showStatus('error', 'Extraction Failed', data.error || 'No video link detected.');
                return;
            }

            if (data.links && data.links.length > 0) {
                directLinks = data.links;
                displayDirectResults(data.links, data.source);
            } else {
                showStatus('warning', 'No Links', data.error || 'No matching links found.');
            }
        } catch (err) {
            showStatus('error', 'Network Error', err.message || 'Connection failed.');
        } finally {
            setDirectLoading(false);
        }
    });

    function setDirectLoading(isLoading) {
        extractSubmitBtn.disabled = isLoading;
        extractSubmitBtn.querySelector('.btn-text').textContent = isLoading ? 'Extracting...' : 'Extract Links';
        extractSubmitBtn.querySelector('.spinner').classList.toggle('hidden', !isLoading);
    }

    function displayDirectResults(links, source) {
        directLinksList.innerHTML = '';
        directResultsCount.textContent = `${links.length} Link${links.length > 1 ? 's' : ''} Found`;
        const sourceLabel = source === 'direct_dailymotion'
            ? 'Direct Dailymotion URL'
            : (source === 'iframe_selector' ? 'DOM iframe (#pembed)' : 'Dailymotion Fallback');
        directResultsSource.textContent = `Source: ${sourceLabel}`;

        if (directOpenAllBtn) {
            directOpenAllBtn.classList.toggle('hidden', links.length <= 1);
        }

        links.forEach((link, idx) => {
            const isDm = isDailymotionUrl(link);
            const saveTheVideoUrl = `https://www.savethevideo.com/home?url=${encodeURIComponent(link)}`;
            const card = document.createElement('div');
            card.className = 'link-card link-card-col';

            card.innerHTML = `
                <div class="link-card-top">
                    <div class="link-info">
                        <span class="link-index">#${idx + 1}</span>
                        <span class="link-url" title="${escapeHtml(link)}">${escapeHtml(link)}</span>
                    </div>
                    <div class="link-actions-group">
                        ${isDm ? `
                        <button type="button" class="action-btn dm-download-btn dm-direct-dl-btn">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>
                            <span>Auto Download MP4 (720p &gt; 808p)</span>
                        </button>
                        ` : ''}
                        <a href="${escapeHtml(saveTheVideoUrl)}" target="_blank" rel="noopener noreferrer" class="action-btn ${isDm ? 'secondary' : 'primary-action'}">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><polyline points="15 3 21 3 21 9"></polyline><line x1="10" y1="14" x2="21" y2="3"></line></svg>
                            <span>Open in SaveTheVideo</span>
                        </a>
                        <button type="button" class="action-btn secondary copy-raw-btn" data-url="${escapeHtml(link)}">
                            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
                            <span>Copy URL</span>
                        </button>
                    </div>
                </div>
                <div class="dm-progress-wrap dm-direct-progress hidden">
                    <div class="dm-progress-bar-track">
                        <div class="dm-progress-bar-fill" style="width: 0%"></div>
                    </div>
                    <div class="dm-progress-meta">
                        <span class="dm-direct-stage">Starting...</span>
                        <span class="dm-direct-pct">0%</span>
                    </div>
                </div>
            `;

            const dmBtn = card.querySelector('.dm-direct-dl-btn');
            if (dmBtn) {
                const progWrap = card.querySelector('.dm-direct-progress');
                const progFill = card.querySelector('.dm-progress-bar-fill');
                const progStage = card.querySelector('.dm-direct-stage');
                const progPct = card.querySelector('.dm-direct-pct');

                dmBtn.addEventListener('click', async () => {
                    dmBtn.disabled = true;
                    const labelSpan = dmBtn.querySelector('span');
                    labelSpan.textContent = 'Merging MP4...';
                    progWrap.classList.remove('hidden');
                    progFill.style.width = '4%';
                    progStage.textContent = 'Inspecting Dailymotion streams...';
                    progPct.textContent = '4%';

                    try {
                        const readyJob = await runDailymotionDownloadJob({
                            url: link,
                            onProgress: (st) => {
                                const pct = Math.max(4, Math.min(100, st.progress || 0));
                                progFill.style.width = `${pct}%`;
                                progPct.textContent = `${pct}%`;
                                progStage.textContent = st.stage || 'Processing...';
                            }
                        });
                        progFill.style.width = '100%';
                        progPct.textContent = '100%';
                        progStage.textContent = `✓ ${readyJob.filename} (${readyJob.downloaded_mb} MB)`;
                        labelSpan.textContent = '✓ Saved! Download Again';
                        dmBtn.disabled = false;
                        triggerBrowserDownload(readyJob.download_url, readyJob.filename);
                        showToast(`Downloading ${readyJob.filename}`);
                    } catch (err) {
                        progStage.textContent = `Error: ${err.message}`;
                        labelSpan.textContent = 'Retry Auto Download';
                        dmBtn.disabled = false;
                    }
                });
            }

            const copyBtn = card.querySelector('.copy-raw-btn');
            copyBtn.addEventListener('click', async () => {
                const u = copyBtn.getAttribute('data-url');
                const ok = await copyToClipboard(u);
                if (ok) {
                    copyBtn.innerHTML = `<span>✓ Copied!</span>`;
                    showToast('Copied raw stream URL');
                    setTimeout(() => {
                        copyBtn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg><span>Copy URL</span>`;
                    }, 2000);
                }
            });

            directLinksList.appendChild(card);
        });

        directResultsSection.classList.remove('hidden');
    }

    if (directOpenAllBtn) {
        directOpenAllBtn.addEventListener('click', () => {
            directLinks.forEach(link => {
                const stvUrl = `https://www.savethevideo.com/home?url=${encodeURIComponent(link)}`;
                window.open(stvUrl, '_blank', 'noopener,noreferrer');
            });
        });
    }

    // ----------------------------------------------------------------
    // 10. STATUS, TOAST & UTILS
    // ----------------------------------------------------------------

    function showStatus(type, title, message) {
        statusBox.className = `status-box ${type}`;
        statusTitle.textContent = title;
        statusMessage.textContent = message;

        let iconSvg = '';
        if (type === 'error') {
            iconSvg = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>`;
        } else if (type === 'warning') {
            iconSvg = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>`;
        } else {
            iconSvg = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>`;
        }
        statusIcon.innerHTML = iconSvg;
        statusContainer.classList.remove('hidden');
    }

    function hideStatus() {
        statusContainer.classList.add('hidden');
    }

    function showToast(message) {
        if (toastTimeout) clearTimeout(toastTimeout);
        toast.textContent = message;
        toast.classList.remove('hidden');
        toastTimeout = setTimeout(() => {
            toast.classList.add('hidden');
        }, 2800);
    }

    async function copyToClipboard(text) {
        try {
            if (navigator.clipboard && window.isSecureContext) {
                await navigator.clipboard.writeText(text);
                return true;
            } else {
                const textArea = document.createElement('textarea');
                textArea.value = text;
                textArea.style.position = 'fixed';
                textArea.style.left = '-999999px';
                textArea.style.top = '-999999px';
                document.body.appendChild(textArea);
                textArea.focus();
                textArea.select();
                const successful = document.execCommand('copy');
                textArea.remove();
                return successful;
            }
        } catch (err) {
            return false;
        }
    }

    function escapeHtml(str) {
        return String(str || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    // ----------------------------------------------------------------
    // 11. INITIALIZATION & AUTO RE-SYNC
    // ----------------------------------------------------------------
    updateBookmarksCountBadge();
    fetchWeeklySchedule(); // Auto-fetch Weekly Schedule by default on load
    updateSyncUI();

    // Auto re-sync from cloud back to local device on fresh page load
    if (getSyncKey()) {
        syncWithCloud(false);
    }

    // Auto re-sync when returning to the tab / window focus
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible' && getSyncKey()) {
            syncWithCloud(false);
        }
    });

    window.addEventListener('focus', () => {
        if (getSyncKey()) {
            syncWithCloud(false);
        }
    });

    // Mobile background flush on pagehide
    window.addEventListener('pagehide', () => {
        if (getSyncKey()) {
            syncWithCloud(false);
        }
    });

    const existingBookmarks = getBookmarks();
    if (existingBookmarks.length > 0) {
        switchTab('bookmarks-tab');
    } else {
        switchTab('search-tab');
    }
});
