/**
 * KUBA 47기 캘린더 - Service Worker
 * PWA 오프라인 캐싱 및 앱 성능 최적화
 */

const CACHE_NAME = 'kuba-v4.8-no-autoreload';
const STATIC_CACHE = 'kuba-static-v4.8-no-autoreload';
const API_CACHE = 'kuba-api-v1';
const IMAGE_CACHE = 'kuba-images-v1';

// 정적 파일 (항상 캐시)
const STATIC_ASSETS = [
  '/',
  '/static/css/main.css',
  '/static/js/api.js',
  '/static/js/app.js',
  '/static/js/calendar.js',
  '/static/manifest.json',
  '/static/offline.html',
  '/static/images/branding/kuba47-banner-light.png',
  '/static/images/branding/kuba47-banner-dark.png',
  '/static/icons/icon-192x192-v3.png',
  '/static/icons/icon-512x512-v3.png',
  'https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css'
];

// API 캐시 대상 (네트워크 우선, 실패 시 캐시)
const CACHEABLE_API_PATTERNS = [
  /\/api\/calendar\//,
  /\/api\/notices\//,
  /\/api\/score\/my/,
  /\/api\/kuba-schedules\//,
  /\/api\/activity-recommend\/data/,
  /\/api\/admin\/staff-list/,
  /\/api\/community\/members/,
  /\/api\/buddy-matching\//,
  /\/api\/profile\//
];

// 캐시하지 않을 패턴
const NO_CACHE_PATTERNS = [
  /\/auth\//,
  /\/login/,
  /\/api\/admin\/(?!staff)/
];

/**
 * Install: 정적 파일 프리캐시
 */
self.addEventListener('install', (event) => {
  console.log('[SW] Installing KUBA PWA Service Worker...');
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then((cache) => {
        console.log('[SW] Caching static assets');
        return cache.addAll(STATIC_ASSETS.map(url => {
          return new Request(url, { cache: 'reload' });
        })).catch(err => {
          console.warn('[SW] Some static assets failed to cache:', err);
          // 일부 실패해도 설치 진행
          return cache.addAll([
            '/',
            '/static/css/main.css',
            '/static/js/api.js',
            '/static/js/app.js',
            '/static/js/calendar.js',
              '/static/offline.html'
          ]);
        });
      })
      .then(() => self.skipWaiting())
  );
});

/**
 * Activate: 이전 캐시 삭제
 */
self.addEventListener('activate', (event) => {
  console.log('[SW] Activating...');
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((name) => {
          if (name !== STATIC_CACHE && name !== API_CACHE && name !== IMAGE_CACHE) {
            console.log('[SW] Deleting old cache:', name);
            return caches.delete(name);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

/**
 * Fetch: 전략 기반 캐싱
 */
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  
  // POST/PUT/DELETE는 캐시하지 않음
  if (event.request.method !== 'GET') {
    return;
  }
  
  // 캐시 제외 패턴
  if (NO_CACHE_PATTERNS.some(p => p.test(url.pathname))) {
    return;
  }
  
  // 앱 코드(JS/CSS) → Network First: 배포한 수정이 캐시에 가려지지 않도록 한다.
  if (url.pathname.startsWith('/static/') && /\.(js|css)$/.test(url.pathname)) {
    event.respondWith(networkFirst(event.request, STATIC_CACHE));
    return;
  }

  // 그 밖의 정적 파일 → Cache First
  if (url.pathname.startsWith('/static/') || 
      url.hostname === 'cdn.jsdelivr.net') {
    event.respondWith(cacheFirst(event.request, STATIC_CACHE));
    return;
  }
  
  // 이미지/업로드 → Cache First
  if (url.pathname.startsWith('/uploads/') || 
      url.pathname.match(/\.(png|jpg|jpeg|gif|svg|webp|ico)$/)) {
    event.respondWith(cacheFirst(event.request, IMAGE_CACHE));
    return;
  }
  
  // API 요청 → Network First (실패 시 캐시)
  if (CACHEABLE_API_PATTERNS.some(p => p.test(url.pathname))) {
    event.respondWith(networkFirst(event.request, API_CACHE));
    return;
  }
  
  // 메인 페이지 → Network First
  if (url.pathname === '/' || url.pathname === '') {
    event.respondWith(networkFirst(event.request, STATIC_CACHE));
    return;
  }
  
  // 그 외 → 네트워크 우선
  event.respondWith(
    fetch(event.request).catch(() => {
      return caches.match(event.request);
    })
  );
});

/**
 * Cache First 전략: 캐시에 있으면 캐시, 없으면 네트워크
 */
async function cacheFirst(request, cacheName) {
  const cached = await caches.match(request);
  if (cached) return cached;
  
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(cacheName);
      cache.put(request, response.clone());
    }
    return response;
  } catch (err) {
    // 오프라인이고 캐시도 없으면 오프라인 페이지
    if (request.destination === 'document') {
      return caches.match('/static/offline.html');
    }
    throw err;
  }
}

/**
 * Network First 전략: 네트워크 먼저, 실패 시 캐시
 */
async function networkFirst(request, cacheName) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(cacheName);
      cache.put(request, response.clone());
    }
    return response;
  } catch (err) {
    const cached = await caches.match(request);
    if (cached) return cached;
    
    // HTML 요청이면 오프라인 페이지
    if (request.destination === 'document' || request.headers.get('accept')?.includes('text/html')) {
      return caches.match('/static/offline.html');
    }
    
    // API 요청이면 오프라인 JSON 응답
    if (request.url.includes('/api/')) {
      return new Response(
        JSON.stringify({ error: 'offline', message: '오프라인 상태입니다. 인터넷 연결을 확인해주세요.' }),
        { headers: { 'Content-Type': 'application/json' }, status: 503 }
      );
    }
    
    throw err;
  }
}

/**
 * 푸시 알림 수신
 */
self.addEventListener('push', (event) => {
  let data = { title: 'KUBA', body: '새로운 알림이 있습니다.' };
  
  if (event.data) {
    try {
      data = event.data.json();
    } catch (e) {
      data.body = event.data.text();
    }
  }
  
  event.waitUntil(
    self.registration.showNotification(data.title || 'KUBA', {
      body: data.body || '',
      icon: '/static/icons/icon-192x192.png',
      badge: '/static/icons/icon-72x72.png',
      vibrate: [200, 100, 200],
      tag: data.tag || 'kuba-notification',
      data: { url: data.url || '/' },
      actions: data.actions || []
    })
  );
});

/**
 * 알림 클릭 처리
 */
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  
  const url = event.notification.data?.url || '/';
  
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then((windowClients) => {
        for (const client of windowClients) {
          if (client.url.includes(self.location.origin) && 'focus' in client) {
            client.navigate(url);
            return client.focus();
          }
        }
        return clients.openWindow(url);
      })
  );
});

/**
 * Background Sync (활동 인증 오프라인 제출용)
 */
self.addEventListener('sync', (event) => {
  if (event.tag === 'sync-activities') {
    event.waitUntil(syncPendingActivities());
  }
});

async function syncPendingActivities() {
  // IndexedDB에서 대기 중인 활동 가져오기
  // (향후 오프라인 활동 인증 기능 확장 시 사용)
  console.log('[SW] Background sync: activities');
}

/**
 * 메시지 핸들러 (캐시 업데이트 등)
 */
self.addEventListener('message', (event) => {
  if (event.data === 'skipWaiting') {
    self.skipWaiting();
  }
  
  if (event.data === 'clearCache') {
    caches.keys().then(names => {
      names.forEach(name => caches.delete(name));
    });
  }
  
  if (event.data?.type === 'CACHE_URLS') {
    const urls = event.data.urls || [];
    caches.open(STATIC_CACHE).then(cache => {
      cache.addAll(urls);
    });
  }
});

/**
 * 푸시 알림 수신
 */
self.addEventListener('push', (event) => {
  console.log('[SW] Push received');
  
  let data = {
    title: 'KUBA 알림',
    body: '새로운 알림이 있습니다.',
    url: '/',
    icon: '/static/icons/icon-192x192-v3.png',
    badge: '/static/icons/icon-72x72-v3.png'
  };
  
  try {
    if (event.data) {
      data = Object.assign(data, event.data.json());
    }
  } catch (e) {
    console.warn('[SW] Push data parse error:', e);
  }
  
  const options = {
    body: data.body,
    icon: data.icon || '/static/icons/icon-192x192-v3.png',
    badge: data.badge || '/static/icons/icon-72x72-v3.png',
    vibrate: [200, 100, 200],
    data: { url: data.url || '/' },
    actions: [
      { action: 'open', title: '열기' },
      { action: 'close', title: '닫기' }
    ],
    tag: 'kuba-notification',
    renotify: true
  };
  
  event.waitUntil(
    self.registration.showNotification(data.title, options)
  );
});

/**
 * 알림 클릭 핸들러
 */
self.addEventListener('notificationclick', (event) => {
  console.log('[SW] Notification clicked');
  event.notification.close();
  
  if (event.action === 'close') return;
  
  const url = event.notification.data?.url || '/';
  
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then((windowClients) => {
        // 이미 열린 탭이 있으면 포커스
        for (const client of windowClients) {
          if (client.url.includes(self.location.origin) && 'focus' in client) {
            client.focus();
            client.navigate(url);
            return;
          }
        }
        // 없으면 새 탭
        if (clients.openWindow) {
          return clients.openWindow(url);
        }
      })
  );
});
