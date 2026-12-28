(function(){const s=document.createElement("link").relList;if(s&&s.supports&&s.supports("modulepreload"))return;for(const o of document.querySelectorAll('link[rel="modulepreload"]'))n(o);new MutationObserver(o=>{for(const r of o)if(r.type==="childList")for(const i of r.addedNodes)i.tagName==="LINK"&&i.rel==="modulepreload"&&n(i)}).observe(document,{childList:!0,subtree:!0});function t(o){const r={};return o.integrity&&(r.integrity=o.integrity),o.referrerPolicy&&(r.referrerPolicy=o.referrerPolicy),o.crossOrigin==="use-credentials"?r.credentials="include":o.crossOrigin==="anonymous"?r.credentials="omit":r.credentials="same-origin",r}function n(o){if(o.ep)return;o.ep=!0;const r=t(o);fetch(o.href,r)}})();function ae(e){if(typeof e!="object"||e===null)return!1;const s=e;return s.ok===!1&&typeof s.error=="object"&&s.error!==null&&typeof s.error.type=="string"&&typeof s.error.message=="string"}async function E(e,s){const t=await fetch(e,s);let n;try{n=await t.json()}catch{throw new Error(t.ok?"The server returned an invalid response.":`Request failed with status ${t.status}.`)}if(!t.ok)throw ae(n)?new Error(n.error.message):new Error(`Request failed with status ${t.status}.`);return n}function ie(){return E("/api/v1/navigation")}function ce(e,s,t,n){return E("/api/v1/query",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:e,mode:s,session:t||null,workspace:n||null})})}function le(e){return E(`/api/v1/sessions/${encodeURIComponent(e)}`)}async function ue(e){return(await E("/api/v1/workspaces",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:e})})).workspace}function d(e){return e.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;")}function b(e){return d(e)}function z(e){return e&&/^https?:\/\//i.test(e)?e:null}function de(e,s){return d(e).split(/(`[^`]+`)/).map(t=>/^`[^`]+`$/.test(t)?`<code>${t.slice(1,-1)}</code>`:s(t.replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>"))).join("")}const pe=/^(\s*)([-*\u2022]|\d{1,3}[.)])\s+(.*)$/;function G(e,s=t=>t){const t=a=>de(a,s),n=[],o=[];let r=[],i=null;function h(){r.length>0&&(n.push(`<p>${r.map(t).join("<br>")}</p>`),r=[])}function g(a=-1){var u;for(;o.length>0&&o[o.length-1].indent>a;)n.push(`</li></${(u=o.pop())==null?void 0:u.tag}>`)}for(const a of e.split(`
`)){if(a.trim().startsWith("```")){i?(n.push(`<pre class="code"><code>${d(i.join(`
`))}</code></pre>`),i=null):(h(),g(),i=[]);continue}if(i){i.push(a);continue}const u=pe.exec(a);if(u){h();const f=u[1].length,p=/\d/.test(u[2]),l=p?"ol":"ul";g(f);const m=o[o.length-1];m&&m.indent===f&&m.tag===l?n.push("</li>"):(m&&m.indent===f&&g(f-1),n.push(`<${l}>`),o.push({indent:f,tag:l}));const v=p?` value="${parseInt(u[2],10)}"`:"";n.push(`<li${v}>${t(u[3])}`);continue}if(!a.trim()){h();continue}if(o.length>0&&/^\s/.test(a)){n.push(`<br>${t(a.trim())}`);continue}g();const c=/^#{1,6}\s+(.*)$/.exec(a);c?(h(),n.push(`<p><strong>${t(c[1].replaceAll("**",""))}</strong></p>`)):r.push(a)}return i&&n.push(`<pre class="code"><code>${d(i.join(`
`))}</code></pre>`),h(),g(),n.join("")}function fe(e,s){const t=new Map(s.map(n=>[n.rank,z(n.url)]));return G(e,n=>n.replace(/\[(\d+)\]/g,(o,r)=>{const i=t.get(Number(r));return i?`<a class="evidence-reference" href="${b(i)}" target="_blank" rel="noopener noreferrer" aria-label="Open source ${r}">${o}</a>`:o}))}function he(e){return`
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
      ${ge(e.workspaces)}
    </section>

    <section class="navigation-group session-navigation">
      <h2>Sessions</h2>
      ${me(e.sessions)}
    </section>
  `}function me(e){return e.length===0?`
      <p class="navigation-empty">No sessions</p>
    `:e.map(s=>`
        <button
          type="button"
          class="session-button"
          data-session="${b(s.name)}"
        >
          ${d(s.name)}
        </button>
      `).join("")}function ge(e){return e.length===0?`
      <p class="navigation-empty">No workspaces</p>
    `:e.map(s=>`
        <section class="workspace-node">
          <button
            type="button"
            class="workspace-button"
            data-workspace="${b(s.name)}"
          >
            ${d(s.name)}
          </button>

          <div class="workspace-children">
            ${s.sessions.map(t=>`
                  <button
                    type="button"
                    class="workspace-session-button"
                    data-workspace="${b(s.name)}"
                    data-session="${b(t.name)}"
                  >
                    ${d(t.name)}
                  </button>
                `).join("")}

            ${s.files.map(t=>`
                  <div class="workspace-file">
                    ${d(t.path)}
                  </div>
                `).join("")}
          </div>
        </section>
      `).join("")}function ye(e){return e.length===0?`
      <section class="empty-state">
        <h2>Empty session</h2>
        <p>This session does not contain any messages yet.</p>
      </section>
    `:`
    <section class="chat">
      ${e.map(s=>`
            <article class="message ${s.role==="user"?"user-message":"assistant-message"}">
              <div class="avatar">${s.role==="user"?"●":"◎"}</div>
              <div class="message-body">
                <div class="message-label">
                  ${s.role==="user"?"You":"Local AI Search"}
                </div>
                <div class="answer">${G(s.content)}</div>
              </div>
            </article>
          `).join("")}
    </section>
  `}function we(e){return`
    <p class="pending-question">${d(e)}</p>
    <section class="loading">
      <div class="spinner"></div>
      <p>Working... this can take half a minute.</p>
    </section>
  `}function _(e){return`
    <section class="error-card">
      <h2>That didn't work</h2>
      <p>${d(e)}</p>
    </section>
  `}function ve(e){const s=e.sessions.length>0?`
        <section class="workspace-overview-section">
          <h2>Sessions</h2>
          <ul>
            ${e.sessions.map(o=>`
                  <li>${d(o.name)}</li>
                `).join("")}
          </ul>
        </section>
      `:"",t=e.files.length>0?`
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
      ${s}
      ${t}
      ${n}
    </section>
  `}function $e(e){const{sessionList:s,selectedSession:t,selectedWorkspace:n,getResourceSelection:o,createWorkspace:r,openSession:i,openWorkspace:h}=e;function g(c){const{session:f,workspace:p}=c;s.querySelectorAll(".session-button").forEach(l=>{l.classList.toggle("selected",!p&&l.dataset.session===f)}),s.querySelectorAll(".workspace-button").forEach(l=>{l.classList.toggle("selected",l.dataset.workspace===p)}),s.querySelectorAll(".workspace-session-button").forEach(l=>{l.classList.toggle("selected",l.dataset.workspace===p&&l.dataset.session===f)})}function a(c){const{session:f,workspace:p}=c;t.textContent=f?`Selected: ${f}`:"No session selected",n.textContent=p?`Selected: ${p}`:"No workspace selected",g(c)}async function u(){try{const c=await ie();s.innerHTML=he(c);const f=s.querySelector("#new-workspace");f==null||f.addEventListener("click",async()=>{await r()}),s.querySelectorAll(".session-button").forEach(p=>{p.addEventListener("click",async()=>{const l=p.dataset.session||"";l&&await i(l,null)})}),s.querySelectorAll(".workspace-button").forEach(p=>{p.addEventListener("click",()=>{const l=p.dataset.workspace||"",m=c.workspaces.find(v=>v.name===l);m&&h(m)})}),s.querySelectorAll(".workspace-session-button").forEach(p=>{p.addEventListener("click",async()=>{const l=p.dataset.session||"",m=p.dataset.workspace||"";!l||!m||await i(l,m)})}),g(o())}catch(c){s.innerHTML=`
        <p class="navigation-empty">
          Unable to load navigation: ${d(String(c))}
        </p>
      `}}return{refresh:u,renderSelection:a}}function be(e){const s=(e??"").replace(/```[\s\S]*?(```|$)|`[^`\n]+`/g,"");return new Set([...s.matchAll(/\[(\d+)\]/g)].map(t=>Number(t[1])))}function C(e){var n;const s=be(e.answer),t=((n=e.evidence)==null?void 0:n.results)??[];return{cited:t.filter(o=>s.has(o.rank)),uncited:t.filter(o=>!s.has(o.rank))}}function X(e,s){return`${e} ${s}${e===1?"":"s"}`}function ke(e,s){const t=Math.floor((s.getTime()-Date.parse(e))/6e4);if(!Number.isFinite(t))return"";if(t<2)return"just now";if(t<60)return`${t} minutes ago`;const n=Math.floor(t/60);return n<48?`${X(n,"hour")} ago`:`${Math.floor(n/24)} days ago`}function Se(e){const s=/^(\d{4})-(\d{2})-(\d{2})/.exec(e.published??"");if(!s)return"date unknown";const t="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[Number(s[2])-1];return t?`${Number(s[3])} ${t} ${s[1]}`:"date unknown"}function Le(e,s){var i,h;const t=((i=e.evidence)==null?void 0:i.results)??[],n=e.retrieval;if(t.length===0)return n!=null&&n.web_status?"No web sources found":e.mode==="ai_only"||(n==null?void 0:n.status)!=="needs_clarification"&&(n==null?void 0:n.status)!=="insufficient_context"&&((h=e.intent)==null?void 0:h.route)!=="about_app"?"From the model's own knowledge, no sources used":"";const o=[X(t.length,"source")];e.mode!=="web_only"&&o.push(`${C(e).cited.length} cited`);const r=n!=null&&n.fetched_at?ke(n.fetched_at,s):"";return r&&o.push(`searched ${r}`),o.join(" · ")}function qe(e){var n;const s=e.retrieval,t=[];return s!=null&&s.searched_for&&t.push(`Spelling corrected. Searched for: ${s.searched_for}`),(s==null?void 0:s.web_status)==="stale"&&t.push("A new search was not possible, so these are older saved results."),t.push(...(s==null?void 0:s.warnings)??[]),e.mode==="integrated"&&(((n=e.evidence)==null?void 0:n.results)??[]).length>0&&C(e).cited.length===0&&t.push("The answer cites none of its sources. Check its claims."),t}function Ne(e){var s;return e.answer?e.answer:((s=e.retrieval)==null?void 0:s.status)==="insufficient_context"?"I can't tell what this refers to. Open the session it belongs to, or ask again with the details.":"No answer returned."}function Ee(e){const s=z(e.url),t=d(e.title||"Untitled"),o=[s?new URL(s).hostname.replace(/^www\./,""):e.path||e.source_type||"",s?Se(e):""].filter(Boolean);return`
    <li class="source">
      <span class="source-rank">${e.rank}</span>
      <div class="source-body">
        ${s?`<a class="result-title" href="${b(s)}" target="_blank" rel="noopener noreferrer">${t}</a>`:`<strong class="result-title">${t}</strong>`}
        <div class="source-about">${d(o.join(" · "))}</div>
        ${e.snippet?`<details class="excerpt"><summary>Excerpt</summary><p>${d(e.snippet)}</p></details>`:""}
      </div>
    </li>
  `}function j(e){return`<ul class="source-list">${e.map(Ee).join("")}</ul>`}function Z(e){const s=Le(e,new Date);return`
    ${s?`<p class="trust-summary">${d(s)}</p>`:""}
    ${qe(e).map(t=>`<p class="trust-warning">${d(t)}</p>`).join("")}
  `}function ee(e){return`
    <details class="debug">
      <summary>Raw response</summary>
      <pre>${d(JSON.stringify(e,null,2))}</pre>
    </details>
  `}function Ae(e){return e.length===0?"":`
    <section class="chat">
      ${e.map(s=>Te(s)).join("")}
    </section>
  `}function Te(e){var o;const{response:s}=e,{cited:t,uncited:n}=C(s);return`
    <section class="chat-turn">
      <article class="message user-message">
        <div class="avatar">●</div>
        <div class="message-body">
          <div class="message-label">You</div>
          <p>${d(e.query)}</p>
        </div>
      </article>

      <article class="message assistant-message">
        <div class="avatar bot">◎</div>
        <div class="message-body">
          <div class="message-label assistant-label">Local AI Search</div>
          <div class="answer">${fe(Ne(s),((o=s.evidence)==null?void 0:o.results)??[])}</div>
          ${Z(s)}
          ${t.length>0?`<section class="sources"><h3>Sources cited</h3>${j(t)}</section>`:""}
          ${n.length>0?`<details class="sources"><summary>Found but not cited (${n.length})</summary>${j(n)}</details>`:""}
          ${ee(s)}
        </div>
      </article>
    </section>
  `}function He(e){var t;const s=((t=e.evidence)==null?void 0:t.results)??[];return`
    <section class="search-results">
      <h2>${d(e.query)}</h2>
      ${Z(e)}
      ${j(s)}
      ${ee(e)}
    </section>
  `}function Me(e){const{output:s,emptyState:t,queryInput:n,chatTurns:o,state:r,setBusy:i,setResourceSelection:h,getLoadedSessionHtml:g,refreshNavigation:a}=e;let u=!1;async function c(f){var J,B,D;f.preventDefault();const p=r.selection.session,l=r.selection.workspace,m=n.value.trim(),v=r.mode;if(!m||u)return;const P=()=>`${g()}${Ae(o)}`,F=v==="web_only"?"":P();u=!0,i(!0),t.hidden=!0,s.innerHTML=`${F}${we(m)}`,(J=s.lastElementChild)==null||J.scrollIntoView({block:"end"});const $=s.lastElementChild;try{const y=await ce(m,v,p,l);if(!($!=null&&$.isConnected)){await a();return}if(h({session:y.session,workspace:y.workspace}),n.value="",y.mode==="web_only"){s.innerHTML=He(y);return}o.push({query:m,response:y}),s.innerHTML=P();const Q=s.querySelectorAll(".chat-turn");(B=Q[Q.length-1])==null||B.scrollIntoView({block:"start"}),await a()}catch(y){$!=null&&$.isConnected&&(s.innerHTML=`${F}${_(y instanceof Error?y.message:"Unknown error")}`,(D=s.lastElementChild)==null||D.scrollIntoView({block:"end"}))}finally{u=!1,i(!1)}}return{submit:c}}function je(e){const{output:s,emptyState:t,queryInput:n,chatTurns:o,setResourceSelection:r,setLoadedSessionHtml:i}=e;function h(){const a=window.prompt("New session name:"),u=a==null?void 0:a.trim();u&&(r({session:u,workspace:null}),o.length=0,i(""),s.innerHTML="",t.hidden=!1,n.value="",n.focus())}async function g(a,u){r({session:a,workspace:u}),s.innerHTML="",t.hidden=!1,n.value="";try{const c=await le(a);o.length=0;const f=ye(c.messages);i(f),s.innerHTML=f,t.hidden=!0}catch(c){s.innerHTML=_(c instanceof Error?c.message:"Unable to load session")}}return{startNew:h,open:g}}function _e(e){const{output:s,emptyState:t,chatTurns:n,setResourceSelection:o,setLoadedSessionHtml:r,refreshNavigation:i}=e;function h(a){o({session:null,workspace:a.name}),n.length=0,r(""),s.innerHTML=ve(a),t.hidden=!0}async function g(){const a=window.prompt("New workspace name:"),u=a==null?void 0:a.trim();if(u)try{const c=await ue(u);await i(),h(c)}catch(c){s.innerHTML=_(c instanceof Error?c.message:"Unable to create workspace"),t.hidden=!0}}return{create:g,open:h}}const A=document.querySelector("#app");if(!A)throw new Error("missing #app");A.innerHTML=`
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
`;const I=document.querySelector("#query-form"),W=document.querySelector("#session-list"),se=document.querySelector("#selected-session"),te=document.querySelector("#selected-workspace"),ne=document.querySelector("#new-session"),T=document.querySelector("#query"),N=document.querySelector("#mode"),H=document.querySelector("#output"),M=document.querySelector("#empty-state");if(!I||!W||!se||!te||!ne||!T||!N||!H||!M)throw new Error("missing UI elements");const w={selection:{session:null,workspace:null},mode:"integrated"},x=[];let O="";const oe=new URLSearchParams(window.location.search),V=oe.get("query"),L=oe.get("mode");function R(e){w.selection={session:e.session,workspace:e.workspace},q.renderSelection(w.selection)}const re=je({output:H,emptyState:M,queryInput:T,chatTurns:x,setResourceSelection:R,setLoadedSessionHtml:e=>{O=e}}),q=$e({sessionList:W,selectedSession:se,selectedWorkspace:te,getResourceSelection:()=>w.selection,createWorkspace:()=>Y.create(),openSession:(e,s)=>re.open(e,s),openWorkspace:e=>{Y.open(e)}}),Y=_e({output:H,emptyState:M,chatTurns:x,setResourceSelection:R,setLoadedSessionHtml:e=>{O=e},refreshNavigation:q.refresh}),K=I.querySelector("button"),Ce=Me({setBusy:e=>{K&&(K.disabled=e)},output:H,emptyState:M,queryInput:T,chatTurns:x,state:w,setResourceSelection:R,getLoadedSessionHtml:()=>O,refreshNavigation:q.refresh}),k=A.querySelector(".app-shell"),S=A.querySelector("#toggle-navigation");function U(e){k==null||k.classList.toggle("navigation-open",e),S==null||S.setAttribute("aria-expanded",String(e))}S==null||S.addEventListener("click",()=>{U(!(k!=null&&k.classList.contains("navigation-open")))});W.addEventListener("click",e=>{e.target instanceof Element&&e.target.closest("button")&&U(!1)});ne.addEventListener("click",()=>{U(!1),re.startNew()});N.addEventListener("change",()=>{w.mode=N.value});I.addEventListener("submit",async e=>{await Ce.submit(e)});V&&(T.value=V);(L==="integrated"||L==="ai_only"||L==="web_only")&&(w.mode=L,N.value=L);q.renderSelection(w.selection);q.refresh();
