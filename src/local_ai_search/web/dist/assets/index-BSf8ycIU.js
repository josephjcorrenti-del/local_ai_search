(function(){const s=document.createElement("link").relList;if(s&&s.supports&&s.supports("modulepreload"))return;for(const t of document.querySelectorAll('link[rel="modulepreload"]'))o(t);new MutationObserver(t=>{for(const r of t)if(r.type==="childList")for(const l of r.addedNodes)l.tagName==="LINK"&&l.rel==="modulepreload"&&o(l)}).observe(document,{childList:!0,subtree:!0});function n(t){const r={};return t.integrity&&(r.integrity=t.integrity),t.referrerPolicy&&(r.referrerPolicy=t.referrerPolicy),t.crossOrigin==="use-credentials"?r.credentials="include":t.crossOrigin==="anonymous"?r.credentials="omit":r.credentials="same-origin",r}function o(t){if(t.ep)return;t.ep=!0;const r=n(t);fetch(t.href,r)}})();function z(e){if(typeof e!="object"||e===null)return!1;const s=e;return s.ok===!1&&typeof s.error=="object"&&s.error!==null&&typeof s.error.type=="string"&&typeof s.error.message=="string"}async function k(e,s){const n=await fetch(e,s);let o;try{o=await n.json()}catch{throw new Error(n.ok?"The server returned an invalid response.":`Request failed with status ${n.status}.`)}if(!n.ok)throw z(o)?new Error(o.error.message):new Error(`Request failed with status ${n.status}.`);return o}function G(){return k("/api/v1/navigation")}function V(e,s,n,o){return k("/api/v1/query",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:e,mode:s,session:n||null,workspace:o||null})})}function X(e){return k(`/api/v1/sessions/${encodeURIComponent(e)}`)}async function Z(e){return(await k("/api/v1/workspaces",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:e})})).workspace}function d(e){return e.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;")}function g(e){return d(e)}function ee(e){return e.replace(/\*\*([^*\n]+)\*\*/g,"<strong>$1</strong>")}function _(e){return d(e).split(`

`).map(s=>`<p>${ee(s).replaceAll(`
`,"<br>")}</p>`).join("")}function se(e,s){const n=new Map(s.map(o=>[o.rank,o]));return _(e).replace(/\[(\d+)\]/g,(o,t)=>{const r=Number(t),l=n.get(r);return l!=null&&l.url?`<a class="evidence-reference" href="${g(l.url)}" target="_blank" rel="noopener noreferrer" aria-label="Open evidence ${r}">${o}</a>`:o})}function te(e){return`
    <section class="navigation-group workspace-navigation">
      <section class="navigation-heading">
        <h2>Workspaces</h2>
        <button
          id="new-workspace"
          type="button"
          class="new-session-button"
        >
          +
        </button>
      </section>
      ${oe(e.workspaces)}
    </section>

    <section class="navigation-group session-navigation">
      <h2>Sessions</h2>
      ${ne(e.sessions)}
    </section>
  `}function ne(e){return e.length===0?`
      <p class="navigation-empty">No sessions</p>
    `:e.map(s=>`
        <button
          type="button"
          class="session-button"
          data-session="${g(s.name)}"
        >
          ${d(s.name)}
        </button>
      `).join("")}function oe(e){return e.length===0?`
      <p class="navigation-empty">No workspaces</p>
    `:e.map(s=>`
        <section class="workspace-node">
          <button
            type="button"
            class="workspace-button"
            data-workspace="${g(s.name)}"
          >
            ${d(s.name)}
          </button>

          <div class="workspace-children">
            ${s.sessions.map(n=>`
                  <button
                    type="button"
                    class="workspace-session-button"
                    data-workspace="${g(s.name)}"
                    data-session="${g(n.name)}"
                  >
                    ${d(n.name)}
                  </button>
                `).join("")}

            ${s.files.map(n=>`
                  <div class="workspace-file">
                    ${d(n.path)}
                  </div>
                `).join("")}
          </div>
        </section>
      `).join("")}function re(e){return e.length===0?`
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
                <div class="answer">${_(s.content)}</div>
              </div>
            </article>
          `).join("")}
    </section>
  `}function M(){return`
    <section class="loading">
      <div class="spinner"></div>
      <p>Working...</p>
    </section>
  `}function E(e){return`
    <section class="error-card">
      <h2>Request failed</h2>
      <p>${d(e)}</p>
    </section>
  `}function ie(e){const s=e.sessions.length>0?`
        <section class="workspace-overview-section">
          <h2>Sessions</h2>
          <ul>
            ${e.sessions.map(t=>`
                  <li>${d(t.name)}</li>
                `).join("")}
          </ul>
        </section>
      `:"",n=e.files.length>0?`
        <section class="workspace-overview-section">
          <h2>Files</h2>
          <ul class="workspace-file-list">
            ${e.files.map(t=>`
                  <li>${d(t.path)}</li>
                `).join("")}
          </ul>
        </section>
      `:"",o=e.sessions.length===0&&e.files.length===0?"<p>This workspace does not contain any sessions or files.</p>":"";return`
    <section class="workspace-overview">
      <h1>${d(e.name)}</h1>
      ${s}
      ${n}
      ${o}
    </section>
  `}function ae(e){const{sessionList:s,selectedSession:n,selectedWorkspace:o,getResourceSelection:t,createWorkspace:r,openSession:l,openWorkspace:y}=e;function h(i){const{session:p,workspace:a}=i;s.querySelectorAll(".session-button").forEach(c=>{c.classList.toggle("selected",!a&&c.dataset.session===p)}),s.querySelectorAll(".workspace-button").forEach(c=>{c.classList.toggle("selected",c.dataset.workspace===a)}),s.querySelectorAll(".workspace-session-button").forEach(c=>{c.classList.toggle("selected",c.dataset.workspace===a&&c.dataset.session===p)})}function u(i){const{session:p,workspace:a}=i;n.textContent=p?`Selected: ${p}`:"No session selected",o.textContent=a?`Selected: ${a}`:"No workspace selected",h(i)}async function f(){try{const i=await G();s.innerHTML=te(i);const p=s.querySelector("#new-workspace");p==null||p.addEventListener("click",async()=>{await r()}),s.querySelectorAll(".session-button").forEach(a=>{a.addEventListener("click",async()=>{const c=a.dataset.session||"";c&&await l(c,null)})}),s.querySelectorAll(".workspace-button").forEach(a=>{a.addEventListener("click",()=>{const c=a.dataset.workspace||"",m=i.workspaces.find(K=>K.name===c);m&&y(m)})}),s.querySelectorAll(".workspace-session-button").forEach(a=>{a.addEventListener("click",async()=>{const c=a.dataset.session||"",m=a.dataset.workspace||"";!c||!m||await l(c,m)})}),h(t())}catch(i){s.innerHTML=`
        <p class="navigation-empty">
          Unable to load navigation: ${d(String(i))}
        </p>
      `}}return{refresh:f,renderSelection:u}}function I(e){const s=e.source_type?`<span class="source-type">${d(e.source_type)}</span> `:"",n=d(e.title||"Untitled");return e.url?`
      ${s}<a
        class="result-title"
        href="${g(e.url)}"
        target="_blank"
        rel="noopener noreferrer"
      >
        ${n}
      </a>
    `:`${s}<strong class="result-title">${n}</strong>`}function O(e){return e.url?`
    <div class="result-url">${d(e.url)}</div>
  `:""}function W(e){return e.snippet?`<p>${d(e.snippet)}</p>`:""}function P(e){return`Found: ${e.available_count} · Used: ${e.evidence_count} · Shown: ${e.displayed_count}`}function N(e){return`
    <details class="debug">
      <summary>Raw response</summary>
      <pre>${d(JSON.stringify(e,null,2))}</pre>
    </details>
  `}function j(e){return e.length===0?"":`
    <section class="chat">
      ${e.map(s=>ce(s)).join("")}
    </section>
  `}function ce(e){var o;const s=((o=e.response.evidence)==null?void 0:o.results)??[],n=e.response.accounting;return`
    <section class="chat-turn">
      <article class="message user-message">
        <div class="avatar">●</div>
        <div>
          <div class="message-label">You</div>
          <p>${d(e.query)}</p>
        </div>
      </article>

      <article class="message assistant-message">
        <div class="avatar bot">◎</div>
        <div class="message-body">
          <div class="message-label assistant-label">Local AI Search</div>
          <div class="answer">${se(e.response.answer||"No answer returned.",s)}</div>
          ${s.length>0?`
                <details class="sources" open>
                  <summary>Evidence</summary>
                  <ol>
                    ${s.map(t=>`
                          <li>
                            ${I(t)}
                            ${O(t)}
                            ${W(t)}
                          </li>
                        `).join("")}
                  </ol>
                </details>
              `:""}
          ${n?`
                <details class="sources evidence-details" open>
                  <summary>Evidence</summary>
                  <section class="evidence-summary">
                    <strong>Evidence summary</strong>
                    <p>${P(n)}</p>
                  </section>
                </details>
              `:""}
          ${N(e.response)}
        </div>
      </article>
    </section>
  `}function le(e){var o;const s=((o=e.evidence)==null?void 0:o.results)??[],n=e.accounting;return s.length===0?`
      <section class="empty-state">
        <h2>No results</h2>
        <p>No search evidence was returned for this query.</p>
        ${N(e)}
      </section>
    `:`
    <section class="search-results">
      <p class="result-count">
        ${n?P(n):`${s.length} results`}
        · ${e.elapsed_ms} ms
      </p>
      ${s.map(t=>`
            <article class="search-result">
              ${I(t)}
              ${O(t)}
              ${W(t)}
            </article>
          `).join("")}
      ${N(e)}
    </section>
  `}function ue(e){const{output:s,emptyState:n,queryInput:o,chatTurns:t,state:r,setResourceSelection:l,getLoadedSessionHtml:y,refreshNavigation:h}=e;async function u(f){f.preventDefault();const i=r.selection.session,p=r.selection.workspace,a=o.value.trim(),c=r.mode;if(a){n.hidden=!0,c==="web_only"?s.innerHTML=M():s.innerHTML=`
        ${y()}
        ${j(t)}
        ${M()}
      `;try{const m=await V(a,c,i,p);if(l({session:m.session,workspace:m.workspace}),m.mode==="web_only"){s.innerHTML=le(m);return}t.push({query:a,response:m}),s.innerHTML=`
        ${y()}
        ${j(t)}
      `,await h(),o.value="",window.scrollTo({top:document.body.scrollHeight,behavior:"smooth"})}catch(m){s.innerHTML=E(m instanceof Error?m.message:"Unknown error")}}}return{submit:u}}function de(e){const{output:s,emptyState:n,queryInput:o,chatTurns:t,setResourceSelection:r,setLoadedSessionHtml:l}=e;function y(){const u=window.prompt("New session name:"),f=u==null?void 0:u.trim();f&&(r({session:f,workspace:null}),t.length=0,l(""),s.innerHTML="",n.hidden=!1,o.value="",o.focus())}async function h(u,f){r({session:u,workspace:f}),s.innerHTML="",n.hidden=!1,o.value="";try{const i=await X(u);t.length=0;const p=re(i.messages);l(p),s.innerHTML=p,n.hidden=!0}catch(i){s.innerHTML=E(i instanceof Error?i.message:"Unable to load session")}}return{startNew:y,open:h}}function pe(e){const{output:s,emptyState:n,chatTurns:o,setResourceSelection:t,setLoadedSessionHtml:r,refreshNavigation:l}=e;function y(u){t({session:null,workspace:u.name}),o.length=0,r(""),s.innerHTML=ie(u),n.hidden=!0}async function h(){const u=window.prompt("New workspace name:"),f=u==null?void 0:u.trim();if(f)try{const i=await Z(f);await l(),y(i)}catch(i){s.innerHTML=E(i instanceof Error?i.message:"Unable to create workspace"),n.hidden=!0}}return{create:h,open:y}}const U=document.querySelector("#app");if(!U)throw new Error("missing #app");U.innerHTML=`
  <section class="app-shell">
      <aside id="navigation" class="navigation-panel">
        <section class="navigation-heading">
          <h2>Sessions</h2>
          <button id="new-session" type="button" class="new-session-button">+</button>
        </section>
        <p id="selected-session" class="selected-session">No session selected</p>
        <p id="selected-workspace" class="selected-workspace">No workspace selected</p>
        <div id="session-list" class="session-list"></div>
      </aside>

      <main id="conversation" class="conversation">
      <section id="empty-state" class="empty-state">
        <p class="eyebrow">local first · LAN friendly · API backed</p>
        <h1>Local AI Search</h1>
        <p>Search the web/local evidence or ask your local AI with sources.</p>
      </section>

      <section id="output" class="output"></section>
    </main>

    <footer class="composer-shell">
      <section class="brand">
        <h2>Local AI Search</h2>
        <p>local first · LAN friendly · API backed</p>
      </section>

<form id="query-form" class="query-form">
        <input id="query" class="query-input" name="query" placeholder="Search or ask..." required />
        <select id="mode" name="mode">
          <option value="integrated">integrated</option>
          <option value="ai_only">ai only</option>
          <option value="web_only">web only</option>
        </select>
        <button type="submit">Run</button>
      </form>

      <p class="privacy-note">Your data stays on your machine.</p>
    </footer>
  </section>
`;const x=document.querySelector("#query-form"),J=document.querySelector("#session-list"),B=document.querySelector("#selected-session"),F=document.querySelector("#selected-workspace"),Q=document.querySelector("#new-session"),b=document.querySelector("#query"),S=document.querySelector("#mode"),L=document.querySelector("#output"),q=document.querySelector("#empty-state");if(!x||!J||!B||!F||!Q||!b||!S||!L||!q)throw new Error("missing UI elements");const v={selection:{session:null,workspace:null},mode:"integrated"},T=[];let A="";const Y=new URLSearchParams(window.location.search),R=Y.get("query"),w=Y.get("mode");function H(e){v.selection={session:e.session,workspace:e.workspace},$.renderSelection(v.selection)}const D=de({output:L,emptyState:q,queryInput:b,chatTurns:T,setResourceSelection:H,setLoadedSessionHtml:e=>{A=e}}),$=ae({sessionList:J,selectedSession:B,selectedWorkspace:F,getResourceSelection:()=>v.selection,createWorkspace:()=>C.create(),openSession:(e,s)=>D.open(e,s),openWorkspace:e=>{C.open(e)}}),C=pe({output:L,emptyState:q,chatTurns:T,setResourceSelection:H,setLoadedSessionHtml:e=>{A=e},refreshNavigation:$.refresh}),me=ue({output:L,emptyState:q,queryInput:b,chatTurns:T,state:v,setResourceSelection:H,getLoadedSessionHtml:()=>A,refreshNavigation:$.refresh});Q.addEventListener("click",()=>{D.startNew()});S.addEventListener("change",()=>{v.mode=S.value});x.addEventListener("submit",async e=>{await me.submit(e)});R&&(b.value=R);(w==="integrated"||w==="ai_only"||w==="web_only")&&(v.mode=w,S.value=w);$.renderSelection(v.selection);$.refresh();
