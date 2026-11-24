"""조·부장 전용 Group MT 진행 화면과 서버 자료 연결."""
from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from app.api.survey import _load_surveys, _require_survey_group, _can_manage
from app.auth.dependencies import User, get_current_user


router = APIRouter(tags=["group-mt"])
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".gif"}


def _platform_path(windows_path: str, wsl_path: str) -> Path:
    return Path(windows_path if os.name == "nt" else wsl_path)


GROUP_MT_HTML_PATH = Path(os.getenv("KUBA_GROUP_MT_HTML", "")) if os.getenv("KUBA_GROUP_MT_HTML") else _platform_path(
    r"C:\Users\gksdm\OneDrive\Desktop\유한음\고려대학교\4-2\groupMT (1)(1).html",
    "/mnt/c/Users/gksdm/OneDrive/Desktop/유한음/고려대학교/4-2/groupMT (1)(1).html",
)
GROUP_MT_IMAGE_DIR = Path(os.getenv("KUBA_GROUP_MT_IMAGE_DIR", "")) if os.getenv("KUBA_GROUP_MT_IMAGE_DIR") else _platform_path(
    r"C:\Users\gksdm\OneDrive\Desktop\인물퀴즈 사진모음",
    "/mnt/c/Users/gksdm/OneDrive/Desktop/인물퀴즈 사진모음",
)


def is_group_mt_operator(user: User | None) -> bool:
    return bool(user and not user.is_buddy and (user.is_leader or user.is_deputy))


def _denied_api(user: User | None) -> JSONResponse | None:
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다."})
    if not is_group_mt_operator(user):
        return JSONResponse(status_code=403, content={"error": "조장 또는 부장만 이용할 수 있습니다."})
    return None


GROUP_MT_BRIDGE = r"""
<script>
(function(){
  function gameById(id){ return typeof GAMES!=='undefined'&&Array.isArray(GAMES) ? GAMES.find(function(g){return g.id===id;}) : null; }
  function addServerTools(){
    var wrap=document.getElementById('ed-wrap');
    if(!wrap||document.getElementById('kuba-server-tools'))return;
    var box=document.createElement('div');box.className='ed-sec';box.id='kuba-server-tools';
    box.innerHTML='<div class="ed-sec-hdr"><span class="gt">KUBA 웹 연동</span><span class="gc">서버 자료를 한 번에 반영</span></div><div class="ed-sec-body" style="display:flex;gap:8px;flex-wrap:wrap">'+
      '<button class="ed-bulk-btn" onclick="kubaLoadSurvey()"><i class="fa-solid fa-chart-column"></i> 최신 앙케이트 결과 불러오기</button>'+
      '<button class="ed-bulk-btn" style="background:var(--blue)" onclick="kubaLoadPeople()"><i class="fa-solid fa-images"></i> 서버 인물사진 불러오기</button>'+
      '<span style="font-size:10px;color:#777;align-self:center">사진 파일명이 정답으로 사용됩니다.</span></div>';
    wrap.insertBefore(box,wrap.firstChild);
  }
  window.kubaLoadPeople=async function(){
    try{
      var r=await fetch('/api/group-mt/person-images',{cache:'no-store'}),d=await r.json();
      if(!r.ok)throw new Error(d.error||'사진 목록을 불러오지 못했습니다.');
      if(!d.images.length)throw new Error('서버 폴더에 사진이 없습니다.');
      if(!confirm(d.images.length+'장의 서버 사진으로 인물퀴즈를 교체할까요?'))return;
      var g=gameById('person');if(!g)throw new Error('인물퀴즈 게임을 찾을 수 없습니다.');
      g.qs=d.images.map(function(x){return {answer:x.answer,img:x.url};});
      await saveData();renderEditor();toast(d.images.length+'장 반영 완료');
    }catch(e){toast(e.message||'사진 불러오기 실패','err');}
  };
  window.kubaLoadSurvey=async function(){
    try{
      var r=await fetch('/api/group-mt/survey-results',{cache:'no-store'}),d=await r.json();
      if(!r.ok)throw new Error(d.error||'앙케이트 결과를 불러오지 못했습니다.');
      if(!d.questions.length)throw new Error('반영할 앙케이트 결과가 없습니다.');
      if(!confirm(d.group+' “'+d.title+'” 결과 '+d.questions.length+'개로 교체할까요?'))return;
      var g=gameById('ankete');if(!g)throw new Error('앙케이트 게임을 찾을 수 없습니다.');
      g.qs=d.questions;await saveData();renderEditor();toast(d.group+' 앙케이트 결과 반영 완료');
    }catch(e){toast(e.message||'앙케이트 불러오기 실패','err');}
  };
  if(typeof window.renderEditor==='function'){
    var original=window.renderEditor;
    window.renderEditor=function(){original.apply(this,arguments);addServerTools();};
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',addServerTools);else addServerTools();
})();
</script>
"""


@router.get("/group-mt", response_class=HTMLResponse)
async def group_mt_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?goto=group-mt", status_code=303)
    if not is_group_mt_operator(user):
        return HTMLResponse("<h2>조장 또는 부장만 이용할 수 있습니다.</h2>", status_code=403)
    if not GROUP_MT_HTML_PATH.is_file():
        return HTMLResponse("<h2>Group MT 원본 파일을 찾을 수 없습니다.</h2>", status_code=503)
    html = GROUP_MT_HTML_PATH.read_text(encoding="utf-8")
    if "</body>" in html:
        html = html.replace("</body>", GROUP_MT_BRIDGE + "</body>", 1)
    else:
        html += GROUP_MT_BRIDGE
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


def _person_images() -> list[Path]:
    if not GROUP_MT_IMAGE_DIR.is_dir():
        return []
    return sorted(
        (path for path in GROUP_MT_IMAGE_DIR.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda path: path.name.casefold(),
    )


@router.get("/api/group-mt/person-images")
async def group_mt_person_images(request: Request):
    user = get_current_user(request)
    denied = _denied_api(user)
    if denied:
        return denied
    images = [
        {
            "answer": path.stem,
            "filename": path.name,
            "url": f"/api/group-mt/person-images/{quote(path.name)}",
        }
        for path in _person_images()
    ]
    return {"count": len(images), "images": images}


@router.get("/api/group-mt/person-images/{filename}")
async def group_mt_person_image(filename: str, request: Request):
    user = get_current_user(request)
    denied = _denied_api(user)
    if denied:
        return denied
    if Path(filename).name != filename or Path(filename).suffix.lower() not in IMAGE_SUFFIXES:
        return JSONResponse(status_code=404, content={"error": "사진을 찾을 수 없습니다."})
    path = GROUP_MT_IMAGE_DIR / filename
    try:
        within_source = path.resolve().parent == GROUP_MT_IMAGE_DIR.resolve()
    except OSError:
        within_source = False
    if not within_source or not path.is_file():
        return JSONResponse(status_code=404, content={"error": "사진을 찾을 수 없습니다."})
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if path.suffix.lower() == ".jfif":
        media_type = "image/jpeg"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/api/group-mt/survey-results")
async def group_mt_survey_results(request: Request, group: str | None = None):
    user = get_current_user(request)
    denied = _denied_api(user)
    if denied:
        return denied
    scope_group = _require_survey_group(user, group)
    if not _can_manage(user, scope_group):
        return JSONResponse(status_code=403, content={"error": "본인 조의 조장 또는 부장만 결과를 불러올 수 있습니다."})
    surveys = [survey for survey in _load_surveys().get("surveys", []) if survey.get("group") == scope_group]
    if not surveys:
        return JSONResponse(status_code=404, content={"error": f"{scope_group} 앙케이트가 없습니다."})
    survey = surveys[-1]
    questions = []
    for question in survey.get("questions", []):
        scores: dict[str, int] = {}
        max_rank = int(question.get("max_rank", 3))
        for response in question.get("responses", []):
            for index, name in enumerate(response.get("ranked", [])):
                scores[name] = scores.get(name, 0) + max(max_rank - index, 1)
        ranking = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:4]
        if not ranking:
            continue
        questions.append({
            "q": question.get("text", ""),
            "o": [name for name, _score in ranking],
            "s": [score for _name, score in ranking],
            "a": 0,
            "sp": "",
            "targetRank": 1,
        })
    return {"group": scope_group, "id": survey.get("id"), "title": survey.get("title", "앙케이트"), "questions": questions}
