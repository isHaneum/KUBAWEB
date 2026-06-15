// ============================================================
// KUMAP - Interactive Campus Map Logic
// ============================================================

(function() {
    'use strict';

    // -- State --
    var kumapMap = null;
    var kumapMarkers = [];
    var kumapOverlays = [];
    var kumapMyMarker = null;
    var kumapMyPos = null;
    var kumapSelectedIdx = -1;
    var kumapCurrentCat = 'all';
    var kumapSearchTimeout = null;
    var kumapApiAvailable = false;
    var kumapInitSuccess = false;
    var kumapSdkReady = false;   // SDK script loaded AND kakao.maps available
    var kumapSdkFailed = false;  // SDK permanently failed (403, etc.)

    // -- Expose functions globally --
    window.kumapSelectPlace = selectPlace;
    window.kumapFilterCat = filterCat;
    window.kumapSearch = doSearch;
    window.kumapClearSearch = clearSearch;
    window.kumapShowResults = showResults;
    window.kumapGoToMyLocation = goToMyLocation;
    window.kumapOpenEdit = openEditModal;
    window.kumapCloseEdit = closeEditModal;
    window.kumapSaveBuilding = saveBuilding;

    // ============================================================
    // MARKER SVG
    // ============================================================
    function createMarkerImage(color) {
        var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="40" viewBox="0 0 28 40">' +
            '<path d="M14 0C6.27 0 0 6.27 0 14c0 10.5 14 26 14 26s14-15.5 14-26C28 6.27 21.73 0 14 0z" fill="' + color + '" stroke="#fff" stroke-width="2"/>' +
            '<circle cx="14" cy="14" r="5.5" fill="white" opacity="0.9"/></svg>';
        return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    }

    // ============================================================
    // SDK STATUS DETECTION
    // ============================================================
    // The base.html sets window._kumapSdkStatus to:
    //   'loading' → SDK script tag present, loading
    //   'loaded'  → SDK script loaded, kakao global exists
    //   'error'   → SDK script failed (onerror or kakao missing after load)
    //   'nokey'   → No API key provided

    function _checkSdkStatus() {
        var status = window._kumapSdkStatus || 'unknown';

        // If SDK returned an error page (403), the script "loads" but kakao is undefined
        if (typeof kakao !== 'undefined' && kakao.maps) {
            kumapSdkReady = true;
            return 'ready';
        }
        if (status === 'error' || status === 'nokey') {
            kumapSdkFailed = true;
            return 'failed';
        }
        if (status === 'loaded' && typeof kakao === 'undefined') {
            // SDK script "loaded" (HTTP 200/403) but returned JSON error instead of JS
            kumapSdkFailed = true;
            return 'failed';
        }
        if (status === 'loading') {
            return 'loading';
        }
        // SDK might not have set status yet (race condition)
        return typeof kakao !== 'undefined' ? 'ready' : 'loading';
    }

    // ============================================================
    // INITIALIZE
    // ============================================================
    function initKumap() {
        console.log('[KUMAP] initKumap called');

        if (kumapInitSuccess) {
            console.log('[KUMAP] Already initialized successfully');
            return;
        }

        // Check SDK status first
        var sdkStatus = _checkSdkStatus();
        console.log('[KUMAP] SDK status:', sdkStatus, '| _kumapSdkStatus:', window._kumapSdkStatus);

        if (sdkStatus === 'failed') {
            console.warn('[KUMAP] SDK permanently failed');
            _showFallback('Kakao Maps API is currently unavailable.');
            return;
        }

        // Check if map container is visible and has dimensions
        var container = document.getElementById('kumap-map');
        if (!container) {
            console.log('[KUMAP] No map container found');
            return;
        }

        // Make sure map div is visible (undo any prior fallback hiding)
        container.style.display = '';

        if (container.offsetWidth === 0 || container.offsetHeight === 0) {
            console.log('[KUMAP] Container not visible (w=' + container.offsetWidth + ', h=' + container.offsetHeight + '), deferring');
            return; // Will retry on tab switch
        }

        if (sdkStatus === 'ready') {
            console.log('[KUMAP] SDK ready, loading maps...');
            try {
                kakao.maps.load(function() {
                    console.log('[KUMAP] kakao.maps.load callback fired');
                    _createMapInstance();
                });
            } catch(e) {
                console.warn('[KUMAP] kakao.maps.load failed:', e);
                _showFallback('Map initialization error.');
            }
        } else {
            // Status is 'loading' — SDK script still loading, poll
            console.log('[KUMAP] SDK still loading, polling...');
            _pollForSdk(0);
        }
    }

    var SDK_POLL_INTERVAL = 500;
    var SDK_POLL_MAX = 20; // 10 seconds max

    function _pollForSdk(attempt) {
        if (kumapInitSuccess || kumapSdkFailed) return;

        var status = _checkSdkStatus();
        if (status === 'ready') {
            initKumap();
            return;
        }
        if (status === 'failed') {
            _showFallback('Kakao Maps API is currently unavailable.');
            return;
        }
        if (attempt >= SDK_POLL_MAX) {
            console.warn('[KUMAP] SDK load timeout after ' + (attempt * SDK_POLL_INTERVAL / 1000) + 's');
            _showFallback('Map could not load. Please try refreshing.');
            return;
        }
        setTimeout(function() { _pollForSdk(attempt + 1); }, SDK_POLL_INTERVAL);
    }

    function _showFallback(msg) {
        console.log('[KUMAP] Showing fallback:', msg);
        kumapApiAvailable = false;
        // Show fallback overlay but do NOT hide map div (that breaks retries)
        var fb = document.getElementById('kumap-fallback');
        if (fb) fb.style.display = 'block';
        var textEl = document.getElementById('kumap-fallback-text');
        if (textEl && msg) textEl.textContent = msg;
        renderPlaceList();
    }

    function _hideFallback() {
        var fb = document.getElementById('kumap-fallback');
        if (fb) fb.style.display = 'none';
        var mapEl = document.getElementById('kumap-map');
        if (mapEl) mapEl.style.display = '';
    }

    function _createMapInstance() {
        var container = document.getElementById('kumap-map');
        if (!container) return;

        if (container.offsetWidth === 0 || container.offsetHeight === 0) {
            console.log('[KUMAP] _createMapInstance: container hidden, deferring');
            return;
        }

        try {
            _hideFallback();
            kumapApiAvailable = true;
            kumapInitSuccess = true;
            var options = {
                center: new kakao.maps.LatLng(KU_CENTER.lat, KU_CENTER.lng),
                level: 4
            };
            kumapMap = new kakao.maps.Map(container, options);
            console.log('[KUMAP] Map instance created successfully');

            var zoomControl = new kakao.maps.ZoomControl();
            kumapMap.addControl(zoomControl, kakao.maps.ControlPosition.LEFT);

            _createAllMarkers();

            kakao.maps.event.addListener(kumapMap, 'click', function() {
                deselectPlace();
            });

            renderPlaceList();
        } catch(e) {
            console.error('[KUMAP] Map creation failed:', e);
            kumapInitSuccess = false;
            _showFallback();
        }
    }

    // ============================================================
    // MARKERS
    // ============================================================
    function _createAllMarkers() {
        KU_BUILDINGS.forEach(function(b, idx) {
            if (!b.lat || !b.lng) return;

            var color = KU_CAT_COLORS[b.cat] || '#666';
            var imgSrc = createMarkerImage(color);
            var imgSize = new kakao.maps.Size(28, 40);
            var imgOpt = { offset: new kakao.maps.Point(14, 40) };
            var markerImage = new kakao.maps.MarkerImage(imgSrc, imgSize, imgOpt);

            var marker = new kakao.maps.Marker({
                map: kumapMap,
                position: new kakao.maps.LatLng(b.lat, b.lng),
                image: markerImage,
                title: b.name,
                clickable: true
            });

            marker._kuIdx = idx;
            marker._kuCat = b.cat;

            kakao.maps.event.addListener(marker, 'click', function() {
                selectPlace(idx);
            });

            kumapMarkers.push(marker);
        });
    }

    // ============================================================
    // SELECT / DESELECT
    // ============================================================
    function selectPlace(idx) {
        var b = KU_BUILDINGS[idx];
        if (!b) return;

        kumapSelectedIdx = idx;

        kumapOverlays.forEach(function(o) { o.setMap(null); });
        kumapOverlays = [];

        if (kumapMap && kumapApiAvailable) {
            var pos = new kakao.maps.LatLng(b.lat, b.lng);
            kumapMap.setLevel(3);
            kumapMap.panTo(pos);

            var content = '<div style="padding:5px 12px;background:var(--primary,#8B2635);color:#fff;border-radius:8px;font-size:12px;font-weight:700;white-space:nowrap;box-shadow:0 2px 10px rgba(0,0,0,0.25);transform:translateY(-6px);pointer-events:none;">' +
                b.name.split('(')[0].trim() + (b.num ? '(' + b.num + ')' : '') + '</div>';
            var overlay = new kakao.maps.CustomOverlay({
                map: kumapMap,
                position: pos,
                content: content,
                yAnchor: 2.5,
                xAnchor: 0.5
            });
            kumapOverlays.push(overlay);
        }

        renderPlaceList();

        setTimeout(function() {
            var card = document.querySelector('.kumap-place-card.selected');
            if (card) card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }, 50);
        
        // Deep link: update hash with building index
        if (typeof _updateUrlHash === 'function') _updateUrlHash('kumap', String(idx));
    }

    function deselectPlace() {
        kumapSelectedIdx = -1;
        kumapOverlays.forEach(function(o) { o.setMap(null); });
        kumapOverlays = [];
        renderPlaceList();
    }

    // ============================================================
    // FILTER
    // ============================================================
    function filterCat(cat, btn) {
        kumapCurrentCat = cat;

        document.querySelectorAll('.kumap-cat').forEach(function(b) { b.classList.remove('active'); });
        if (btn) btn.classList.add('active');

        if (kumapApiAvailable) {
            kumapMarkers.forEach(function(m) {
                m.setMap((cat === 'all' || m._kuCat === cat) ? kumapMap : null);
            });
        }

        if (kumapSelectedIdx >= 0 && cat !== 'all') {
            var b = KU_BUILDINGS[kumapSelectedIdx];
            if (b && b.cat !== cat) {
                kumapSelectedIdx = -1;
                kumapOverlays.forEach(function(o) { o.setMap(null); });
                kumapOverlays = [];
            }
        }

        renderPlaceList();
    }

    // ============================================================
    // SEARCH
    // ============================================================
    function doSearch() {
        clearTimeout(kumapSearchTimeout);
        kumapSearchTimeout = setTimeout(function() {
            renderPlaceList();
        }, 150);

        var q = (document.getElementById('kumap-search-input').value || '').trim();
        document.getElementById('kumap-search-clear').style.display = q ? 'block' : 'none';
    }

    function showResults() {
        var q = (document.getElementById('kumap-search-input').value || '').trim();
        if (q) doSearch();
    }

    function clearSearch() {
        document.getElementById('kumap-search-input').value = '';
        document.getElementById('kumap-search-clear').style.display = 'none';
        kumapCurrentCat = 'all';
        document.querySelectorAll('.kumap-cat').forEach(function(b) { b.classList.remove('active'); });
        var allBtn = document.querySelector('.kumap-cat[data-cat="all"]');
        if (allBtn) allBtn.classList.add('active');

        if (kumapApiAvailable) {
            kumapMarkers.forEach(function(m) { m.setMap(kumapMap); });
        }

        renderPlaceList();
    }

    // ============================================================
    // RENDER PLACE LIST
    // ============================================================
    function _getFilteredBuildings() {
        var q = '';
        var searchInput = document.getElementById('kumap-search-input');
        if (searchInput) q = (searchInput.value || '').toLowerCase().trim();
        var results = [];

        KU_BUILDINGS.forEach(function(b, idx) {
            if (kumapCurrentCat !== 'all' && b.cat !== kumapCurrentCat) return;
            if (q && (b.name + ' ' + b.nameKr + ' ' + b.desc + ' ' + (b.num||'')).toLowerCase().indexOf(q) === -1) return;
            results.push({ building: b, idx: idx });
        });

        return results;
    }

    function renderPlaceList() {
        var filtered = _getFilteredBuildings();
        var container = document.getElementById('kumap-place-list');
        var countEl = document.getElementById('kumap-count');

        if (!container) return;

        if (countEl) {
            countEl.textContent = filtered.length + ' place' + (filtered.length !== 1 ? 's' : '') + ' found';
        }

        if (filtered.length === 0) {
            container.innerHTML = '<div class="kumap-no-results">' +
                '<svg viewBox="0 0 24 24" width="32" height="32"><path fill="currentColor" d="M15.5 14h-.79l-.28-.27A6.47 6.47 0 0016 9.5 6.5 6.5 0 109.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z"/></svg>' +
                '<div>No places found</div></div>';
            return;
        }

        var html = '';
        filtered.forEach(function(item) {
            var b = item.building;
            var idx = item.idx;
            var isSelected = idx === kumapSelectedIdx;
            var color = KU_CAT_COLORS[b.cat] || '#666';
            var catLabel = KU_CAT_LABELS[b.cat] || b.cat;

            html += '<div class="kumap-place-card' + (isSelected ? ' selected' : '') + '" onclick="kumapSelectPlace(' + idx + ')" data-idx="' + idx + '">';

            html += '<div class="kumap-pc-dot" style="background:' + color + ';"></div>';

            html += '<div class="kumap-pc-body">';
            html += '<div class="kumap-pc-name">' + b.name.split('(')[0].trim() + (b.num ? '(' + b.num + ')' : '') + '</div>';
            html += '<div class="kumap-pc-namekr">' + b.nameKr + (b.num ? '(' + b.num + ')' : '') + '</div>';
            html += '<div class="kumap-pc-desc">' + b.desc + '</div>';
            html += '<div class="kumap-pc-meta">';
            html += '<span class="kumap-pc-badge" style="background:' + color + ';">' + catLabel + '</span>';
            if (b.walkTime && b.walkTime !== '-') {
                html += '<span class="kumap-pc-walk">' + b.walkTime + '</span>';
            }
            if (kumapMyPos) {
                var dist = _calcDistance(kumapMyPos.lat, kumapMyPos.lng, b.lat, b.lng);
                html += '<span class="kumap-pc-walk">' + dist + ' from you</span>';
            }
            html += '</div>';
            html += '</div>';
            html += '</div>';

            if (isSelected) {
                html += '<div class="kumap-place-detail">';

                // Directions / How to get there
                if (b.directions) {
                    html += '<div class="kumap-pd-directions">' +
                        '<div class="kumap-pd-dir-title"> How to get there</div>' +
                        '<div class="kumap-pd-dir-text">' + b.directions + '</div>' +
                        '</div>';
                }

                html += '<div class="kumap-pd-actions">';

                var navUrl;
                if (kumapMyPos) {
                    navUrl = 'https://map.kakao.com/link/from/My Location,' + kumapMyPos.lat + ',' + kumapMyPos.lng + '/to/' + encodeURIComponent(b.nameKr) + ',' + b.lat + ',' + b.lng;
                } else {
                    navUrl = 'https://map.kakao.com/link/to/' + encodeURIComponent(b.nameKr) + ',' + b.lat + ',' + b.lng;
                }
                html += '<a href="' + navUrl + '" target="_blank" class="kumap-pd-btn primary" style="text-decoration:none;">Directions</a>';

                var mapUrl = b.kakao || ('https://map.kakao.com/link/map/' + encodeURIComponent(b.nameKr) + ',' + b.lat + ',' + b.lng);
                html += '<a href="' + mapUrl + '" target="_blank" class="kumap-pd-btn secondary" style="text-decoration:none;">Kakao Map</a>';

                html += '<button class="kumap-pd-btn muted" onclick="event.stopPropagation();kumapOpenEdit(' + idx + ')">Edit</button>';

                html += '</div>';
                html += '</div>';
            }
        });

        container.innerHTML = html;
    }

    // ============================================================
    // GEOLOCATION
    // ============================================================
    function goToMyLocation() {
        if (!navigator.geolocation) {
            alert('Geolocation is not supported by your browser');
            return;
        }
        var btn = document.querySelector('.kumap-myloc-btn');
        if (btn) btn.classList.add('active');

        navigator.geolocation.getCurrentPosition(function(pos) {
            kumapMyPos = { lat: pos.coords.latitude, lng: pos.coords.longitude };

            if (kumapMap && kumapApiAvailable) {
                var myLatLng = new kakao.maps.LatLng(kumapMyPos.lat, kumapMyPos.lng);

                if (kumapMyMarker) kumapMyMarker.setMap(null);

                var dotSvg = '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><circle cx="10" cy="10" r="8" fill="#4285F4" stroke="#fff" stroke-width="3"/></svg>';
                var dotImg = new kakao.maps.MarkerImage(
                    'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(dotSvg),
                    new kakao.maps.Size(20, 20),
                    { offset: new kakao.maps.Point(10, 10) }
                );

                kumapMyMarker = new kakao.maps.Marker({
                    map: kumapMap,
                    position: myLatLng,
                    image: dotImg,
                    title: 'My Location'
                });

                kumapMap.panTo(myLatLng);
            }

            renderPlaceList();
            if (btn) setTimeout(function() { btn.classList.remove('active'); }, 1500);
        }, function(err) {
            if (btn) btn.classList.remove('active');
            alert('Could not get your location: ' + err.message);
        }, { enableHighAccuracy: true, timeout: 10000 });
    }

    // ============================================================
    // DISTANCE
    // ============================================================
    function _calcDistance(lat1, lng1, lat2, lng2) {
        var R = 6371000;
        var dLat = (lat2 - lat1) * Math.PI / 180;
        var dLng = (lng2 - lng1) * Math.PI / 180;
        var a = Math.sin(dLat/2) * Math.sin(dLat/2) +
            Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
            Math.sin(dLng/2) * Math.sin(dLng/2);
        var c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
        var d = R * c;
        if (d < 1000) return Math.round(d) + 'm';
        return (d/1000).toFixed(1) + 'km';
    }

    // ============================================================
    // EDIT MODAL
    // ============================================================
    function _escAttr(s) {
        return s ? s.replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;') : '';
    }

    function openEditModal(idx) {
        var b = KU_BUILDINGS[idx];
        var m = document.getElementById('kumap-edit-modal');

        m.innerHTML = '<div class="modal-overlay" onclick="kumapCloseEdit()"></div>' +
            '<div class="modal-content" style="max-width:500px;max-height:85vh;overflow-y:auto;" onclick="event.stopPropagation()">' +
            '<div class="modal-header"><h3 class="modal-title">Edit: ' + b.name.split('(')[0].trim() + '</h3>' +
            '<button class="modal-close" onclick="kumapCloseEdit()">&times;</button></div>' +
            '<div class="modal-body" style="padding:var(--space-md);">' +
            '<form id="kumap-edit-form" onsubmit="kumapSaveBuilding(event,' + idx + ')">' +
            '<div style="margin-bottom:10px;"><label style="font-size:12px;font-weight:700;color:var(--text-muted);display:block;margin-bottom:4px;">Name (English)</label>' +
            '<input name="name" value="' + _escAttr(b.name) + '" style="width:100%;box-sizing:border-box;padding:8px;border:1px solid var(--border-color);border-radius:var(--radius-sm);font-size:13px;background:var(--bg-card);color:var(--text-primary);font-family:var(--font-family);"></div>' +
            '<div style="margin-bottom:10px;"><label style="font-size:12px;font-weight:700;color:var(--text-muted);display:block;margin-bottom:4px;">Name (Korean)</label>' +
            '<input name="nameKr" value="' + _escAttr(b.nameKr) + '" style="width:100%;box-sizing:border-box;padding:8px;border:1px solid var(--border-color);border-radius:var(--radius-sm);font-size:13px;background:var(--bg-card);color:var(--text-primary);font-family:var(--font-family);"></div>' +
            '<div style="margin-bottom:10px;"><label style="font-size:12px;font-weight:700;color:var(--text-muted);display:block;margin-bottom:4px;">Description</label>' +
            '<textarea name="desc" rows="4" style="width:100%;box-sizing:border-box;padding:8px;border:1px solid var(--border-color);border-radius:var(--radius-sm);font-size:13px;background:var(--bg-card);color:var(--text-primary);resize:vertical;font-family:var(--font-family);">' + (b.desc || '') + '</textarea></div>' +
            '<div style="margin-bottom:10px;"><label style="font-size:12px;font-weight:700;color:var(--text-muted);display:block;margin-bottom:4px;">Walk Time</label>' +
            '<input name="walkTime" value="' + _escAttr(b.walkTime) + '" style="width:100%;box-sizing:border-box;padding:8px;border:1px solid var(--border-color);border-radius:var(--radius-sm);font-size:13px;background:var(--bg-card);color:var(--text-primary);font-family:var(--font-family);"></div>' +
            '<div style="margin-bottom:10px;"><label style="font-size:12px;font-weight:700;color:var(--text-muted);display:block;margin-bottom:4px;">Directions (How to get there)</label>' +
            '<textarea name="directions" rows="3" style="width:100%;box-sizing:border-box;padding:8px;border:1px solid var(--border-color);border-radius:var(--radius-sm);font-size:13px;background:var(--bg-card);color:var(--text-primary);resize:vertical;font-family:var(--font-family);">' + (b.directions || '') + '</textarea></div>' +
            '<button type="submit" class="btn btn-primary" style="width:100%;padding:10px;font-size:14px;font-weight:600;">Save</button>' +
            '</form></div></div>';

        m.style.display = 'flex';
        document.body.style.overflow = 'hidden';
    }

    function closeEditModal() {
        var m = document.getElementById('kumap-edit-modal');
        m.style.display = 'none';
        m.innerHTML = '';
        document.body.style.overflow = '';
    }

    async function saveBuilding(e, idx) {
        e.preventDefault();
        var f = e.target;
        var b = KU_BUILDINGS[idx];
        b.name = f.name.value;
        b.nameKr = f.nameKr.value;
        b.desc = f.desc.value;
        b.walkTime = f.walkTime.value;
        b.directions = f.directions.value;

        try {
            var res = await fetch('/api/admin/kumap-building', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({idx: idx, building: b})
            });
            if (res.ok) {
                closeEditModal();
                renderPlaceList();
                alert('Saved successfully!');
            } else {
                var err = await res.json();
                alert(err.error || 'Save failed');
            }
        } catch(ex) { alert('Error: ' + ex.message); }
    }

    // ============================================================
    // TAB ACTIVATION INIT
    // ============================================================
    function tryInit() {
        if (kumapInitSuccess) {
            if (kumapMap) {
                setTimeout(function() { kumapMap.relayout(); }, 200);
            }
            return;
        }

        // If SDK previously failed, re-check in case user enabled it and refreshed
        if (kumapSdkFailed) {
            // Re-check: maybe the SDK loaded in the meantime
            if (typeof kakao !== 'undefined' && kakao.maps) {
                kumapSdkFailed = false;
                kumapSdkReady = true;
            } else {
                // Still failed — just render list
                renderPlaceList();
                return;
            }
        }

        setTimeout(initKumap, 300);
    }

    function setupListeners() {
        var pane = document.getElementById('tab-kumap');
        console.log('[KUMAP] setupListeners, pane found:', !!pane, 'active:', pane ? pane.classList.contains('active') : 'N/A');

        // Check if tab already visible
        if (pane && pane.classList.contains('active')) {
            console.log('[KUMAP] Tab already active, calling tryInit');
            tryInit();
        }

        // Listen for tab switch clicks
        document.querySelectorAll('.tab-btn').forEach(function(btn) {
            btn.addEventListener('click', function() {
                if (btn.dataset.tab === 'kumap') {
                    console.log('[KUMAP] Tab button clicked');
                    setTimeout(tryInit, 150);
                }
            });
        });

        // MutationObserver as fallback for programmatic tab changes
        if (typeof MutationObserver !== 'undefined' && pane) {
            var obs = new MutationObserver(function() {
                if (pane.classList.contains('active')) {
                    console.log('[KUMAP] MutationObserver: tab became active');
                    setTimeout(tryInit, 150);
                }
            });
            obs.observe(pane, { attributes: true, attributeFilter: ['class'] });
        }
    }

    // Render the place list immediately (even before map loads)
    function renderInitialList() {
        var container = document.getElementById('kumap-place-list');
        if (container && container.innerHTML.trim() === '') {
            renderPlaceList();
        }
    }

    // Wait for DOM ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function() {
            console.log('[KUMAP] DOMContentLoaded fired');
            renderInitialList();
            setupListeners();
        });
    } else {
        console.log('[KUMAP] DOM already ready');
        renderInitialList();
        setupListeners();
    }

})();
