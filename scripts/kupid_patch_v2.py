# -*- coding: utf-8 -*-
import sys

HOT = chr(0x1F975)  # hot face emoji
LOCK = chr(0x1F512)
CHERRY = chr(0x1F338)
LETTER = chr(0x1F48C)
COUPLE = chr(0x1F491)
HEART = chr(0x1F497)
PARTY = chr(0x1F389)
FLOWER = chr(0x273F)
CAMERA = chr(0x1F4F7)

path = "/home/gksdm/kubaweb_fastapi/app/templates/components/kupid.html"
with open(path, "r", encoding="utf-8") as f:
    c = f.read()

n = 0

# === 1. MODAL CSS ===
MODAL_CSS = """
.kupid-modal-overlay{display:none;position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(61,44,53,0.5);backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px);z-index:10000;align-items:center;justify-content:center;padding:20px}
.kupid-modal-overlay.show{display:flex}
.kupid-modal{background:#fff;border-radius:24px;padding:28px 24px 20px;max-width:340px;width:100%;box-shadow:0 8px 40px rgba(214,51,132,0.18);text-align:center;animation:kupidModalIn .25s ease-out}
@keyframes kupidModalIn{from{transform:scale(0.85);opacity:0}to{transform:scale(1);opacity:1}}
.kupid-modal-icon{font-size:36px;margin-bottom:10px}
.kupid-modal-title{font-size:16px;font-weight:700;color:#3d2c35;margin-bottom:8px}
.kupid-modal-msg{font-size:13px;color:#6b5060;line-height:1.6;margin-bottom:18px;white-space:pre-line}
.kupid-modal-input{width:100%;padding:11px 14px;background:#fff5f7;border:1.5px solid rgba(219,112,147,0.25);border-radius:14px;color:#3d2c35;font-size:14px;box-sizing:border-box;margin-bottom:14px}
.kupid-modal-input:focus{outline:none;border-color:#ec4899}
.kupid-modal-btns{display:flex;gap:8px}
.kupid-modal-btn{flex:1;padding:12px;border:none;border-radius:14px;font-size:14px;font-weight:600;cursor:pointer;transition:all .15s}
.kupid-modal-btn-cancel{background:#f5eef1;color:#9e7a8b}
.kupid-modal-btn-ok{background:linear-gradient(135deg,#f472b6,#ec4899);color:#fff;box-shadow:0 2px 8px rgba(236,72,153,0.2)}
.kupid-modal-btn:active{transform:scale(0.96)}
.kupid-toggle{position:relative;width:48px;height:26px;display:inline-block}
.kupid-toggle input{display:none}
.kupid-toggle-slider{position:absolute;cursor:pointer;inset:0;background:#e8d5dc;border-radius:26px;transition:.25s}
.kupid-toggle-slider::before{content:'';position:absolute;width:20px;height:20px;left:3px;top:3px;background:#fff;border-radius:50%;transition:.25s;box-shadow:0 1px 3px rgba(0,0,0,0.15)}
.kupid-toggle input:checked+.kupid-toggle-slider{background:linear-gradient(135deg,#f472b6,#ec4899)}
.kupid-toggle input:checked+.kupid-toggle-slider::before{transform:translateX(22px)}
"""
c = c.replace('</style>', MODAL_CSS + '</style>', 1)
n += 1; print(f"{n}) Modal CSS")

# === 2. MODAL HTML ===
mhtml = '\n  <div class="kupid-modal-overlay" id="kupid-modal"><div class="kupid-modal">'
mhtml += '<div class="kupid-modal-icon" id="kupid-modal-icon"></div>'
mhtml += '<div class="kupid-modal-title" id="kupid-modal-title"></div>'
mhtml += '<div class="kupid-modal-msg" id="kupid-modal-msg"></div>'
mhtml += '<input class="kupid-modal-input" id="kupid-modal-input" style="display:none">'
mhtml += '<div class="kupid-modal-btns" id="kupid-modal-btns"></div>'
mhtml += '</div></div>'
old_close = '<div class="kupid-body" id="kupid-content"></div>\n</div>'
c = c.replace(old_close, old_close + mhtml, 1)
n += 1; print(f"{n}) Modal HTML")

# === 3. MODAL JS ===
mjs = "\n// --- custom modal ---\n"
mjs += "var _modalResolve=null;\n"
mjs += "function kModal(opts){\n"
mjs += "  return new Promise(function(resolve){\n"
mjs += "    _modalResolve=resolve;\n"
mjs += "    var m=kEl('kupid-modal');\n"
mjs += "    kEl('kupid-modal-icon').textContent=opts.icon||'';\n"
mjs += "    kEl('kupid-modal-title').textContent=opts.title||'';\n"
mjs += "    kEl('kupid-modal-msg').textContent=opts.msg||'';\n"
mjs += "    var inp=kEl('kupid-modal-input');\n"
mjs += "    if(opts.input){inp.style.display='block';inp.value=opts.inputDefault||'';inp.placeholder=opts.inputPlaceholder||'';}\n"
mjs += "    else{inp.style.display='none';}\n"
mjs += "    var btns=kEl('kupid-modal-btns');\n"
mjs += "    btns.innerHTML='';\n"
mjs += "    if(opts.cancel){\n"
mjs += "      var cb=document.createElement('button');\n"
mjs += "      cb.className='kupid-modal-btn kupid-modal-btn-cancel';\n"
mjs += "      cb.textContent=opts.cancel;\n"
mjs += "      cb.addEventListener('click',function(){m.classList.remove('show');resolve(null);});\n"
mjs += "      btns.appendChild(cb);\n"
mjs += "    }\n"
mjs += "    var ob=document.createElement('button');\n"
mjs += "    ob.className='kupid-modal-btn kupid-modal-btn-ok';\n"
mjs += f"    ob.textContent=opts.ok||'\ud655\uc778';\n"
mjs += "    ob.addEventListener('click',function(){m.classList.remove('show');resolve(opts.input?inp.value:true);});\n"
mjs += "    btns.appendChild(ob);\n"
mjs += "    m.classList.add('show');\n"
mjs += "    if(opts.input)setTimeout(function(){inp.focus();},100);\n"
mjs += "  });\n"
mjs += "}\n"
mjs += f"function kAlert(msg,title){{return kModal({{icon:'{HOT}',title:title||'',msg:msg,ok:'\ud655\uc778'}});}}\n"
mjs += f"function kConfirm(msg,title){{return kModal({{icon:'{HOT}',title:title||'',msg:msg,ok:'\ud655\uc778',cancel:'\ucde8\uc18c'}});}}\n"
mjs += f"function kPrompt(msg,title,def){{return kModal({{icon:'{HOT}',title:title||'',msg:msg,ok:'\ud655\uc778',cancel:'\ucde8\uc18c',input:true,inputDefault:def||'',inputPlaceholder:msg}});}}\n"

kset = "function kSet(id, html){ var e=kEl(id); if(e) e.innerHTML=html; }\n"
c = c.replace(kset, kset + mjs, 1)
n += 1; print(f"{n}) Modal JS")

# === 4. ACTIVE STATE ===
c = c.replace(
    "kupidState.unread=d.unread_likes;\n    kEl('kupid-heart-count')",
    "kupidState.unread=d.unread_likes;\n    kupidState.active=d.active!==false;\n    kEl('kupid-heart-count')",
    1
)
n += 1; print(f"{n}) Active state")

# === 5. EMOJIS ===
# Login icon
c = c.replace(f"'{LOCK}</div>'", f"'{HOT}</div>'")
# Terms button
c = c.replace(f"Agree & Start {CHERRY}", f"Agree & Start {HOT}")
# Complete button
c = c.replace(f"Complete {CHERRY}", f"Complete {HOT}")
# Banner
c = c.replace(f'"Is it wrong to seek romance in KUBA?" {CHERRY}', f'"Is it wrong to seek romance in KUBA?" {HOT}')
# Loading
c = c.replace(f"\ub85c\ub529 \uc911... {FLOWER}", "\ub85c\ub529 \uc911...")
# Card empty
c = c.replace(f"'{CHERRY}</div>'+'<p>'+", f"'{HOT}</div>'+'<p>'+")
# Received empty
c = c.replace(f"'{LETTER}</div>'", f"'{HOT}</div>'")
# Matches empty
c = c.replace(f"'{COUPLE}</div>'", f"'{HOT}</div>'")
# Card photo placeholders  
c = c.replace(f">{CHERRY}</div>'", f">{HOT}</div>'")
n += 1; print(f"{n}) Emojis")

# === 6. TAB LABELS ===
c = c.replace("\uc624\ub298\uc758 \uce74\ub4dc", "\uce74\ub4dc")
c = c.replace("\ubc1b\uc740 \ud638\uac10", "\ud638\uac10")
c = c.replace("{id:'guide',label:'\ud558\ud2b8',en:'Hearts'}", "{id:'mypage',label:'MY',en:'Profile'}")
n += 1; print(f"{n}) Tab labels")

# === 7. TAB ROUTER ===
c = c.replace("else if(kupidTab==='guide') kupidLoadGuide(el);", "else if(kupidTab==='mypage') kupidLoadMyPage(el);", 1)
n += 1; print(f"{n}) Tab router")

# === 8. REGISTRATION ALERTS ===
c = c.replace(
    "if(file.size>5*1024*1024){ alert('5MB \uc774\ud558\ub9cc \uac00\ub2a5 / Max 5MB'); return; }",
    "if(file.size>5*1024*1024){ kAlert('5MB \uc774\ud558\ub9cc \uac00\ub2a5 / Max 5MB'); return; }",
    1
)
c = c.replace(
    "if(!regPhotos[0]){ alert('\uba54\uc778 \uc0ac\uc9c4\uc744 \ub4f1\ub85d\ud574\uc8fc\uc138\uc694 / Please upload main photo'); return; }",
    "if(!regPhotos[0] && !kupidState._editMode){ kAlert('\uba54\uc778 \uc0ac\uc9c4\uc744 \ub4f1\ub85d\ud574\uc8fc\uc138\uc694 / Please upload main photo'); return; }",
    1
)
c = c.replace("alert('\ub2c9\ub124\uc784\uc744", "kAlert('\ub2c9\ub124\uc784\uc744", 1)
c = c.replace("alert('\uc131\ubcc4\uc744", "kAlert('\uc131\ubcc4\uc744", 1)
c = c.replace("alert('\uc18c\uc18d \uc870\ub97c", "kAlert('\uc18c\uc18d \uc870\ub97c", 1)
c = c.replace("    alert('\uce74\uce74\uc624\ud1a1", "    kAlert('\uce74\uce74\uc624\ud1a1", 1)
n += 1; print(f"{n}) Reg alerts")

# === 9. LIKE BUTTON ===
OLD_LIKE = "    kEl('kupid-like-btn').addEventListener('click', function(){\n"
OLD_LIKE += "      var msg=prompt('\uba54\uc2dc\uc9c0\ub97c \ub0a8\uaca8\ubcf4\uc138\uc694 (\uc120\ud0dd)\\nLeave a message (optional):','')||'';\n"
OLD_LIKE += "      fetch('/api/kupid/like',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({to_name:c.id,message:msg})})\n"
OLD_LIKE += "      .then(function(r){return r.json().then(function(d){return{ok:r.ok,data:d}})})\n"
OLD_LIKE += "      .then(function(res){\n"
OLD_LIKE += f"        if(!res.ok){{alert(res.data.detail||'Error');return;}}\n"
OLD_LIKE += "        kupidState.hearts=res.data.hearts;\n"
OLD_LIKE += "        kEl('kupid-heart-count').textContent=res.data.hearts;\n"
OLD_LIKE += f"        alert('\ud638\uac10\uc744 \ubcf4\ub0c8\uc2b5\ub2c8\ub2e4! {HEART}\\nLike sent!');\n"
OLD_LIKE += "        kupidLoadTab();\n"
OLD_LIKE += "      }).catch(function(){alert('\uc2e4\ud328 / Failed');});\n"
OLD_LIKE += "    });"

NEW_LIKE = "    kEl('kupid-like-btn').addEventListener('click', function(){\n"
NEW_LIKE += f"      kPrompt('\uba54\uc2dc\uc9c0\ub97c \ub0a8\uaca8\ubcf4\uc138\uc694 (\uc120\ud0dd)','\ud638\uac10 \ubcf4\ub0b4\uae30 {HOT}').then(function(msg){{\n"
NEW_LIKE += "        if(msg===null) return;\n"
NEW_LIKE += "        fetch('/api/kupid/like',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({to_name:c.id,message:msg||''})})\n"
NEW_LIKE += "        .then(function(r){return r.json().then(function(d){return{ok:r.ok,data:d}})})\n"
NEW_LIKE += "        .then(function(res){\n"
NEW_LIKE += "          if(!res.ok){kAlert(res.data.detail||'Error');return;}\n"
NEW_LIKE += "          kupidState.hearts=res.data.hearts;\n"
NEW_LIKE += "          kEl('kupid-heart-count').textContent=res.data.hearts;\n"
NEW_LIKE += f"          kAlert('\ud638\uac10\uc744 \ubcf4\ub0c8\uc2b5\ub2c8\ub2e4!','\uc131\uacf5 {HOT}').then(function(){{ kupidLoadTab(); }});\n"
NEW_LIKE += "        }).catch(function(){kAlert('\uc2e4\ud328 / Failed');});\n"
NEW_LIKE += "      });\n"
NEW_LIKE += "    });"

c = c.replace(OLD_LIKE, NEW_LIKE, 1)
n += 1; print(f"{n}) Like -> kPrompt")

# === 10. EXTRA CARD ===
OLD_EX = "function kupidExtraCard(){\n"
OLD_EX += "  if(!confirm('\ud558\ud2b8 2\uac1c\ub97c \uc0ac\uc6a9\ud558\uc5ec \ucd94\uac00 \uce74\ub4dc\ub97c \ubcfc\uae4c\uc694?\\nUse 2 hearts for an extra card?')) return;\n"
OLD_EX += "  fetch('/api/kupid/extra-card',{method:'POST'}).then(function(r){return r.json().then(function(d){return{ok:r.ok,data:d}})})\n"
OLD_EX += "  .then(function(res){\n"
OLD_EX += "    if(!res.ok){alert(res.data.detail||'Error');return;}\n"
OLD_EX += "    kupidState.hearts=res.data.hearts;\n"
OLD_EX += "    kEl('kupid-heart-count').textContent=res.data.hearts;\n"
OLD_EX += "    kupidLoadTab();\n"
OLD_EX += "  }).catch(function(){alert('\uc2e4\ud328 / Failed');});\n"
OLD_EX += "}"

NEW_EX = "function kupidExtraCard(){\n"
NEW_EX += "  kConfirm('\ud558\ud2b8 2\uac1c\ub97c \uc0ac\uc6a9\ud558\uc5ec \ucd94\uac00 \uce74\ub4dc\ub97c \ubcfc\uae4c\uc694?\\nUse 2 hearts for an extra card?','\ucd94\uac00 \uce74\ub4dc').then(function(ok){\n"
NEW_EX += "    if(!ok) return;\n"
NEW_EX += "    fetch('/api/kupid/extra-card',{method:'POST'}).then(function(r){return r.json().then(function(d){return{ok:r.ok,data:d}})})\n"
NEW_EX += "    .then(function(res){\n"
NEW_EX += "      if(!res.ok){kAlert(res.data.detail||'Error');return;}\n"
NEW_EX += "      kupidState.hearts=res.data.hearts;\n"
NEW_EX += "      kEl('kupid-heart-count').textContent=res.data.hearts;\n"
NEW_EX += "      kupidLoadTab();\n"
NEW_EX += "    }).catch(function(){kAlert('\uc2e4\ud328 / Failed');});\n"
NEW_EX += "  });\n"
NEW_EX += "}"
c = c.replace(OLD_EX, NEW_EX, 1)
n += 1; print(f"{n}) Extra card -> kConfirm")

# === 11. ACCEPT ===
OLD_ACC = "      if(acceptBtn){\n"
OLD_ACC += "        var name=acceptBtn.dataset.accept;\n"
OLD_ACC += "        if(!confirm('\ud638\uac10\uc744 \uc218\ub77d\ud558\uba74 \uc11c\ub85c\uc758 \uc5f0\ub77d\ucc98\uac00 \uacf5\uac1c\ub429\ub2c8\ub2e4.\\nAccepting will reveal contact info.')) return;\n"
OLD_ACC += "        fetch('/api/kupid/accept',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({from_name:name})})\n"
OLD_ACC += "        .then(function(r){return r.json().then(function(d){return{ok:r.ok,data:d}})})\n"
OLD_ACC += "        .then(function(res){\n"
OLD_ACC += "          if(!res.ok){alert(res.data.detail||'Error');return;}\n"
OLD_ACC += "          var m=res.data.match;\n"
OLD_ACC += f"          alert('\ub9e4\uce6d \uc131\uc0ac! {PARTY}\\nMatched!\\n\\n'+m.partner_name+'\\n\uce74\uce74\uc624: '+(m.partner_kakao||'\uc5c6\uc74c')+'\\n\uc778\uc2a4\ud0c0: '+(m.partner_instagram||'\uc5c6\uc74c'));\n"
OLD_ACC += "          kupidLoadTab();\n"
OLD_ACC += "        }).catch(function(){alert('\uc2e4\ud328 / Failed');});\n"
OLD_ACC += "      }"

NEW_ACC = "      if(acceptBtn){\n"
NEW_ACC += "        var name=acceptBtn.dataset.accept;\n"
NEW_ACC += "        kConfirm('\ud638\uac10\uc744 \uc218\ub77d\ud558\uba74 \uc11c\ub85c\uc758 \uc5f0\ub77d\ucc98\uac00 \uacf5\uac1c\ub429\ub2c8\ub2e4.\\nAccepting will reveal contact info.','\uc218\ub77d\ud558\uae30').then(function(ok){\n"
NEW_ACC += "          if(!ok) return;\n"
NEW_ACC += "          fetch('/api/kupid/accept',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({from_name:name})})\n"
NEW_ACC += "          .then(function(r){return r.json().then(function(d){return{ok:r.ok,data:d}})})\n"
NEW_ACC += "          .then(function(res){\n"
NEW_ACC += "            if(!res.ok){kAlert(res.data.detail||'Error');return;}\n"
NEW_ACC += "            var m=res.data.match;\n"
NEW_ACC += f"            kAlert('\ub9e4\uce6d \uc131\uc0ac! {HOT}\\n\\n'+m.partner_name+'\\n\uce74\uce74\uc624: '+(m.partner_kakao||'\uc5c6\uc74c')+'\\n\uc778\uc2a4\ud0c0: '+(m.partner_instagram||'\uc5c6\uc74c'),'\ub9e4\uce6d \uc644\ub8cc').then(function(){{ kupidLoadTab(); }});\n"
NEW_ACC += "          }).catch(function(){kAlert('\uc2e4\ud328 / Failed');});\n"
NEW_ACC += "        });\n"
NEW_ACC += "      }"
c = c.replace(OLD_ACC, NEW_ACC, 1)
n += 1; print(f"{n}) Accept -> kConfirm")

# === 12. REJECT ===
OLD_REJ = "      if(rejectBtn){\n"
OLD_REJ += "        var rname=rejectBtn.dataset.reject;\n"
OLD_REJ += "        if(!confirm('\uac70\uc808\ud558\uc2dc\uaca0\uc2b5\ub2c8\uae4c? / Reject?')) return;\n"
OLD_REJ += "        fetch('/api/kupid/reject',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({from_name:rname})})\n"
OLD_REJ += "        .then(function(){ kupidLoadTab(); });\n"
OLD_REJ += "      }"

NEW_REJ = "      if(rejectBtn){\n"
NEW_REJ += "        var rname=rejectBtn.dataset.reject;\n"
NEW_REJ += "        kConfirm('\uac70\uc808\ud558\uc2dc\uaca0\uc2b5\ub2c8\uae4c? / Reject?','\uac70\uc808').then(function(ok){\n"
NEW_REJ += "          if(!ok) return;\n"
NEW_REJ += "          fetch('/api/kupid/reject',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({from_name:rname})})\n"
NEW_REJ += "          .then(function(){ kupidLoadTab(); });\n"
NEW_REJ += "        });\n"
NEW_REJ += "      }"
c = c.replace(OLD_REJ, NEW_REJ, 1)
n += 1; print(f"{n}) Reject -> kConfirm")

# === 13. SUBMIT EDIT MODE ===
OLD_SUB = "  fetch('/api/kupid/register',{\n"
OLD_SUB += "    method:'POST', headers:{'Content-Type':'application/json'},\n"
OLD_SUB += "    body:JSON.stringify(regData)\n"
OLD_SUB += "  }).then(function(r){ return r.json().then(function(d){ return {ok:r.ok,data:d}; }); })\n"
OLD_SUB += "  .then(function(res){\n"
OLD_SUB += "    if(!res.ok){ alert(res.data.detail||'Error'); return; }\n"
OLD_SUB += "    kupidState.registered=true;\n"
OLD_SUB += "    kupidState.hearts=res.data.hearts;\n"
OLD_SUB += "    kEl('kupid-heart-count').textContent=res.data.hearts;\n"

NEW_SUB = "  var isEdit=kupidState._editMode;\n"
NEW_SUB += "  var url=isEdit?'/api/kupid/profile':'/api/kupid/register';\n"
NEW_SUB += "  var method=isEdit?'PUT':'POST';\n"
NEW_SUB += "  fetch(url,{\n"
NEW_SUB += "    method:method, headers:{'Content-Type':'application/json'},\n"
NEW_SUB += "    body:JSON.stringify(regData)\n"
NEW_SUB += "  }).then(function(r){ return r.json().then(function(d){ return {ok:r.ok,data:d}; }); })\n"
NEW_SUB += "  .then(function(res){\n"
NEW_SUB += "    if(!res.ok){ kAlert(res.data.detail||'Error'); return; }\n"
NEW_SUB += "    if(isEdit){\n"
NEW_SUB += "      kupidState._editMode=false;\n"
NEW_SUB += f"      kAlert('\ud504\ub85c\ud544\uc774 \uc218\uc815\ub418\uc5c8\uc2b5\ub2c8\ub2e4!','\uc218\uc815 \uc644\ub8cc {HOT}').then(function(){{ kupidTab='mypage'; kupidShowMain(); }});\n"
NEW_SUB += "      return;\n"
NEW_SUB += "    }\n"
NEW_SUB += "    kupidState.registered=true;\n"
NEW_SUB += "    kupidState.hearts=res.data.hearts;\n"
NEW_SUB += "    kEl('kupid-heart-count').textContent=res.data.hearts;\n"
c = c.replace(OLD_SUB, NEW_SUB, 1)

# Also fix the catch at the end of submit
c = c.replace("}).catch(function(){ alert('\ub4f1\ub85d \uc2e4\ud328 / Registration failed'); });", "}).catch(function(){ kAlert('\uc2e4\ud328 / Failed'); });", 1)
n += 1; print(f"{n}) Submit edit mode")

# Step 4 button dynamic label
c = c.replace(
    f">\uac00\uc785 \uc644\ub8cc / Complete {HOT}</button>",
    f">'+(kupidState._editMode?'\uc218\uc815 \uc644\ub8cc / Save':'\uac00\uc785 \uc644\ub8cc / Complete')+' {HOT}</button>",
    1
)
n += 1; print(f"{n}) Dynamic button label")

# === 14. REPLACE kupidLoadGuide WITH kupidLoadMyPage ===
# Find the guide function
guide_start = c.find("// \u2500\u2500\u2500 \ud558\ud2b8 \uac00\uc774\ub4dc \u2500\u2500\u2500")
guide_end = c.find("\n\n})();\n</script>")
if guide_start < 0 or guide_end < 0:
    print("ERROR: Could not find guide function boundaries")
    sys.exit(1)

guide_func = c[guide_start:guide_end]

MYPAGE = f"""// --- MY PAGE ---
function kupidLoadMyPage(el){{
  Promise.all([
    fetch('/api/kupid/profile').then(function(r){{return r.json()}}),
    fetch('/api/kupid/hearts').then(function(r){{return r.json()}}),
    fetch('/api/kupid/heart-guide').then(function(r){{return r.json()}})
  ]).then(function(results){{
    var prof=results[0], heartsData=results[1], guideData=results[2];
    var isActive=prof.active!==false;
    var h='';
    var mainPhoto=prof.photo_main?'/'+prof.photo_main:'';
    var subPhoto=prof.photo_sub?'/'+prof.photo_sub:'';
    h+='<div style="display:flex;gap:10px;justify-content:center;margin-bottom:16px;">';
    if(mainPhoto) h+='<div style="position:relative;"><img src="'+mainPhoto+'" style="width:80px;height:80px;border-radius:50%;object-fit:cover;background:#fce4ec;border:3px solid rgba(214,51,132,0.15);" onerror="this.style.display=\\'none\\'"><div style="position:absolute;bottom:0;right:0;background:#ec4899;color:#fff;font-size:9px;border-radius:10px;padding:2px 6px;">\uba54\uc778</div></div>';
    if(subPhoto) h+='<div style="position:relative;"><img src="'+subPhoto+'" style="width:80px;height:80px;border-radius:50%;object-fit:cover;background:#fce4ec;border:3px solid rgba(214,51,132,0.15);" onerror="this.style.display=\\'none\\'"><div style="position:absolute;bottom:0;right:0;background:#b0859a;color:#fff;font-size:9px;border-radius:10px;padding:2px 6px;">\uc11c\ube0c</div></div>';
    h+='</div>';
    h+='<div style="display:flex;gap:8px;justify-content:center;margin-bottom:18px;">';
    h+='<input type="file" id="my-photo-main" accept="image/jpeg,image/png,image/webp" style="display:none">';
    h+='<input type="file" id="my-photo-sub" accept="image/jpeg,image/png,image/webp" style="display:none">';
    h+='<button class="kupid-chip" id="my-upload-main" style="font-size:11px;">\uba54\uc778 \uc0ac\uc9c4 \ubcc0\uacbd</button>';
    h+='<button class="kupid-chip" id="my-upload-sub" style="font-size:11px;">\uc11c\ube0c \uc0ac\uc9c4 \ubcc0\uacbd</button>';
    h+='</div>';
    h+='<div style="text-align:center;margin-bottom:16px;"><div style="font-size:18px;font-weight:700;color:#3d2c35;">'+prof.nickname+'</div>';
    h+='<div style="font-size:12px;color:#b0859a;margin-top:2px;">'+(prof.gender||'')+' \\u00b7 '+(prof.group||'')+'</div></div>';
    h+='<div style="background:#fff;border-radius:16px;padding:14px;margin-bottom:12px;border:1px solid rgba(214,51,132,0.1);">';
    h+='<div style="display:flex;justify-content:space-between;align-items:center;"><span style="font-size:14px;font-weight:600;color:#3d2c35;">\ubcf4\uc720 \ud558\ud2b8</span><span style="font-size:18px;font-weight:700;color:#d63384;">'+heartsData.balance+' {HOT}</span></div>';
    h+='</div>';
    h+='<div style="background:#fff;border-radius:16px;padding:14px;margin-bottom:12px;border:1px solid rgba(214,51,132,0.1);display:flex;justify-content:space-between;align-items:center;">';
    h+='<div><div style="font-size:13px;font-weight:600;color:#3d2c35;">\uce74\ub4dc \ubcf4\ub0b4\uae30 \uc77c\uc2dc\uc815\uc9c0</div><div style="font-size:11px;color:#b0859a;">\ucf1c\uba74 \ub2e4\ub978 \uc0ac\ub78c\uc5d0\uac8c \ub0b4 \uce74\ub4dc\uac00 \uc548 \ubcf4\uc5ec\uc694</div></div>';
    h+='<label class="kupid-toggle"><input type="checkbox" id="kupid-pause-toggle" '+(isActive?'':'checked')+'><span class="kupid-toggle-slider"></span></label>';
    h+='</div>';
    h+='<button class="kupid-btn kupid-btn-like" style="width:100%;margin-bottom:12px;" id="my-edit-btn">\ud504\ub85c\ud544 \uc218\uc815 / Edit Profile</button>';
    h+='<h4 style="font-size:13px;margin:16px 0 8px;color:#3d2c35;">\ud558\ud2b8 \ud68d\ub4dd \ubc29\ubc95</h4>';
    (guideData.guide||[]).forEach(function(g){{
      h+='<div class="kupid-guide-item"><div class="kupid-guide-method">'+g.method+'</div><div class="kupid-guide-hearts">+'+g.hearts+'</div><div class="kupid-guide-limit">'+g.limit+'</div></div>';
    }});
    var history=heartsData.history||[];
    if(history.length){{
      h+='<h4 style="font-size:13px;margin:14px 0 8px;color:#3d2c35;">\ucd5c\uadfc \uae30\ub85d</h4>';
      history.slice(-8).reverse().forEach(function(r){{
        var color=r.amount>0?'#16a34a':'#dc2626';
        h+='<div class="kupid-guide-item"><div class="kupid-guide-method">'+r.desc+'</div><div style="color:'+color+';font-weight:700;">'+(r.amount>0?'+':'')+r.amount+'</div><div class="kupid-guide-limit">'+r.date+'</div></div>';
      }});
    }}
    h+='<div class="kupid-settings"><div class="kupid-danger"><h4>\ud0c8\ud1f4 / Delete Account</h4><p>\ud0c8\ud1f4 \uc2dc \ubaa8\ub4e0 \ub370\uc774\ud130\uac00 \uc601\uad6c \uc0ad\uc81c\ub429\ub2c8\ub2e4.</p><button class="kupid-btn-danger" id="kupid-delete-btn">\ud0c8\ud1f4\ud558\uae30 / Delete</button></div></div>';
    el.innerHTML=h;
    kEl('my-upload-main').addEventListener('click',function(){{ kEl('my-photo-main').click(); }});
    kEl('my-upload-sub').addEventListener('click',function(){{ kEl('my-photo-sub').click(); }});
    ['main','sub'].forEach(function(slot){{
      kEl('my-photo-'+slot).addEventListener('change',function(){{
        var f=this.files[0]; if(!f) return;
        if(f.size>5*1024*1024){{ kAlert('5MB \uc774\ud558\ub9cc \uac00\ub2a5'); return; }}
        var fd=new FormData(); fd.append('photo',f);
        fetch('/api/kupid/photo?slot='+slot,{{method:'POST',body:fd}})
        .then(function(r){{return r.json()}})
        .then(function(d){{ if(d.success) kupidLoadTab(); else kAlert('\uc5c5\ub85c\ub4dc \uc2e4\ud328'); }})
        .catch(function(){{ kAlert('\uc5c5\ub85c\ub4dc \uc2e4\ud328'); }});
      }});
    }});
    kEl('kupid-pause-toggle').addEventListener('change',function(){{
      fetch('/api/kupid/toggle-active',{{method:'PATCH'}})
      .then(function(r){{return r.json()}})
      .then(function(d){{
        kupidState.active=d.active;
        kAlert(d.active?'\uce74\ub4dc \ubcf4\ub0b4\uae30 \uc7ac\uac1c\ub428!\\nCards resumed!':'\uce74\ub4dc \uc77c\uc2dc\uc815\uc9c0\ub428!\\nCards paused!');
      }}).catch(function(){{ kAlert('\uc2e4\ud328'); }});
    }});
    kEl('my-edit-btn').addEventListener('click',function(){{
      regStep=2;
      regData={{
        nickname:prof.nickname||'',gender:prof.gender||'',group:prof.group||'',birthday:prof.birthday||'',
        height:prof.height||null,body_type:prof.body_type||'',mbti:prof.mbti||'',
        personality_desc:prof.personality_desc||'',hobbies:prof.hobbies||[],
        ideal_keywords:prof.ideal_keywords||'',excluded_groups:prof.excluded_groups||[],
        preferred_gender:prof.preferred_gender||[],preferred_traits:prof.preferred_traits||[],
        contact_kakao:prof.contact_kakao||'',contact_instagram:prof.contact_instagram||''
      }};
      regPhotos=[null,null]; regPhotoURLs=['',''];
      kupidState._editMode=true;
      kupidRenderRegStep();
    }});
    kEl('kupid-delete-btn').addEventListener('click',function(){{
      kConfirm('\uc815\ub9d0 \ud0c8\ud1f4\ud558\uc2dc\uaca0\uc2b5\ub2c8\uae4c?\\n\ubaa8\ub4e0 \ub370\uc774\ud130\uac00 \uc0ad\uc81c\ub429\ub2c8\ub2e4.','\ud0c8\ud1f4').then(function(ok){{
        if(!ok) return;
        kConfirm('\ucd5c\uc885 \ud655\uc778 / Final confirmation?','\uc815\ub9d0\uc694? {HOT}').then(function(ok2){{
          if(!ok2) return;
          fetch('/api/kupid/profile',{{method:'DELETE'}}).then(function(){{
            kAlert('\ud0c8\ud1f4 \uc644\ub8cc').then(function(){{
              kupidState.registered=false;
              kupidShowTerms();
            }});
          }});
        }});
      }});
    }});
  }}).catch(function(){{ el.innerHTML='<div class="kupid-empty"><p>\uc624\ub958 / Error</p></div>'; }});
}}"""

c = c[:guide_start] + MYPAGE + c[guide_end:]
n += 1; print(f"{n}) kupidLoadGuide -> kupidLoadMyPage")

with open(path, "w", encoding="utf-8") as f:
    f.write(c)
print(f"\nDONE: {n} changes applied")
