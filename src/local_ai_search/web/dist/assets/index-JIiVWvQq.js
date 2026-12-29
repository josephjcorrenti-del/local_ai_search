(function(){const t=document.createElement("link").relList;if(t&&t.supports&&t.supports("modulepreload"))return;for(const o of document.querySelectorAll('link[rel="modulepreload"]'))n(o);new MutationObserver(o=>{for(const r of o)if(r.type==="childList")for(const c of r.addedNodes)c.tagName==="LINK"&&c.rel==="modulepreload"&&n(c)}).observe(document,{childList:!0,subtree:!0});function s(o){const r={};return o.integrity&&(r.integrity=o.integrity),o.referrerPolicy&&(r.referrerPolicy=o.referrerPolicy),o.crossOrigin==="use-credentials"?r.credentials="include":o.crossOrigin==="anonymous"?r.credentials="omit":r.credentials="same-origin",r}function n(o){if(o.ep)return;o.ep=!0;const r=s(o);fetch(o.href,r)}})();function de(e){if(typeof e!="object"||e===null)return!1;const t=e;return t.ok===!1&&typeof t.error=="object"&&t.error!==null&&typeof t.error.type=="string"&&typeof t.error.message=="string"}async function _(e,t){const s=await fetch(e,t);let n;try{n=await s.json()}catch{throw new Error(s.ok?"The server returned an invalid response.":`Request failed with status ${s.status}.`)}if(!s.ok)throw de(n)?new Error(n.error.message):new Error(`Request failed with status ${s.status}.`);return n}function pe(){return _("/api/v1/navigation")}function fe(e,t,s,n){return _("/api/v1/query",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:e,mode:t,session:s||null,workspace:n||null})})}function z(e,t){const s=t===void 0?"":`?before=${t}`;return _(`/api/v1/sessions/${encodeURIComponent(e)}${s}`)}async function he(e){return(await _("/api/v1/workspaces",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:e})})).workspace}function d(e){return e.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;")}function $(e){return d(e)}function Z(e){return e&&/^https?:\/\//i.test(e)?e:null}function K(e){return/^https:\/\/[a-z]+\.(wikimedia|wikipedia)\.org\//.test(e)?e:null}function me(e){const t=e.flatMap(s=>{const n=K(s.image),o=K(s.page);if(!n||!o)return[];const r=Number(s.width)>0&&Number(s.height)>0?` width="${Number(s.width)}" height="${Number(s.height)}"`:"",c=[s.maker,s.license].filter(Boolean).join(", ");return`
      <figure class="picture">
        <a href="${$(o)}" target="_blank" rel="noopener noreferrer">
          <img src="${$(n)}" alt="${$(s.file||s.title)}"${r} loading="lazy" referrerpolicy="no-referrer">
        </a>
        <figcaption>${d(s.title)}<small>${d(c)}</small></figcaption>
      </figure>
    `});return t.length>0?`<div class="pictures">${t.join("")}</div>`:""}function ge(e,t){return d(e).split(/(`[^`]+`)/).map(s=>/^`[^`]+`$/.test(s)?`<code>${s.slice(1,-1)}</code>`:t(s.replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>"))).join("")}const we=/^(\s*)([-*\u2022]|\d{1,3}[.)])\s+(.*)$/;function ee(e,t=s=>s){const s=u=>ge(u,t),n=[],o=[];let r=[],c=null;function g(){r.length>0&&(n.push(`<p>${r.map(s).join("<br>")}</p>`),r=[])}function h(u=-1){var m;for(;o.length>0&&o[o.length-1].indent>u;)n.push(`</li></${(m=o.pop())==null?void 0:m.tag}>`)}for(const u of e.split(`
`)){if(u.trim().startsWith("```")){c?(n.push(`<pre class="code"><code>${d(c.join(`
`))}</code></pre>`),c=null):(g(),h(),c=[]);continue}if(c){c.push(u);continue}const m=we.exec(u);if(m){g();const l=m[1].length,i=/\d/.test(m[2]),a=i?"ol":"ul";h(l);const f=o[o.length-1];f&&f.indent===l&&f.tag===a?n.push("</li>"):(f&&f.indent===l&&h(l-1),n.push(`<${a}>`),o.push({indent:l,tag:a}));const w=i?` value="${parseInt(m[2],10)}"`:"";n.push(`<li${w}>${s(m[3])}`);continue}if(!u.trim()){g();continue}if(o.length>0&&/^\s/.test(u)){n.push(`<br>${s(u.trim())}`);continue}h();const p=/^#{1,6}\s+(.*)$/.exec(u);p?(g(),n.push(`<p><strong>${s(p[1].replaceAll("**",""))}</strong></p>`)):r.push(u)}return c&&n.push(`<pre class="code"><code>${d(c.join(`
`))}</code></pre>`),g(),h(),n.join("")}function ye(e,t){const s=new Map(t.map(n=>[n.rank,Z(n.url)]));return ee(e,n=>n.replace(/\[(\d+)\]/g,(o,r)=>{const c=s.get(Number(r));return c?`<a class="evidence-reference" href="${$(c)}" target="_blank" rel="noopener noreferrer" aria-label="Open source ${r}">${o}</a>`:o}))}function $e(e){return`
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
      ${ke(e.workspaces)}
    </section>

    <section class="navigation-group session-navigation">
      <h2>Sessions</h2>
      ${ve(e.sessions)}
    </section>
  `}function ve(e){return e.length===0?`
      <p class="navigation-empty">No sessions</p>
    `:e.map(t=>`
        <button
          type="button"
          class="session-button"
          data-session="${$(t.name)}"
        >
          ${d(t.name)}
        </button>
      `).join("")}function ke(e){return e.length===0?`
      <p class="navigation-empty">No workspaces</p>
    `:e.map(t=>`
        <section class="workspace-node">
          <button
            type="button"
            class="workspace-button"
            data-workspace="${$(t.name)}"
          >
            ${d(t.name)}
          </button>

          <div class="workspace-children">
            ${t.sessions.map(s=>`
                  <button
                    type="button"
                    class="workspace-session-button"
                    data-workspace="${$(t.name)}"
                    data-session="${$(s.name)}"
                  >
                    ${d(s.name)}
                  </button>
                `).join("")}

            ${t.files.map(s=>`
                  <div class="workspace-file">
                    ${d(s.path)}
                  </div>
                `).join("")}
          </div>
        </section>
      `).join("")}function be(e){return`
    <p class="pending-question">${d(e)}</p>
    <section class="loading">
      <div class="spinner"></div>
      <p>Working... this can take half a minute.</p>
    </section>
  `}function W(e){return`
    <section class="error-card">
      <h2>That didn't work</h2>
      <p>${d(e)}</p>
    </section>
  `}function Se(e){const t=e.sessions.length>0?`
        <section class="workspace-overview-section">
          <h2>Sessions</h2>
          <ul>
            ${e.sessions.map(o=>`
                  <li>${d(o.name)}</li>
                `).join("")}
          </ul>
        </section>
      `:"",s=e.files.length>0?`
        <section class="workspace-overview-section">
          <h2>Files</h2>
          <ul class="workspace-file-list">
            ${e.files.map(o=>`
                  <li>${d(o.path)}</li>
                `).join("")}
          </ul>
        </section>
      `:"",n=e.sessions.length===0&&e.files.length===0?"<p>This workspace does not contain any sessions or files.</p>":"";return`
    <section class="workspace-overview">
      <h1>${d(e.name)}</h1>
      ${t}
      ${s}
      ${n}
    </section>
  `}function qe(e){const{sessionList:t,selectedSession:s,selectedWorkspace:n,getResourceSelection:o,createWorkspace:r,openSession:c,openWorkspace:g}=e;function h(p){const{session:l,workspace:i}=p;t.querySelectorAll(".session-button").forEach(a=>{a.classList.toggle("selected",!i&&a.dataset.session===l)}),t.querySelectorAll(".workspace-button").forEach(a=>{a.classList.toggle("selected",a.dataset.workspace===i)}),t.querySelectorAll(".workspace-session-button").forEach(a=>{a.classList.toggle("selected",a.dataset.workspace===i&&a.dataset.session===l)})}function u(p){const{session:l,workspace:i}=p;s.textContent=l?`Selected: ${l}`:"No session selected",n.textContent=i?`Selected: ${i}`:"No workspace selected",h(p)}async function m(){try{const p=await pe();t.innerHTML=$e(p);const l=t.querySelector("#new-workspace");l==null||l.addEventListener("click",async()=>{await r()}),t.querySelectorAll(".session-button").forEach(i=>{i.addEventListener("click",async()=>{const a=i.dataset.session||"";a&&await c(a,null)})}),t.querySelectorAll(".workspace-button").forEach(i=>{i.addEventListener("click",()=>{const a=i.dataset.workspace||"",f=p.workspaces.find(w=>w.name===a);f&&g(f)})}),t.querySelectorAll(".workspace-session-button").forEach(i=>{i.addEventListener("click",async()=>{const a=i.dataset.session||"",f=i.dataset.workspace||"";!a||!f||await c(a,f)})}),h(o())}catch(p){t.innerHTML=`
        <p class="navigation-empty">
          Unable to load navigation: ${d(String(p))}
        </p>
      `}}return{refresh:m,renderSelection:u}}function Le(e){const t=(e??"").replace(/```[\s\S]*?(```|$)|`[^`\n]+`/g,"");return new Set([...t.matchAll(/\[(\d+)\]/g)].map(s=>Number(s[1])))}function x(e){var n;const t=Le(e.answer),s=((n=e.evidence)==null?void 0:n.results)??[];return{cited:s.filter(o=>t.has(o.rank)),uncited:s.filter(o=>!t.has(o.rank))}}function te(e,t){return`${e} ${t}${e===1?"":"s"}`}function Ne(e,t){const s=Math.floor((t.getTime()-Date.parse(e))/6e4);if(!Number.isFinite(s))return"";if(s<2)return"just now";if(s<60)return`${s} minutes ago`;const n=Math.floor(s/60);return n<48?`${te(n,"hour")} ago`:`${Math.floor(n/24)} days ago`}function Ee(e){const t=/^(\d{4})-(\d{2})-(\d{2})/.exec(e.published??"");if(!t)return"date unknown";const s="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[Number(t[2])-1];return s?`${Number(t[3])} ${s} ${t[1]}`:"date unknown"}function Te(e,t){var c,g,h,u;const s=((c=e.evidence)==null?void 0:c.results)??[],n=e.retrieval;if(s.length===0)return(h=(g=e.evidence)==null?void 0:g.pictures)!=null&&h.length?"Free pictures from Wikipedia":n!=null&&n.web_status?"No web sources found":e.mode==="ai_only"||(n==null?void 0:n.status)!=="needs_clarification"&&(n==null?void 0:n.status)!=="insufficient_context"&&((u=e.intent)==null?void 0:u.route)!=="about_app"?"From the model's own knowledge, no sources used":"";const o=[te(s.length,"source")];e.mode!=="web_only"&&o.push(`${x(e).cited.length} cited`);const r=n!=null&&n.fetched_at?Ne(n.fetched_at,t):"";return r&&o.push(`searched ${r}`),o.join(" · ")}function Ae(e){var n;const t=e.retrieval,s=[];return t!=null&&t.understood_as&&s.push(`Understood as: ${t.understood_as}`),t!=null&&t.searched_for&&s.push(`Spelling corrected. Searched for: ${t.searched_for}`),(t==null?void 0:t.web_status)==="stale"&&s.push("A new search was not possible, so these are older saved results."),s.push(...(t==null?void 0:t.warnings)??[]),e.mode==="integrated"&&(((n=e.evidence)==null?void 0:n.results)??[]).length>0&&x(e).cited.length===0&&s.push("The answer cites none of its sources. Check its claims."),s}function _e(e,t){const{details:s}=e;if(!s)return null;const{web:n,route:o,understood_as:r}=s;return{ok:!0,mode:"integrated",query:"",session:t,workspace:null,answer:e.content,evidence:{results:s.sources,pictures:s.pictures},accounting:null,intent:{route:o??"",reason:""},retrieval:{status:o==="needs_clarification"?o:"used",reason:null,web_status:n?n.status??"used":null,searched_for:n==null?void 0:n.searched_for,understood_as:r,fetched_at:n==null?void 0:n.fetched_at,warnings:(n==null?void 0:n.warnings)??[]},elapsed_ms:0,error:null}}function Me(e){var t;return e.answer?e.answer:((t=e.retrieval)==null?void 0:t.status)==="insufficient_context"?"I can't tell what this refers to. Open the session it belongs to, or ask again with the details.":"No answer returned."}function je(e){const t=Z(e.url),s=d(e.title||"Untitled"),o=[t?new URL(t).hostname.replace(/^www\./,""):e.path||e.source_type||"",t?Ee(e):""].filter(Boolean);return`
    <li class="source">
      <span class="source-rank">${e.rank}</span>
      <div class="source-body">
        ${t?`<a class="result-title" href="${$(t)}" target="_blank" rel="noopener noreferrer">${s}</a>`:`<strong class="result-title">${s}</strong>`}
        <div class="source-about">${d(o.join(" · "))}</div>
        ${e.snippet?`<details class="excerpt"><summary>Excerpt</summary><p>${d(e.snippet)}</p></details>`:""}
      </div>
    </li>
  `}function I(e){return`<ul class="source-list">${e.map(je).join("")}</ul>`}function se(e){const t=Te(e,new Date);return`
    ${t?`<p class="trust-summary">${d(t)}</p>`:""}
    ${Ae(e).map(s=>`<p class="trust-warning">${d(s)}</p>`).join("")}
  `}function ne(e){return`
    <details class="debug">
      <summary>Raw response</summary>
      <pre>${d(JSON.stringify(e,null,2))}</pre>
    </details>
  `}function oe(e){return e.length===0?"":`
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
  `}function re(e){var n,o;const{cited:t,uncited:s}=x(e);return`
    <div class="answer">${ye(Me(e),((n=e.evidence)==null?void 0:n.results)??[])}</div>
    ${me(((o=e.evidence)==null?void 0:o.pictures)??[])}
    ${se(e)}
    ${t.length>0?`<section class="sources"><h3>Sources cited</h3>${I(t)}</section>`:""}
    ${s.length>0?`<details class="sources"><summary>Found but not cited (${s.length})</summary>${I(s)}</details>`:""}
  `}function He(e){return`
    <section class="chat-turn">
      ${T("user",`<p>${d(e.query)}</p>`)}
      ${T("assistant",re(e.response)+ne(e.response))}
    </section>
  `}function Ce(e){return e.messages.length===0?`
      <section class="empty-state">
        <h2>Empty session</h2>
        <p>This session does not contain any messages yet.</p>
      </section>
    `:`
    ${e.first>0?`<button type="button" id="earlier-messages" class="earlier-messages">Show earlier messages (${e.first} more)</button>`:""}
    <section class="chat">
      ${e.messages.map(t=>{if(t.role==="user")return T("user",`<p>${d(t.content)}</p>`);const s=_e(t,e.name);return T("assistant",s?re(s):`<div class="answer">${ee(t.content)}</div>`)}).join("")}
    </section>
  `}function Ie(e){var s;const t=((s=e.evidence)==null?void 0:s.results)??[];return`
    <section class="search-results">
      <h2>${d(e.query)}</h2>
      ${se(e)}
      ${I(t)}
      ${ne(e)}
    </section>
  `}function We(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,state:r,setBusy:c,setResourceSelection:g,getLoadedSessionHtml:h,refreshNavigation:u}=e;let m=!1;async function p(l){var J,D,Q;l.preventDefault();const i=r.selection.session,a=r.selection.workspace,f=n.value.trim(),w=r.mode;if(!f||m)return;const y=()=>`${h()}${oe(o)}`,E=w==="web_only"?"":y();m=!0,c(!0),s.hidden=!0,t.innerHTML=`${E}${be(f)}`,(J=t.lastElementChild)==null||J.scrollIntoView({block:"end"});const b=t.lastElementChild;try{const v=await fe(f,w,i,a);if(!(b!=null&&b.isConnected)){await u();return}if(g({session:v.session,workspace:v.workspace}),n.value="",v.mode==="web_only"){t.innerHTML=Ie(v);return}o.push({query:f,response:v}),t.innerHTML=y();const V=t.querySelectorAll(".chat-turn");(D=V[V.length-1])==null||D.scrollIntoView({block:"start"}),await u()}catch(v){b!=null&&b.isConnected&&(t.innerHTML=`${E}${W(v instanceof Error?v.message:"Unknown error")}`,(Q=t.lastElementChild)==null||Q.scrollIntoView({block:"end"}))}finally{m=!1,c(!1)}}return{submit:p}}function xe(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,setResourceSelection:r,setLoadedSessionHtml:c}=e;function g(){const l=window.prompt("New session name:"),i=l==null?void 0:l.trim();i&&(h+=1,r({session:i,workspace:null}),o.length=0,c(""),t.innerHTML="",s.hidden=!1,n.value="",n.focus())}let h=0;async function u(l,i){var f;const a=++h;r({session:l,workspace:i}),o.length=0,c(""),t.innerHTML="",s.hidden=!0,n.value="";try{const w=await z(l);if(a!==h)return;m(w,a),(f=t.lastElementChild)==null||f.scrollIntoView({block:"end"})}catch(w){a===h&&(t.innerHTML=W(w instanceof Error?w.message:"Unable to load session"))}}function m(l,i){const a=Ce(l);c(a),t.innerHTML=`${a}${oe(o)}`,p={history:l,request:i}}let p=null;return t.addEventListener("click",async l=>{const i=l.target instanceof Element?l.target.closest("#earlier-messages"):null;if(!i||!p)return;const{history:a,request:f}=p;i.disabled=!0;try{const w=await z(a.name,a.first);if(f!==h||!i.isConnected||t.querySelector(".loading")){i.disabled=!1;return}const y=t.closest(".conversation"),E=y?y.scrollHeight-y.scrollTop:0;m({...a,first:w.first,messages:[...w.messages,...a.messages]},f),y&&(y.scrollTop=y.scrollHeight-E)}catch{i.disabled=!1,i.textContent="Could not load earlier messages. Try again"}}),{startNew:g,open:u}}function Oe(e){const{output:t,emptyState:s,chatTurns:n,setResourceSelection:o,setLoadedSessionHtml:r,refreshNavigation:c}=e;function g(u){o({session:null,workspace:u.name}),n.length=0,r(""),t.innerHTML=Se(u),s.hidden=!0}async function h(){const u=window.prompt("New workspace name:"),m=u==null?void 0:u.trim();if(m)try{const p=await he(m);await c(),g(p)}catch(p){t.innerHTML=W(p instanceof Error?p.message:"Unable to create workspace"),s.hidden=!0}}return{create:h,open:g}}const M=document.querySelector("#app");if(!M)throw new Error("missing #app");M.innerHTML=`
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
`;const O=document.querySelector("#query-form"),R=document.querySelector("#session-list"),ie=document.querySelector("#selected-session"),ae=document.querySelector("#selected-workspace"),ce=document.querySelector("#new-session"),j=document.querySelector("#query"),A=document.querySelector("#mode"),H=document.querySelector("#output"),C=document.querySelector("#empty-state");if(!O||!R||!ie||!ae||!ce||!j||!A||!H||!C)throw new Error("missing UI elements");const k={selection:{session:null,workspace:null},mode:"integrated"},U=[];let P="";const le=new URLSearchParams(window.location.search),Y=le.get("query"),L=le.get("mode");function F(e){k.selection={session:e.session,workspace:e.workspace},N.renderSelection(k.selection)}const ue=xe({output:H,emptyState:C,queryInput:j,chatTurns:U,setResourceSelection:F,setLoadedSessionHtml:e=>{P=e}}),N=qe({sessionList:R,selectedSession:ie,selectedWorkspace:ae,getResourceSelection:()=>k.selection,createWorkspace:()=>G.create(),openSession:(e,t)=>ue.open(e,t),openWorkspace:e=>{G.open(e)}}),G=Oe({output:H,emptyState:C,chatTurns:U,setResourceSelection:F,setLoadedSessionHtml:e=>{P=e},refreshNavigation:N.refresh}),X=O.querySelector("button"),Re=We({setBusy:e=>{X&&(X.disabled=e)},output:H,emptyState:C,queryInput:j,chatTurns:U,state:k,setResourceSelection:F,getLoadedSessionHtml:()=>P,refreshNavigation:N.refresh}),S=M.querySelector(".app-shell"),q=M.querySelector("#toggle-navigation");function B(e){S==null||S.classList.toggle("navigation-open",e),q==null||q.setAttribute("aria-expanded",String(e))}q==null||q.addEventListener("click",()=>{B(!(S!=null&&S.classList.contains("navigation-open")))});R.addEventListener("click",e=>{e.target instanceof Element&&e.target.closest("button")&&B(!1)});ce.addEventListener("click",()=>{B(!1),ue.startNew()});A.addEventListener("change",()=>{k.mode=A.value});O.addEventListener("submit",async e=>{await Re.submit(e)});Y&&(j.value=Y);(L==="integrated"||L==="ai_only"||L==="web_only")&&(k.mode=L,A.value=L);N.renderSelection(k.selection);N.refresh();
