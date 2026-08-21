"""Gemini 검색 근거를 HOI의 공통 출처 형식으로 변환한다."""
from urllib.parse import urlparse


def _is_web_url(value: str) -> bool:
    try:
        parsed = urlparse(str(value or ""))
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def extract_grounding_sources(candidate: dict, limit: int = 6) -> list[dict]:
    """Gemini candidate의 groundingChunks에서 중복 없는 웹 출처를 추출한다."""
    metadata = candidate.get("groundingMetadata") or {}
    chunks = metadata.get("groundingChunks") or []
    sources = []
    seen = set()
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        web = chunk.get("web") or {}
        url = str(web.get("uri") or "").strip()
        if not _is_web_url(url) or url in seen:
            continue
        title = str(web.get("title") or "Web source").strip() or "Web source"
        sources.append({"label": title[:120], "url": url})
        seen.add(url)
        if len(sources) >= limit:
            break
    return sources


def extract_search_entry_point(candidate: dict) -> str:
    """Google Search 약관에 따라 표시할 검색 제안 HTML을 반환한다."""
    metadata = candidate.get("groundingMetadata") or {}
    entry_point = metadata.get("searchEntryPoint") or {}
    rendered = entry_point.get("renderedContent")
    if not isinstance(rendered, str):
        return ""
    return rendered[:50000]


def merge_sources(*groups: list[dict], limit: int = 6) -> list[dict]:
    """URL(없으면 label)을 기준으로 출처 목록을 합친다."""
    merged = []
    seen = set()
    for group in groups:
        for source in group or []:
            if not isinstance(source, dict):
                continue
            label = str(source.get("label") or "Source").strip()
            url = str(source.get("url") or "").strip()
            key = url or label
            if not key or key in seen:
                continue
            merged.append({"label": label[:120], "url": url})
            seen.add(key)
            if len(merged) >= limit:
                return merged
    return merged
