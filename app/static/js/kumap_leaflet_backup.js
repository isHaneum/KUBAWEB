// ============================================================
// KUMAP - Interactive Campus Map Logic (Leaflet + OSM)
// ============================================================

(function() {
    'use strict';

    // -- State --
    var kumapMap = null;
    var kumapMarkers = [];
    var kumapPopup = null;
    var kumapMyMarker = null;
    var kumapMyPos = null;
    var kumapSelectedIdx = -1;
    var kumapCurrentCat = 'all';
    var kumapSearchTimeout = null;
    var kumapInitSuccess = false;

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
    function createMarkerSvg(color) {
        return '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="40" viewBox="0 0 28 40">' +
            '<path d="M14 0C6.27 0 0 6.27 0 14c0 10.5 14 26 14 26s14-15.5 14-26C28 6.27 21.73 0 14 0z" fill="' + color + '" stroke="#fff" stroke-width="2"/>' +
            '<circle cx="14" cy="14" r="5.5" fill="white" opacity="0.9"/></svg>';
    }

    // ============================================================
    // INITIALIZE
    // ============================================================
    function initKumap() {
        if (kumapInitSuccess) return;

        var container = document.getElementById('kumap-map');
        if (!container) return;

        if (container.offsetWidth === 0 || container.offsetHeight === 0) {
            return;
        }

        if (typeof L === 'undefined') {
            _showFallback('Map library not loaded.');
            return;
        }

        try {
            _hideFallback();
            kumapInitSuccess = true;

            kumapMap = L.map('kumap-map', {
                center: [KU_CENTER.lat, KU_CENTER.lng],
                zoom: 15,
                zoomControl: true
            });

            L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', {
                attribution: '\u00a9 <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> \u00a9 <a href="https://carto.com/">CARTO</a>',
                subdomains: 'abcd',
                maxZoom: 20
            }).addTo(kumapMap);

            _createAllMarkers();

            kumapMap.on('click', function() {
                deselectPlace();
            });

            renderPlaceList();
        } catch(e) {
            console.error('[KUMAP] Map creation failed:', e);
            kumapInitSuccess = false;
            _showFallback('Map initialization error.');
        }
    }

    function _showFallback(msg) {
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

    // ============================================================
    // MARKERS
    // ============================================================
    function _createAllMarkers() {
        KU_BUILDINGS.forEach(function(b, idx) {
            if (!b.lat || !b.lng) return;

            var color = KU_CAT_COLORS[b.cat] || '#666';
            var icon = L.divIcon({
                html: createMarkerSvg(color),
                className: 'kumap-leaflet-marker',
                iconSize: [28, 40],
                iconAnchor: [14, 40],
                popupAnchor: [0, -42]
            });

            var marker = L.marker([b.lat, b.lng], {
                icon: icon,
                title: b.name
            }).addTo(kumapMap);

            marker._kuIdx = idx;
            marker._kuCat = b.cat;
            marker._kuVisible = true;

            marker.on('click', function(e) {
                L.DomEvent.stopPropagation(e);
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

        if (kumapPopup) {
            kumapMap.removeLayer(kumapPopup);
            kumapPopup = null;
        }

        if (kumapMap) {
            kumapMap.setView([b.lat, b.lng], 16, { animate: true });

            var content = '<div style="padding:5px 12px;background:var(--primary,#8B2635);color:#fff;border-radius:8px;font-size:12px;font-weight:700;white-space:nowrap;box-shadow:0 2px 10px rgba(0,0,0,0.25);pointer-events:none;">' +
                b.name.split('(')[0].trim() + '</div>';

            kumapPopup = L.popup({
                closeButton: false,
                className: 'kumap-name-popup',
                offset: [0, -42],
                autoPan: false
            })
            .setLatLng([b.lat, b.lng])
            .setContent(content)
            .openOn(kumapMap);
        }

        renderPlaceList();

        setTimeout(function() {
            var card = document.querySelector('.kumap-place-card.selected');
            if (card) card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }, 50);
    }

    function deselectPlace() {
        kumapSelectedIdx = -1;
        if (kumapPopup) {
            kumapMap.removeLayer(kumapPopup);
            kumapPopup = null;
        }
        renderPlaceList();
    }

    // ============================================================
    // FILTER
    // ============================================================
    function filterCat(cat, btn) {
        kumapCurrentCat = cat;

        document.querySelectorAll('.kumap-cat').forEach(function(b) { b.classList.remove('active'); });
        if (btn) btn.classList.add('active');

        if (kumapMap) {
            kumapMarkers.forEach(function(m) {
                var show = (cat === 'all' || m._kuCat === cat);
                if (show && !m._kuVisible) {
                    m.addTo(kumapMap);
                    m._kuVisible = true;
                } else if (!show && m._kuVisible) {
                    kumapMap.removeLayer(m);
                    m._kuVisible = false;
                }
            });
        }

        if (kumapSelectedIdx >= 0 && cat !== 'all') {
            var b = KU_BUILDINGS[kumapSelectedIdx];
            if (b && b.cat !== cat) {
                kumapSelectedIdx = -1;
                if (kumapPopup) {
                    kumapMap.removeLayer(kumapPopup);
                    kumapPopup = null;
                }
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

        if (kumapMap) {
            kumapMarkers.forEach(function(m) {
                if (!m._kuVisible) {
                    m.addTo(kumapMap);
                    m._kuVisible = true;
                }
            });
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
            if (q && (b.name + ' ' + b.nameKr + ' ' + b.desc).toLowerCase().indexOf(q) === -1) return;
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
            html += '<div class="kumap-pc-name">' + b.name.split('(')[0].trim() + '</div>';
            html += '<div class="kumap-pc-namekr">' + b.nameKr + '</div>';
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
                if (b.directions) {
                    html += '<div class="kumap-pd-directions">' +
                        '<div class="kumap-pd-dir-title"> How to get there</div>' +
                        '<div class="kumap-pd-dir-text">' + b.directions + '</div></div>';
                }
                html += '<div class="kumap-pd-actions">';

                var navUrl;
                if (kumapMyPos) {
                    navUrl = 'https://www.google.com/maps/dir/?api=1&origin=' + kumapMyPos.lat + ',' + kumapMyPos.lng + '&destination=' + b.lat + ',' + b.lng + '&travelmode=walking';
                } else {
                    navUrl = 'https://www.google.com/maps/dir/?api=1&destination=' + b.lat + ',' + b.lng + '&travelmode=walking';
                }
                html += '<a href="' + navUrl + '" target="_blank" class="kumap-pd-btn primary" style="text-decoration:none;">Directions</a>';

                var mapUrl = 'https://www.google.com/maps/search/?api=1&query=' + b.lat + ',' + b.lng;
                html += '<a href="' + mapUrl + '" target="_blank" class="kumap-pd-btn secondary" style="text-decoration:none;">Google Maps</a>';

                if (b.kakao) {
                    html += '<a href="' + b.kakao + '" target="_blank" class="kumap-pd-btn secondary" style="text-decoration:none;background:#FEE500;color:#191919;">Kakao Map</a>';
                }

                html += '<button class="kumap-pd-btn muted" onclick="event.stopPropagation();kumapOpenEdit(' + idx + ')">Edit</button>';
                html += '</div></div>';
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

            if (kumapMap) {
                if (kumapMyMarker) kumapMap.removeLayer(kumapMyMarker);

                kumapMyMarker = L.circleMarker([kumapMyPos.lat, kumapMyPos.lng], {
                    radius: 8,
                    color: '#fff',
                    fillColor: '#4285F4',
                    fillOpacity: 1,
                    weight: 3
                }).addTo(kumapMap);

                kumapMap.panTo([kumapMyPos.lat, kumapMyPos.lng]);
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
                setTimeout(function() { kumapMap.invalidateSize(); }, 200);
            }
            return;
        }
        setTimeout(initKumap, 300);
    }

    function setupListeners() {
        var pane = document.getElementById('tab-kumap');

        if (pane && pane.classList.contains('active')) {
            tryInit();
        }

        document.querySelectorAll('.tab-btn').forEach(function(btn) {
            btn.addEventListener('click', function() {
                if (btn.dataset.tab === 'kumap') {
                    setTimeout(tryInit, 150);
                }
            });
        });

        if (typeof MutationObserver !== 'undefined' && pane) {
            var obs = new MutationObserver(function() {
                if (pane.classList.contains('active')) {
                    setTimeout(tryInit, 150);
                }
            });
            obs.observe(pane, { attributes: true, attributeFilter: ['class'] });
        }
    }

    function renderInitialList() {
        var container = document.getElementById('kumap-place-list');
        if (container && container.innerHTML.trim() === '') {
            renderPlaceList();
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function() {
            renderInitialList();
            setupListeners();
        });
    } else {
        renderInitialList();
        setupListeners();
    }

})();
