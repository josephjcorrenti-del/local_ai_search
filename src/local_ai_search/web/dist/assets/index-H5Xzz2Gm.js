var $e=Object.defineProperty;var ve=(e,t,s)=>t in e?$e(e,t,{enumerable:!0,configurable:!0,writable:!0,value:s}):e[t]=s;var ee=(e,t,s)=>ve(e,typeof t!="symbol"?t+"":t,s);(function(){const t=document.createElement("link").relList;if(t&&t.supports&&t.supports("modulepreload"))return;for(const o of document.querySelectorAll('link[rel="modulepreload"]'))n(o);new MutationObserver(o=>{for(const r of o)if(r.type==="childList")for(const c of r.addedNodes)c.tagName==="LINK"&&c.rel==="modulepreload"&&n(c)}).observe(document,{childList:!0,subtree:!0});function s(o){const r={};return o.integrity&&(r.integrity=o.integrity),o.referrerPolicy&&(r.referrerPolicy=o.referrerPolicy),o.crossOrigin==="use-credentials"?r.credentials="include":o.crossOrigin==="anonymous"?r.credentials="omit":r.credentials="same-origin",r}function n(o){if(o.ep)return;o.ep=!0;const r=s(o);fetch(o.href,r)}})();function ke(e){if(typeof e!="object"||e===null)return!1;const t=e;return t.ok===!1&&typeof t.error=="object"&&t.error!==null&&typeof t.error.type=="string"&&typeof t.error.message=="string"}class re extends Error{constructor(s,n){super(n);ee(this,"type");this.type=s}}async function T(e,t){const s=await fetch(e,t);let n;try{n=await s.json()}catch{throw new Error(s.ok?"The server returned an invalid response.":`Request failed with status ${s.status}.`)}if(!s.ok)throw ke(n)?new re(n.error.type,n.error.message):new Error(`Request failed with status ${s.status}.`);return n}function be(){return T("/api/v1/navigation")}function Se(e,t,s,n,o){return T("/api/v1/query",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:e,mode:t,session:s||null,workspace:n||null,query_id:o})})}function qe(e,t){return T(`/api/v1/queries/${e}${t?`?after=${t}`:""}`)}function Le(e){return T(`/api/v1/queries/${e}/cancel`,{method:"POST"})}function te(e,t){const s=t===void 0?"":`?before=${t}`;return T(`/api/v1/sessions/${encodeURIComponent(e)}${s}`)}async function Ne(e){return(await T("/api/v1/workspaces",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:e})})).workspace}function p(e){return e.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;")}function k(e){return p(e)}function ie(e){return e&&/^https?:\/\//i.test(e)?e:null}function se(e){return/^https:\/\/[a-z]+\.(wikimedia|wikipedia)\.org\//.test(e)?e:null}function Ee(e){const t=e.flatMap(s=>{const n=se(s.image),o=se(s.page);if(!n||!o)return[];const r=Number(s.width)>0&&Number(s.height)>0?` width="${Number(s.width)}" height="${Number(s.height)}"`:"",c=[s.maker,s.license].filter(Boolean).join(", ");return`
      <figure class="picture">
        <a href="${k(o)}" target="_blank" rel="noopener noreferrer">
          <img src="${k(n)}" alt="${k(s.file||s.title)}"${r} loading="lazy" referrerpolicy="no-referrer">
        </a>
        <figcaption>${p(s.title)}<small>${p(c)}</small></figcaption>
      </figure>
    `});return t.length>0?`<div class="pictures">${t.join("")}</div>`:""}function Te(e,t){return p(e).split(/(`[^`]+`)/).map(s=>/^`[^`]+`$/.test(s)?`<code>${s.slice(1,-1)}</code>`:t(s.replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>"))).join("")}const Ae=/^(\s*)([-*\u2022]|\d{1,3}[.)])\s+(.*)$/;function ae(e,t=s=>s){const s=u=>Te(u,t),n=[],o=[];let r=[],c=null;function g(){r.length>0&&(n.push(`<p>${r.map(s).join("<br>")}</p>`),r=[])}function h(u=-1){var m;for(;o.length>0&&o[o.length-1].indent>u;)n.push(`</li></${(m=o.pop())==null?void 0:m.tag}>`)}for(const u of e.split(`
`)){if(u.trim().startsWith("```")){c?(n.push(`<pre class="code"><code>${p(c.join(`
`))}</code></pre>`),c=null):(g(),h(),c=[]);continue}if(c){c.push(u);continue}const m=Ae.exec(u);if(m){g();const l=m[1].length,i=/\d/.test(m[2]),a=i?"ol":"ul";h(l);const f=o[o.length-1];f&&f.indent===l&&f.tag===a?n.push("</li>"):(f&&f.indent===l&&h(l-1),n.push(`<${a}>`),o.push({indent:l,tag:a}));const w=i?` value="${parseInt(m[2],10)}"`:"";n.push(`<li${w}>${s(m[3])}`);continue}if(!u.trim()){g();continue}if(o.length>0&&/^\s/.test(u)){n.push(`<br>${s(u.trim())}`);continue}h();const d=/^#{1,6}\s+(.*)$/.exec(u);d?(g(),n.push(`<p><strong>${s(d[1].replaceAll("**",""))}</strong></p>`)):r.push(u)}return c&&n.push(`<pre class="code"><code>${p(c.join(`
`))}</code></pre>`),g(),h(),n.join("")}function _e(e,t){const s=new Map(t.map(n=>[n.rank,ie(n.url)]));return ae(e,n=>n.replace(/\[(\d+)\]/g,(o,r)=>{const c=s.get(Number(r));return c?`<a class="evidence-reference" href="${k(c)}" target="_blank" rel="noopener noreferrer" aria-label="Open source ${r}">${o}</a>`:o}))}function Me(e){return`
    <section class="navigation-group workspace-navigation">
      <section class="navigation-heading">
        <h2>Workspaces</h2>
        <button
          id="new-workspace"
          type="button"
          class="new-session-button"
          aria-label="New workspace"
        >
          +
        </button>
      </section>
      ${Ce(e.workspaces)}
    </section>

    <section class="navigation-group session-navigation">
      <h2>Sessions</h2>
      ${je(e.sessions)}
    </section>
  `}function je(e){return e.length===0?`
      <p class="navigation-empty">No sessions</p>
    `:e.map(t=>`
        <button
          type="button"
          class="session-button"
          data-session="${k(t.name)}"
        >
          ${p(t.name)}
        </button>
      `).join("")}function Ce(e){return e.length===0?`
      <p class="navigation-empty">No workspaces</p>
    `:e.map(t=>`
        <section class="workspace-node">
          <button
            type="button"
            class="workspace-button"
            data-workspace="${k(t.name)}"
          >
            ${p(t.name)}
          </button>

          <div class="workspace-children">
            ${t.sessions.map(s=>`
                  <button
                    type="button"
                    class="workspace-session-button"
                    data-workspace="${k(t.name)}"
                    data-session="${k(s.name)}"
                  >
                    ${p(s.name)}
                  </button>
                `).join("")}

            ${t.files.map(s=>`
                  <div class="workspace-file">
                    ${p(s.path)}
                  </div>
                `).join("")}
          </div>
        </section>
      `).join("")}function He(e){return`
    <p class="pending-question">${p(e)}</p>
    <section class="loading">
      <div class="spinner"></div>
      <p><span class="loading-stage">Working...</span> <span class="loading-time" aria-hidden="true"></span></p>
    </section>
  `}function Ie(){return'<p class="stopped-note">Stopped. Your question is still in the box below.</p>'}function J(e){return`
    <section class="error-card">
      <h2>That didn't work</h2>
      <p>${p(e)}</p>
    </section>
  `}function We(e){const t=e.sessions.length>0?`
        <section class="workspace-overview-section">
          <h2>Sessions</h2>
          <ul>
            ${e.sessions.map(o=>`
                  <li>${p(o.name)}</li>
                `).join("")}
          </ul>
        </section>
      `:"",s=e.files.length>0?`
        <section class="workspace-overview-section">
          <h2>Files</h2>
          <ul class="workspace-file-list">
            ${e.files.map(o=>`
                  <li>${p(o.path)}</li>
                `).join("")}
          </ul>
        </section>
      `:"",n=e.sessions.length===0&&e.files.length===0?"<p>This workspace does not contain any sessions or files.</p>":"";return`
    <section class="workspace-overview">
      <h1>${p(e.name)}</h1>
      ${t}
      ${s}
      ${n}
    </section>
  `}function xe(e){const{sessionList:t,selectedSession:s,selectedWorkspace:n,getResourceSelection:o,createWorkspace:r,openSession:c,openWorkspace:g}=e;function h(d){const{session:l,workspace:i}=d;t.querySelectorAll(".session-button").forEach(a=>{a.classList.toggle("selected",!i&&a.dataset.session===l)}),t.querySelectorAll(".workspace-button").forEach(a=>{a.classList.toggle("selected",a.dataset.workspace===i)}),t.querySelectorAll(".workspace-session-button").forEach(a=>{a.classList.toggle("selected",a.dataset.workspace===i&&a.dataset.session===l)})}function u(d){const{session:l,workspace:i}=d;s.textContent=l?`Selected: ${l}`:"No session selected",n.textContent=i?`Selected: ${i}`:"No workspace selected",h(d)}async function m(){try{const d=await be();t.innerHTML=Me(d);const l=t.querySelector("#new-workspace");l==null||l.addEventListener("click",async()=>{await r()}),t.querySelectorAll(".session-button").forEach(i=>{i.addEventListener("click",async()=>{const a=i.dataset.session||"";a&&await c(a,null)})}),t.querySelectorAll(".workspace-button").forEach(i=>{i.addEventListener("click",()=>{const a=i.dataset.workspace||"",f=d.workspaces.find(w=>w.name===a);f&&g(f)})}),t.querySelectorAll(".workspace-session-button").forEach(i=>{i.addEventListener("click",async()=>{const a=i.dataset.session||"",f=i.dataset.workspace||"";!a||!f||await c(a,f)})}),h(o())}catch(d){t.innerHTML=`
        <p class="navigation-empty">
          Unable to load navigation: ${p(String(d))}
        </p>
      `}}return{refresh:m,renderSelection:u}}function Re(e){switch(e==null?void 0:e.stage){case"followup":return"Reading your question...";case"search":return"Searching the web...";case"answer":return e.sources>0?`Writing an answer from ${e.sources} source${e.sources===1?"":"s"}...`:"Writing an answer...";default:return"Working..."}}function Oe(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),e=>e.toString(16).padStart(2,"0")).join("")}function Pe(e){const t=(e??"").replace(/```[\s\S]*?(```|$)|`[^`\n]+`/g,"");return new Set([...t.matchAll(/\[(\d+)\]/g)].map(s=>Number(s[1])))}function B(e){var n;const t=Pe(e.answer),s=((n=e.evidence)==null?void 0:n.results)??[];return{cited:s.filter(o=>t.has(o.rank)),uncited:s.filter(o=>!t.has(o.rank))}}function ce(e,t){return`${e} ${t}${e===1?"":"s"}`}function Ue(e,t){const s=Math.floor((t.getTime()-Date.parse(e))/6e4);if(!Number.isFinite(s))return"";if(s<2)return"just now";if(s<60)return`${s} minutes ago`;const n=Math.floor(s/60);return n<48?`${ce(n,"hour")} ago`:`${Math.floor(n/24)} days ago`}function Fe(e){const t=/^(\d{4})-(\d{2})-(\d{2})/.exec(e.published??"");if(!t)return"date unknown";const s="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[Number(t[2])-1];return s?`${Number(t[3])} ${s} ${t[1]}`:"date unknown"}function De(e,t){var c,g,h,u;const s=((c=e.evidence)==null?void 0:c.results)??[],n=e.retrieval;if(s.length===0)return(h=(g=e.evidence)==null?void 0:g.pictures)!=null&&h.length?"Free pictures from Wikipedia":n!=null&&n.web_status?"No web sources found":e.mode==="ai_only"||(n==null?void 0:n.status)!=="needs_clarification"&&(n==null?void 0:n.status)!=="insufficient_context"&&((u=e.intent)==null?void 0:u.route)!=="about_app"?"From the model's own knowledge, no sources used":"";const o=[ce(s.length,"source")];e.mode!=="web_only"&&o.push(`${B(e).cited.length} cited`);const r=n!=null&&n.fetched_at?Ue(n.fetched_at,t):"";return r&&o.push(`searched ${r}`),o.join(" · ")}function Je(e){var n;const t=e.retrieval,s=[];return t!=null&&t.understood_as&&s.push(`Understood as: ${t.understood_as}`),t!=null&&t.searched_for&&s.push(`Spelling corrected. Searched for: ${t.searched_for}`),(t==null?void 0:t.web_status)==="stale"&&s.push("A new search was not possible, so these are older saved results."),s.push(...(t==null?void 0:t.warnings)??[]),e.mode==="integrated"&&(((n=e.evidence)==null?void 0:n.results)??[]).length>0&&B(e).cited.length===0&&s.push("The answer cites none of its sources. Check its claims."),s}function Be(e,t){const{details:s}=e;if(!s)return null;const{web:n,route:o,understood_as:r}=s;return{ok:!0,mode:"integrated",query:"",session:t,workspace:null,answer:e.content,evidence:{results:s.sources,pictures:s.pictures},accounting:null,intent:{route:o??"",reason:""},retrieval:{status:o==="needs_clarification"?o:"used",reason:null,web_status:n?n.status??"used":null,searched_for:n==null?void 0:n.searched_for,understood_as:r,fetched_at:n==null?void 0:n.fetched_at,warnings:(n==null?void 0:n.warnings)??[]},elapsed_ms:0,error:null}}function Qe(e){var t;return e.answer?e.answer:((t=e.retrieval)==null?void 0:t.status)==="insufficient_context"?"I can't tell what this refers to. Open the session it belongs to, or ask again with the details.":"No answer returned."}function Ve(e){const t=ie(e.url),s=p(e.title||"Untitled"),o=[t?new URL(t).hostname.replace(/^www\./,""):e.path||e.source_type||"",t?Fe(e):""].filter(Boolean);return`
    <li class="source">
      <span class="source-rank">${e.rank}</span>
      <div class="source-body">
        ${t?`<a class="result-title" href="${k(t)}" target="_blank" rel="noopener noreferrer">${s}</a>`:`<strong class="result-title">${s}</strong>`}
        <div class="source-about">${p(o.join(" · "))}</div>
        ${e.snippet?`<details class="excerpt"><summary>Excerpt</summary><p>${p(e.snippet)}</p></details>`:""}
      </div>
    </li>
  `}function D(e){return`<ul class="source-list">${e.map(Ve).join("")}</ul>`}function le(e){const t=De(e,new Date);return`
    ${t?`<p class="trust-summary">${p(t)}</p>`:""}
    ${Je(e).map(s=>`<p class="trust-warning">${p(s)}</p>`).join("")}
  `}function ue(e){return`
    <details class="debug">
      <summary>Raw response</summary>
      <pre>${p(JSON.stringify(e,null,2))}</pre>
    </details>
  `}function de(e){return e.length===0?"":`
    <section class="chat">
      ${e.map(t=>ze(t)).join("")}
    </section>
  `}function H(e,t){const s=e==="user";return`
    <article class="message ${s?"user-message":"assistant-message"}">
      <div class="avatar${s?"":" bot"}">${s?"●":"◎"}</div>
      <div class="message-body">
        <div class="message-label${s?"":" assistant-label"}">${s?"You":"Local AI Search"}</div>
        ${t}
      </div>
    </article>
  `}function pe(e){var n,o;const{cited:t,uncited:s}=B(e);return`
    <div class="answer">${_e(Qe(e),((n=e.evidence)==null?void 0:n.results)??[])}</div>
    ${Ee(((o=e.evidence)==null?void 0:o.pictures)??[])}
    ${le(e)}
    ${t.length>0?`<section class="sources"><h3>Sources cited</h3>${D(t)}</section>`:""}
    ${s.length>0?`<details class="sources"><summary>Found but not cited (${s.length})</summary>${D(s)}</details>`:""}
  `}function ze(e){return`
    <section class="chat-turn">
      ${H("user",`<p>${p(e.query)}</p>`)}
      ${H("assistant",pe(e.response)+ue(e.response))}
    </section>
  `}function Ye(e){return e.messages.length===0?`
      <section class="empty-state">
        <h2>Empty session</h2>
        <p>This session does not contain any messages yet.</p>
      </section>
    `:`
    ${e.first>0?`<button type="button" id="earlier-messages" class="earlier-messages">Show earlier messages (${e.first} more)</button>`:""}
    <section class="chat">
      ${e.messages.map(t=>{if(t.role==="user")return H("user",`<p>${p(t.content)}</p>`);const s=Be(t,e.name);return H("assistant",s?pe(s):`<div class="answer">${ae(t.content)}</div>`)}).join("")}
    </section>
  `}function Ke(e){var s;const t=((s=e.evidence)==null?void 0:s.results)??[];return`
    <section class="search-results">
      <h2>${p(e.query)}</h2>
      ${le(e)}
      ${D(t)}
      ${ue(e)}
    </section>
  `}function Ge(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,state:r,setBusy:c,setResourceSelection:g,getLoadedSessionHtml:h,refreshNavigation:u}=e;let m=!1,d=null;async function l(f){const w=Date.now(),y=(S,_)=>{const $=t.querySelector(S);$&&$.textContent!==_&&($.textContent=_)},b=window.setInterval(()=>{if(d!==f){window.clearInterval(b);return}y(".loading-time",`${Math.round((Date.now()-w)/1e3)} s`)},1e3);let A=null;for(;d===f;)try{const S=await qe(f,A);if(d!==f||S.stage==="done")return;A=S.stage,y(".loading-stage",Re(S))}catch{return}}async function i(){if(!d)return!1;try{return(await Le(d)).stopping}catch{return!1}}async function a(f){var G,X,Z;f.preventDefault();const w=r.selection.session,y=r.selection.workspace,b=n.value.trim(),A=r.mode;if(!b||m)return;const S=()=>`${h()}${de(o)}`,_=A==="web_only"?"":S();m=!0,c(!0),s.hidden=!0,t.innerHTML=`${_}${He(b)}`,(G=t.lastElementChild)==null||G.scrollIntoView({block:"end"});const $=t.lastElementChild,U=Oe();d=U,l(U);try{const v=await Se(b,A,w,y,U);if(!($!=null&&$.isConnected)){await u();return}if(g({session:v.session,workspace:v.workspace}),n.value="",v.mode==="web_only"){t.innerHTML=Ke(v);return}o.push({query:b,response:v}),t.innerHTML=S();const M=t.querySelectorAll(".chat-turn");(X=M[M.length-1])==null||X.scrollIntoView({block:"start"}),await u()}catch(v){if($!=null&&$.isConnected){const M=v instanceof re&&v.type==="cancelled";t.innerHTML=`${_}${M?Ie():J(v instanceof Error?v.message:"Unknown error")}`,(Z=t.lastElementChild)==null||Z.scrollIntoView({block:"end"}),M&&n.focus()}}finally{m=!1,d=null,c(!1)}}return{submit:a,stop:i}}function Xe(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,setResourceSelection:r,setLoadedSessionHtml:c}=e;function g(){const l=window.prompt("New session name:"),i=l==null?void 0:l.trim();i&&(h+=1,r({session:i,workspace:null}),o.length=0,c(""),t.innerHTML="",s.hidden=!1,n.value="",n.focus())}let h=0;async function u(l,i){var f;const a=++h;r({session:l,workspace:i}),o.length=0,c(""),t.innerHTML="",s.hidden=!0,n.value="";try{const w=await te(l);if(a!==h)return;m(w,a),(f=t.lastElementChild)==null||f.scrollIntoView({block:"end"})}catch(w){a===h&&(t.innerHTML=J(w instanceof Error?w.message:"Unable to load session"))}}function m(l,i){const a=Ye(l);c(a),t.innerHTML=`${a}${de(o)}`,d={history:l,request:i}}let d=null;return t.addEventListener("click",async l=>{const i=l.target instanceof Element?l.target.closest("#earlier-messages"):null;if(!i||!d)return;const{history:a,request:f}=d;i.disabled=!0;try{const w=await te(a.name,a.first);if(f!==h||!i.isConnected||t.querySelector(".loading")){i.disabled=!1;return}const y=t.closest(".conversation"),b=y?y.scrollHeight-y.scrollTop:0;m({...a,first:w.first,messages:[...w.messages,...a.messages]},f),y&&(y.scrollTop=y.scrollHeight-b)}catch{i.disabled=!1,i.textContent="Could not load earlier messages. Try again"}}),{startNew:g,open:u}}function Ze(e){const{output:t,emptyState:s,chatTurns:n,setResourceSelection:o,setLoadedSessionHtml:r,refreshNavigation:c}=e;function g(u){o({session:null,workspace:u.name}),n.length=0,r(""),t.innerHTML=We(u),s.hidden=!0}async function h(){const u=window.prompt("New workspace name:"),m=u==null?void 0:u.trim();if(m)try{const d=await Ne(m);await c(),g(d)}catch(d){t.innerHTML=J(d instanceof Error?d.message:"Unable to create workspace"),s.hidden=!0}}return{create:h,open:g}}const W=document.querySelector("#app");if(!W)throw new Error("missing #app");W.innerHTML=`
  <section class="app-shell">
    <header class="top-bar">
      <button id="toggle-navigation" type="button" class="toggle-navigation" aria-expanded="false" aria-controls="navigation">☰ Sessions</button>
      <span class="brand">Local AI Search</span>
    </header>

    <aside id="navigation" class="navigation-panel">
      <p class="brand">Local AI Search</p>
      <section class="navigation-heading">
        <h2>Sessions</h2>
        <button id="new-session" type="button" class="new-session-button" aria-label="New session">+</button>
      </section>
      <p id="selected-session" class="selected-session">No session selected</p>
      <p id="selected-workspace" class="selected-workspace">No workspace selected</p>
      <div id="session-list" class="session-list"></div>
    </aside>

    <main id="conversation" class="conversation">
      <section id="empty-state" class="empty-state">
        <h1>Local AI Search</h1>
        <p>Ask a question. Facts are looked up on the web, and the pages used are listed so you can check them.</p>
      </section>

      <section id="output" class="output" aria-live="polite"></section>
    </main>

    <footer class="composer-shell">
      <form id="query-form" class="query-form">
        <input id="query" class="query-input" name="query" placeholder="Ask a question..." aria-label="Question" autocomplete="off" required />
        <select id="mode" name="mode" aria-label="How to answer">
          <option value="integrated">Web + AI</option>
          <option value="ai_only">AI only</option>
          <option value="web_only">Web results only</option>
        </select>
        <button id="ask" type="submit">Ask</button>
        <button id="stop" type="button" class="stop-button" hidden>Stop</button>
      </form>

      <p class="privacy-note">Answers are written on this computer. Web searches are sent to search services.</p>
    </footer>
  </section>
`;const x=document.querySelector("#query-form"),Q=document.querySelector("#session-list"),fe=document.querySelector("#selected-session"),he=document.querySelector("#selected-workspace"),me=document.querySelector("#new-session"),R=document.querySelector("#query"),I=document.querySelector("#mode"),O=document.querySelector("#output"),P=document.querySelector("#empty-state");if(!x||!Q||!fe||!he||!me||!R||!I||!O||!P)throw new Error("missing UI elements");const L={selection:{session:null,workspace:null},mode:"integrated"},V=[];let z="";const ge=new URLSearchParams(window.location.search),ne=ge.get("query"),j=ge.get("mode");function Y(e){L.selection={session:e.session,workspace:e.workspace},C.renderSelection(L.selection)}const we=Xe({output:O,emptyState:P,queryInput:R,chatTurns:V,setResourceSelection:Y,setLoadedSessionHtml:e=>{z=e}}),C=xe({sessionList:Q,selectedSession:fe,selectedWorkspace:he,getResourceSelection:()=>L.selection,createWorkspace:()=>oe.create(),openSession:(e,t)=>we.open(e,t),openWorkspace:e=>{oe.open(e)}}),oe=Ze({output:O,emptyState:P,chatTurns:V,setResourceSelection:Y,setLoadedSessionHtml:e=>{z=e},refreshNavigation:C.refresh}),F=x.querySelector("#ask"),q=x.querySelector("#stop"),ye=Ge({setBusy:e=>{F&&q&&(F.hidden=e,F.disabled=e,q.hidden=!e,q.disabled=!1)},output:O,emptyState:P,queryInput:R,chatTurns:V,state:L,setResourceSelection:Y,getLoadedSessionHtml:()=>z,refreshNavigation:C.refresh}),N=W.querySelector(".app-shell"),E=W.querySelector("#toggle-navigation");function K(e){N==null||N.classList.toggle("navigation-open",e),E==null||E.setAttribute("aria-expanded",String(e))}E==null||E.addEventListener("click",()=>{K(!(N!=null&&N.classList.contains("navigation-open")))});Q.addEventListener("click",e=>{e.target instanceof Element&&e.target.closest("button")&&K(!1)});me.addEventListener("click",()=>{K(!1),we.startNew()});I.addEventListener("change",()=>{L.mode=I.value});q==null||q.addEventListener("click",async()=>{q.disabled=!0,await ye.stop()||(q.disabled=!1)});x.addEventListener("submit",async e=>{await ye.submit(e)});ne&&(R.value=ne);(j==="integrated"||j==="ai_only"||j==="web_only")&&(L.mode=j,I.value=j);C.renderSelection(L.selection);C.refresh();
