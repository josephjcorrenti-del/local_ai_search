(function(){const t=document.createElement("link").relList;if(t&&t.supports&&t.supports("modulepreload"))return;for(const o of document.querySelectorAll('link[rel="modulepreload"]'))n(o);new MutationObserver(o=>{for(const r of o)if(r.type==="childList")for(const c of r.addedNodes)c.tagName==="LINK"&&c.rel==="modulepreload"&&n(c)}).observe(document,{childList:!0,subtree:!0});function s(o){const r={};return o.integrity&&(r.integrity=o.integrity),o.referrerPolicy&&(r.referrerPolicy=o.referrerPolicy),o.crossOrigin==="use-credentials"?r.credentials="include":o.crossOrigin==="anonymous"?r.credentials="omit":r.credentials="same-origin",r}function n(o){if(o.ep)return;o.ep=!0;const r=s(o);fetch(o.href,r)}})();function ue(e){if(typeof e!="object"||e===null)return!1;const t=e;return t.ok===!1&&typeof t.error=="object"&&t.error!==null&&typeof t.error.type=="string"&&typeof t.error.message=="string"}async function _(e,t){const s=await fetch(e,t);let n;try{n=await s.json()}catch{throw new Error(s.ok?"The server returned an invalid response.":`Request failed with status ${s.status}.`)}if(!s.ok)throw ue(n)?new Error(n.error.message):new Error(`Request failed with status ${s.status}.`);return n}function de(){return _("/api/v1/navigation")}function pe(e,t,s,n){return _("/api/v1/query",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:e,mode:t,session:s||null,workspace:n||null})})}function K(e,t){const s=t===void 0?"":`?before=${t}`;return _(`/api/v1/sessions/${encodeURIComponent(e)}${s}`)}async function fe(e){return(await _("/api/v1/workspaces",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:e})})).workspace}function p(e){return e.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;")}function b(e){return p(e)}function X(e){return e&&/^https?:\/\//i.test(e)?e:null}function he(e,t){return p(e).split(/(`[^`]+`)/).map(s=>/^`[^`]+`$/.test(s)?`<code>${s.slice(1,-1)}</code>`:t(s.replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>"))).join("")}const me=/^(\s*)([-*\u2022]|\d{1,3}[.)])\s+(.*)$/;function Z(e,t=s=>s){const s=u=>he(u,t),n=[],o=[];let r=[],c=null;function g(){r.length>0&&(n.push(`<p>${r.map(s).join("<br>")}</p>`),r=[])}function m(u=-1){var h;for(;o.length>0&&o[o.length-1].indent>u;)n.push(`</li></${(h=o.pop())==null?void 0:h.tag}>`)}for(const u of e.split(`
`)){if(u.trim().startsWith("```")){c?(n.push(`<pre class="code"><code>${p(c.join(`
`))}</code></pre>`),c=null):(g(),m(),c=[]);continue}if(c){c.push(u);continue}const h=me.exec(u);if(h){g();const l=h[1].length,a=/\d/.test(h[2]),i=a?"ol":"ul";m(l);const f=o[o.length-1];f&&f.indent===l&&f.tag===i?n.push("</li>"):(f&&f.indent===l&&m(l-1),n.push(`<${i}>`),o.push({indent:l,tag:i}));const y=a?` value="${parseInt(h[2],10)}"`:"";n.push(`<li${y}>${s(h[3])}`);continue}if(!u.trim()){g();continue}if(o.length>0&&/^\s/.test(u)){n.push(`<br>${s(u.trim())}`);continue}m();const d=/^#{1,6}\s+(.*)$/.exec(u);d?(g(),n.push(`<p><strong>${s(d[1].replaceAll("**",""))}</strong></p>`)):r.push(u)}return c&&n.push(`<pre class="code"><code>${p(c.join(`
`))}</code></pre>`),g(),m(),n.join("")}function ge(e,t){const s=new Map(t.map(n=>[n.rank,X(n.url)]));return Z(e,n=>n.replace(/\[(\d+)\]/g,(o,r)=>{const c=s.get(Number(r));return c?`<a class="evidence-reference" href="${b(c)}" target="_blank" rel="noopener noreferrer" aria-label="Open source ${r}">${o}</a>`:o}))}function ye(e){return`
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
      ${$e(e.workspaces)}
    </section>

    <section class="navigation-group session-navigation">
      <h2>Sessions</h2>
      ${we(e.sessions)}
    </section>
  `}function we(e){return e.length===0?`
      <p class="navigation-empty">No sessions</p>
    `:e.map(t=>`
        <button
          type="button"
          class="session-button"
          data-session="${b(t.name)}"
        >
          ${p(t.name)}
        </button>
      `).join("")}function $e(e){return e.length===0?`
      <p class="navigation-empty">No workspaces</p>
    `:e.map(t=>`
        <section class="workspace-node">
          <button
            type="button"
            class="workspace-button"
            data-workspace="${b(t.name)}"
          >
            ${p(t.name)}
          </button>

          <div class="workspace-children">
            ${t.sessions.map(s=>`
                  <button
                    type="button"
                    class="workspace-session-button"
                    data-workspace="${b(t.name)}"
                    data-session="${b(s.name)}"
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
      `).join("")}function ve(e){return`
    <p class="pending-question">${p(e)}</p>
    <section class="loading">
      <div class="spinner"></div>
      <p>Working... this can take half a minute.</p>
    </section>
  `}function W(e){return`
    <section class="error-card">
      <h2>That didn't work</h2>
      <p>${p(e)}</p>
    </section>
  `}function ke(e){const t=e.sessions.length>0?`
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
  `}function be(e){const{sessionList:t,selectedSession:s,selectedWorkspace:n,getResourceSelection:o,createWorkspace:r,openSession:c,openWorkspace:g}=e;function m(d){const{session:l,workspace:a}=d;t.querySelectorAll(".session-button").forEach(i=>{i.classList.toggle("selected",!a&&i.dataset.session===l)}),t.querySelectorAll(".workspace-button").forEach(i=>{i.classList.toggle("selected",i.dataset.workspace===a)}),t.querySelectorAll(".workspace-session-button").forEach(i=>{i.classList.toggle("selected",i.dataset.workspace===a&&i.dataset.session===l)})}function u(d){const{session:l,workspace:a}=d;s.textContent=l?`Selected: ${l}`:"No session selected",n.textContent=a?`Selected: ${a}`:"No workspace selected",m(d)}async function h(){try{const d=await de();t.innerHTML=ye(d);const l=t.querySelector("#new-workspace");l==null||l.addEventListener("click",async()=>{await r()}),t.querySelectorAll(".session-button").forEach(a=>{a.addEventListener("click",async()=>{const i=a.dataset.session||"";i&&await c(i,null)})}),t.querySelectorAll(".workspace-button").forEach(a=>{a.addEventListener("click",()=>{const i=a.dataset.workspace||"",f=d.workspaces.find(y=>y.name===i);f&&g(f)})}),t.querySelectorAll(".workspace-session-button").forEach(a=>{a.addEventListener("click",async()=>{const i=a.dataset.session||"",f=a.dataset.workspace||"";!i||!f||await c(i,f)})}),m(o())}catch(d){t.innerHTML=`
        <p class="navigation-empty">
          Unable to load navigation: ${p(String(d))}
        </p>
      `}}return{refresh:h,renderSelection:u}}function Se(e){const t=(e??"").replace(/```[\s\S]*?(```|$)|`[^`\n]+`/g,"");return new Set([...t.matchAll(/\[(\d+)\]/g)].map(s=>Number(s[1])))}function x(e){var n;const t=Se(e.answer),s=((n=e.evidence)==null?void 0:n.results)??[];return{cited:s.filter(o=>t.has(o.rank)),uncited:s.filter(o=>!t.has(o.rank))}}function ee(e,t){return`${e} ${t}${e===1?"":"s"}`}function qe(e,t){const s=Math.floor((t.getTime()-Date.parse(e))/6e4);if(!Number.isFinite(s))return"";if(s<2)return"just now";if(s<60)return`${s} minutes ago`;const n=Math.floor(s/60);return n<48?`${ee(n,"hour")} ago`:`${Math.floor(n/24)} days ago`}function Le(e){const t=/^(\d{4})-(\d{2})-(\d{2})/.exec(e.published??"");if(!t)return"date unknown";const s="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[Number(t[2])-1];return s?`${Number(t[3])} ${s} ${t[1]}`:"date unknown"}function Ne(e,t){var c,g;const s=((c=e.evidence)==null?void 0:c.results)??[],n=e.retrieval;if(s.length===0)return n!=null&&n.web_status?"No web sources found":e.mode==="ai_only"||(n==null?void 0:n.status)!=="needs_clarification"&&(n==null?void 0:n.status)!=="insufficient_context"&&((g=e.intent)==null?void 0:g.route)!=="about_app"?"From the model's own knowledge, no sources used":"";const o=[ee(s.length,"source")];e.mode!=="web_only"&&o.push(`${x(e).cited.length} cited`);const r=n!=null&&n.fetched_at?qe(n.fetched_at,t):"";return r&&o.push(`searched ${r}`),o.join(" · ")}function Ee(e){var n;const t=e.retrieval,s=[];return t!=null&&t.understood_as&&s.push(`Understood as: ${t.understood_as}`),t!=null&&t.searched_for&&s.push(`Spelling corrected. Searched for: ${t.searched_for}`),(t==null?void 0:t.web_status)==="stale"&&s.push("A new search was not possible, so these are older saved results."),s.push(...(t==null?void 0:t.warnings)??[]),e.mode==="integrated"&&(((n=e.evidence)==null?void 0:n.results)??[]).length>0&&x(e).cited.length===0&&s.push("The answer cites none of its sources. Check its claims."),s}function Te(e,t){const{details:s}=e;if(!s)return null;const{web:n,route:o,understood_as:r}=s;return{ok:!0,mode:"integrated",query:"",session:t,workspace:null,answer:e.content,evidence:{results:s.sources},accounting:null,intent:{route:o??"",reason:""},retrieval:{status:o==="needs_clarification"?o:"used",reason:null,web_status:n?n.status??"used":null,searched_for:n==null?void 0:n.searched_for,understood_as:r,fetched_at:n==null?void 0:n.fetched_at,warnings:(n==null?void 0:n.warnings)??[]},elapsed_ms:0,error:null}}function Ae(e){var t;return e.answer?e.answer:((t=e.retrieval)==null?void 0:t.status)==="insufficient_context"?"I can't tell what this refers to. Open the session it belongs to, or ask again with the details.":"No answer returned."}function _e(e){const t=X(e.url),s=p(e.title||"Untitled"),o=[t?new URL(t).hostname.replace(/^www\./,""):e.path||e.source_type||"",t?Le(e):""].filter(Boolean);return`
    <li class="source">
      <span class="source-rank">${e.rank}</span>
      <div class="source-body">
        ${t?`<a class="result-title" href="${b(t)}" target="_blank" rel="noopener noreferrer">${s}</a>`:`<strong class="result-title">${s}</strong>`}
        <div class="source-about">${p(o.join(" · "))}</div>
        ${e.snippet?`<details class="excerpt"><summary>Excerpt</summary><p>${p(e.snippet)}</p></details>`:""}
      </div>
    </li>
  `}function I(e){return`<ul class="source-list">${e.map(_e).join("")}</ul>`}function te(e){const t=Ne(e,new Date);return`
    ${t?`<p class="trust-summary">${p(t)}</p>`:""}
    ${Ee(e).map(s=>`<p class="trust-warning">${p(s)}</p>`).join("")}
  `}function se(e){return`
    <details class="debug">
      <summary>Raw response</summary>
      <pre>${p(JSON.stringify(e,null,2))}</pre>
    </details>
  `}function ne(e){return e.length===0?"":`
    <section class="chat">
      ${e.map(t=>He(t)).join("")}
    </section>
  `}function T(e,t){const s=e==="user";return`
    <article class="message ${s?"user-message":"assistant-message"}">
      <div class="avatar${s?"":" bot"}">${s?"●":"◎"}</div>
      <div class="message-body">
        <div class="message-label${s?"":" assistant-label"}">${s?"You":"Local AI Search"}</div>
        ${t}
      </div>
    </article>
  `}function oe(e){var n;const{cited:t,uncited:s}=x(e);return`
    <div class="answer">${ge(Ae(e),((n=e.evidence)==null?void 0:n.results)??[])}</div>
    ${te(e)}
    ${t.length>0?`<section class="sources"><h3>Sources cited</h3>${I(t)}</section>`:""}
    ${s.length>0?`<details class="sources"><summary>Found but not cited (${s.length})</summary>${I(s)}</details>`:""}
  `}function He(e){return`
    <section class="chat-turn">
      ${T("user",`<p>${p(e.query)}</p>`)}
      ${T("assistant",oe(e.response)+se(e.response))}
    </section>
  `}function Me(e){return e.messages.length===0?`
      <section class="empty-state">
        <h2>Empty session</h2>
        <p>This session does not contain any messages yet.</p>
      </section>
    `:`
    ${e.first>0?`<button type="button" id="earlier-messages" class="earlier-messages">Show earlier messages (${e.first} more)</button>`:""}
    <section class="chat">
      ${e.messages.map(t=>{if(t.role==="user")return T("user",`<p>${p(t.content)}</p>`);const s=Te(t,e.name);return T("assistant",s?oe(s):`<div class="answer">${Z(t.content)}</div>`)}).join("")}
    </section>
  `}function Ce(e){var s;const t=((s=e.evidence)==null?void 0:s.results)??[];return`
    <section class="search-results">
      <h2>${p(e.query)}</h2>
      ${te(e)}
      ${I(t)}
      ${se(e)}
    </section>
  `}function je(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,state:r,setBusy:c,setResourceSelection:g,getLoadedSessionHtml:m,refreshNavigation:u}=e;let h=!1;async function d(l){var B,D,Q;l.preventDefault();const a=r.selection.session,i=r.selection.workspace,f=n.value.trim(),y=r.mode;if(!f||h)return;const w=()=>`${m()}${ne(o)}`,E=y==="web_only"?"":w();h=!0,c(!0),s.hidden=!0,t.innerHTML=`${E}${ve(f)}`,(B=t.lastElementChild)==null||B.scrollIntoView({block:"end"});const k=t.lastElementChild;try{const $=await pe(f,y,a,i);if(!(k!=null&&k.isConnected)){await u();return}if(g({session:$.session,workspace:$.workspace}),n.value="",$.mode==="web_only"){t.innerHTML=Ce($);return}o.push({query:f,response:$}),t.innerHTML=w();const V=t.querySelectorAll(".chat-turn");(D=V[V.length-1])==null||D.scrollIntoView({block:"start"}),await u()}catch($){k!=null&&k.isConnected&&(t.innerHTML=`${E}${W($ instanceof Error?$.message:"Unknown error")}`,(Q=t.lastElementChild)==null||Q.scrollIntoView({block:"end"}))}finally{h=!1,c(!1)}}return{submit:d}}function Ie(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,setResourceSelection:r,setLoadedSessionHtml:c}=e;function g(){const l=window.prompt("New session name:"),a=l==null?void 0:l.trim();a&&(m+=1,r({session:a,workspace:null}),o.length=0,c(""),t.innerHTML="",s.hidden=!1,n.value="",n.focus())}let m=0;async function u(l,a){var f;const i=++m;r({session:l,workspace:a}),o.length=0,c(""),t.innerHTML="",s.hidden=!0,n.value="";try{const y=await K(l);if(i!==m)return;h(y,i),(f=t.lastElementChild)==null||f.scrollIntoView({block:"end"})}catch(y){i===m&&(t.innerHTML=W(y instanceof Error?y.message:"Unable to load session"))}}function h(l,a){const i=Me(l);c(i),t.innerHTML=`${i}${ne(o)}`,d={history:l,request:a}}let d=null;return t.addEventListener("click",async l=>{const a=l.target instanceof Element?l.target.closest("#earlier-messages"):null;if(!a||!d)return;const{history:i,request:f}=d;a.disabled=!0;try{const y=await K(i.name,i.first);if(f!==m||!a.isConnected||t.querySelector(".loading")){a.disabled=!1;return}const w=t.closest(".conversation"),E=w?w.scrollHeight-w.scrollTop:0;h({...i,first:y.first,messages:[...y.messages,...i.messages]},f),w&&(w.scrollTop=w.scrollHeight-E)}catch{a.disabled=!1,a.textContent="Could not load earlier messages. Try again"}}),{startNew:g,open:u}}function We(e){const{output:t,emptyState:s,chatTurns:n,setResourceSelection:o,setLoadedSessionHtml:r,refreshNavigation:c}=e;function g(u){o({session:null,workspace:u.name}),n.length=0,r(""),t.innerHTML=ke(u),s.hidden=!0}async function m(){const u=window.prompt("New workspace name:"),h=u==null?void 0:u.trim();if(h)try{const d=await fe(h);await c(),g(d)}catch(d){t.innerHTML=W(d instanceof Error?d.message:"Unable to create workspace"),s.hidden=!0}}return{create:m,open:g}}const H=document.querySelector("#app");if(!H)throw new Error("missing #app");H.innerHTML=`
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
        <button type="submit">Ask</button>
      </form>

      <p class="privacy-note">Answers are written on this computer. Web searches are sent to search services.</p>
    </footer>
  </section>
`;const O=document.querySelector("#query-form"),R=document.querySelector("#session-list"),re=document.querySelector("#selected-session"),ae=document.querySelector("#selected-workspace"),ie=document.querySelector("#new-session"),M=document.querySelector("#query"),A=document.querySelector("#mode"),C=document.querySelector("#output"),j=document.querySelector("#empty-state");if(!O||!R||!re||!ae||!ie||!M||!A||!C||!j)throw new Error("missing UI elements");const v={selection:{session:null,workspace:null},mode:"integrated"},U=[];let P="";const ce=new URLSearchParams(window.location.search),Y=ce.get("query"),L=ce.get("mode");function F(e){v.selection={session:e.session,workspace:e.workspace},N.renderSelection(v.selection)}const le=Ie({output:C,emptyState:j,queryInput:M,chatTurns:U,setResourceSelection:F,setLoadedSessionHtml:e=>{P=e}}),N=be({sessionList:R,selectedSession:re,selectedWorkspace:ae,getResourceSelection:()=>v.selection,createWorkspace:()=>z.create(),openSession:(e,t)=>le.open(e,t),openWorkspace:e=>{z.open(e)}}),z=We({output:C,emptyState:j,chatTurns:U,setResourceSelection:F,setLoadedSessionHtml:e=>{P=e},refreshNavigation:N.refresh}),G=O.querySelector("button"),xe=je({setBusy:e=>{G&&(G.disabled=e)},output:C,emptyState:j,queryInput:M,chatTurns:U,state:v,setResourceSelection:F,getLoadedSessionHtml:()=>P,refreshNavigation:N.refresh}),S=H.querySelector(".app-shell"),q=H.querySelector("#toggle-navigation");function J(e){S==null||S.classList.toggle("navigation-open",e),q==null||q.setAttribute("aria-expanded",String(e))}q==null||q.addEventListener("click",()=>{J(!(S!=null&&S.classList.contains("navigation-open")))});R.addEventListener("click",e=>{e.target instanceof Element&&e.target.closest("button")&&J(!1)});ie.addEventListener("click",()=>{J(!1),le.startNew()});A.addEventListener("change",()=>{v.mode=A.value});O.addEventListener("submit",async e=>{await xe.submit(e)});Y&&(M.value=Y);(L==="integrated"||L==="ai_only"||L==="web_only")&&(v.mode=L,A.value=L);N.renderSelection(v.selection);N.refresh();
