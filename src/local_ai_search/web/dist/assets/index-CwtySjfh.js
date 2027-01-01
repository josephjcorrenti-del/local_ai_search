var Se=Object.defineProperty;var be=(e,t,s)=>t in e?Se(e,t,{enumerable:!0,configurable:!0,writable:!0,value:s}):e[t]=s;var ne=(e,t,s)=>be(e,typeof t!="symbol"?t+"":t,s);(function(){const t=document.createElement("link").relList;if(t&&t.supports&&t.supports("modulepreload"))return;for(const o of document.querySelectorAll('link[rel="modulepreload"]'))n(o);new MutationObserver(o=>{for(const r of o)if(r.type==="childList")for(const c of r.addedNodes)c.tagName==="LINK"&&c.rel==="modulepreload"&&n(c)}).observe(document,{childList:!0,subtree:!0});function s(o){const r={};return o.integrity&&(r.integrity=o.integrity),o.referrerPolicy&&(r.referrerPolicy=o.referrerPolicy),o.crossOrigin==="use-credentials"?r.credentials="include":o.crossOrigin==="anonymous"?r.credentials="omit":r.credentials="same-origin",r}function n(o){if(o.ep)return;o.ep=!0;const r=s(o);fetch(o.href,r)}})();function qe(e){if(typeof e!="object"||e===null)return!1;const t=e;return t.ok===!1&&typeof t.error=="object"&&t.error!==null&&typeof t.error.type=="string"&&typeof t.error.message=="string"}class le extends Error{constructor(s,n){super(n);ne(this,"type");this.type=s}}async function A(e,t){const s=await fetch(e,t);let n;try{n=await s.json()}catch{throw new Error(s.ok?"The server returned an invalid response.":`Request failed with status ${s.status}.`)}if(!s.ok)throw qe(n)?new le(n.error.type,n.error.message):new Error(`Request failed with status ${s.status}.`);return n}function Le(){return A("/api/v1/navigation")}function Ne(){return A("/api/v1/model/load",{method:"POST"})}function Ee(e,t,s,n,o){return A("/api/v1/query",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:e,mode:t,session:s||null,workspace:n||null,query_id:o})})}function Te(e,t,s){return A(`/api/v1/queries/${e}?drafted=${s}${t?`&after=${t}`:""}`)}function Ae(e){return A(`/api/v1/queries/${e}/cancel`,{method:"POST"})}function oe(e,t){const s=t===void 0?"":`?before=${t}`;return A(`/api/v1/sessions/${encodeURIComponent(e)}${s}`)}async function _e(e){return(await A("/api/v1/workspaces",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:e})})).workspace}function p(e){return e.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;")}function b(e){return p(e)}function ue(e){return e&&/^https?:\/\//i.test(e)?e:null}function re(e){return/^https:\/\/[a-z]+\.(wikimedia|wikipedia)\.org\//.test(e)?e:null}function Me(e){const t=e.flatMap(s=>{const n=re(s.image),o=re(s.page);if(!n||!o)return[];const r=Number(s.width)>0&&Number(s.height)>0?` width="${Number(s.width)}" height="${Number(s.height)}"`:"",c=[s.maker,s.license].filter(Boolean).join(", ");return`
      <figure class="picture">
        <a href="${b(o)}" target="_blank" rel="noopener noreferrer">
          <img src="${b(n)}" alt="${b(s.file||s.title)}"${r} loading="lazy" referrerpolicy="no-referrer">
        </a>
        <figcaption>${p(s.title)}<small>${p(c)}</small></figcaption>
      </figure>
    `});return t.length>0?`<div class="pictures">${t.join("")}</div>`:""}function He(e,t){return p(e).split(/(`[^`]+`)/).map(s=>/^`[^`]+`$/.test(s)?`<code>${s.slice(1,-1)}</code>`:t(s.replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>"))).join("")}const je=/^(\s*)([-*\u2022]|\d{1,3}[.)])\s+(.*)$/;function B(e,t=s=>s){const s=u=>He(u,t),n=[],o=[];let r=[],c=null;function w(){r.length>0&&(n.push(`<p>${r.map(s).join("<br>")}</p>`),r=[])}function h(u=-1){var m;for(;o.length>0&&o[o.length-1].indent>u;)n.push(`</li></${(m=o.pop())==null?void 0:m.tag}>`)}for(const u of e.split(`
`)){if(u.trim().startsWith("```")){c?(n.push(`<pre class="code"><code>${p(c.join(`
`))}</code></pre>`),c=null):(w(),h(),c=[]);continue}if(c){c.push(u);continue}const m=je.exec(u);if(m){w();const l=m[1].length,i=/\d/.test(m[2]),a=i?"ol":"ul";h(l);const g=o[o.length-1];g&&g.indent===l&&g.tag===a?n.push("</li>"):(g&&g.indent===l&&h(l-1),n.push(`<${a}>`),o.push({indent:l,tag:a}));const f=i?` value="${parseInt(m[2],10)}"`:"";n.push(`<li${f}>${s(m[3])}`);continue}if(!u.trim()){w();continue}if(o.length>0&&/^\s/.test(u)){n.push(`<br>${s(u.trim())}`);continue}h();const d=/^#{1,6}\s+(.*)$/.exec(u);d?(w(),n.push(`<p><strong>${s(d[1].replaceAll("**",""))}</strong></p>`)):r.push(u)}return c&&n.push(`<pre class="code"><code>${p(c.join(`
`))}</code></pre>`),w(),h(),n.join("")}function Ce(e,t){const s=new Map(t.map(n=>[n.rank,ue(n.url)]));return B(e,n=>n.replace(/\[(\d+)\]/g,(o,r)=>{const c=s.get(Number(r));return c?`<a class="evidence-reference" href="${b(c)}" target="_blank" rel="noopener noreferrer" aria-label="Open source ${r}">${o}</a>`:o}))}function Ie(e){return`
    <p class="draft-note">Draft. It may still change when it is checked.</p>
    <div class="answer">${B(e)}</div>
  `}function We(e){return`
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
      ${Oe(e.workspaces)}
    </section>

    <section class="navigation-group session-navigation">
      <h2>Sessions</h2>
      ${xe(e.sessions)}
    </section>
  `}function xe(e){return e.length===0?`
      <p class="navigation-empty">No sessions</p>
    `:e.map(t=>`
        <button
          type="button"
          class="session-button"
          data-session="${b(t.name)}"
        >
          ${p(t.name)}
        </button>
      `).join("")}function Oe(e){return e.length===0?`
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
      `).join("")}function Re(e){return`
    <p class="pending-question">${p(e)}</p>
    <section class="draft" aria-live="off" hidden></section>
    <section class="loading">
      <div class="spinner"></div>
      <p><span class="loading-stage">Working...</span> <span class="loading-time" aria-hidden="true"></span></p>
    </section>
  `}function Pe(){return'<p class="stopped-note">Stopped. Your question is still in the box below.</p>'}function Q(e){return`
    <section class="error-card">
      <h2>That didn't work</h2>
      <p>${p(e)}</p>
    </section>
  `}function Ue(e){const t=e.sessions.length>0?`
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
  `}function De(e){const{sessionList:t,selectedSession:s,selectedWorkspace:n,getResourceSelection:o,createWorkspace:r,openSession:c,openWorkspace:w}=e;function h(d){const{session:l,workspace:i}=d;t.querySelectorAll(".session-button").forEach(a=>{a.classList.toggle("selected",!i&&a.dataset.session===l)}),t.querySelectorAll(".workspace-button").forEach(a=>{a.classList.toggle("selected",a.dataset.workspace===i)}),t.querySelectorAll(".workspace-session-button").forEach(a=>{a.classList.toggle("selected",a.dataset.workspace===i&&a.dataset.session===l)})}function u(d){const{session:l,workspace:i}=d;s.textContent=l?`Selected: ${l}`:"No session selected",n.textContent=i?`Selected: ${i}`:"No workspace selected",h(d)}async function m(){try{const d=await Le();t.innerHTML=We(d);const l=t.querySelector("#new-workspace");l==null||l.addEventListener("click",async()=>{await r()}),t.querySelectorAll(".session-button").forEach(i=>{i.addEventListener("click",async()=>{const a=i.dataset.session||"";a&&await c(a,null)})}),t.querySelectorAll(".workspace-button").forEach(i=>{i.addEventListener("click",()=>{const a=i.dataset.workspace||"",g=d.workspaces.find(f=>f.name===a);g&&w(g)})}),t.querySelectorAll(".workspace-session-button").forEach(i=>{i.addEventListener("click",async()=>{const a=i.dataset.session||"",g=i.dataset.workspace||"";!a||!g||await c(a,g)})}),h(o())}catch(d){t.innerHTML=`
        <p class="navigation-empty">
          Unable to load navigation: ${p(String(d))}
        </p>
      `}}return{refresh:m,renderSelection:u}}function Fe(e){switch(e==null?void 0:e.stage){case"followup":return"Reading your question...";case"search":return"Searching the web...";case"answer":return e.sources>0?`Writing an answer from ${e.sources} source${e.sources===1?"":"s"}...`:"Writing an answer...";default:return"Working..."}}function Je(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),e=>e.toString(16).padStart(2,"0")).join("")}function Be(e){const t=(e??"").replace(/```[\s\S]*?(```|$)|`[^`\n]+`/g,"");return new Set([...t.matchAll(/\[(\d+)\]/g)].map(s=>Number(s[1])))}function V(e){var n;const t=Be(e.answer),s=((n=e.evidence)==null?void 0:n.results)??[];return{cited:s.filter(o=>t.has(o.rank)),uncited:s.filter(o=>!t.has(o.rank))}}function de(e,t){return`${e} ${t}${e===1?"":"s"}`}function Qe(e,t){const s=Math.floor((t.getTime()-Date.parse(e))/6e4);if(!Number.isFinite(s))return"";if(s<2)return"just now";if(s<60)return`${s} minutes ago`;const n=Math.floor(s/60);return n<48?`${de(n,"hour")} ago`:`${Math.floor(n/24)} days ago`}function Ve(e){const t=/^(\d{4})-(\d{2})-(\d{2})/.exec(e.published??"");if(!t)return"date unknown";const s="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[Number(t[2])-1];return s?`${Number(t[3])} ${s} ${t[1]}`:"date unknown"}function ze(e,t){var c,w,h,u;const s=((c=e.evidence)==null?void 0:c.results)??[],n=e.retrieval;if(s.length===0)return(h=(w=e.evidence)==null?void 0:w.pictures)!=null&&h.length?"Free pictures from Wikipedia":n!=null&&n.web_status?"No web sources found":e.mode==="ai_only"||(n==null?void 0:n.status)!=="needs_clarification"&&(n==null?void 0:n.status)!=="insufficient_context"&&((u=e.intent)==null?void 0:u.route)!=="about_app"?"From the model's own knowledge, no sources used":"";const o=[de(s.length,"source")];e.mode!=="web_only"&&o.push(`${V(e).cited.length} cited`);const r=n!=null&&n.fetched_at?Qe(n.fetched_at,t):"";return r&&o.push(`searched ${r}`),o.join(" · ")}function Ye(e){var n;const t=e.retrieval,s=[];return t!=null&&t.understood_as&&s.push(`Understood as: ${t.understood_as}`),t!=null&&t.searched_for&&s.push(`Spelling corrected. Searched for: ${t.searched_for}`),(t==null?void 0:t.web_status)==="stale"&&s.push("A new search was not possible, so these are older saved results."),s.push(...(t==null?void 0:t.warnings)??[]),e.mode==="integrated"&&(((n=e.evidence)==null?void 0:n.results)??[]).length>0&&V(e).cited.length===0&&s.push("The answer cites none of its sources. Check its claims."),s}function Ge(e,t){const{details:s}=e;if(!s)return null;const{web:n,route:o,understood_as:r}=s;return{ok:!0,mode:"integrated",query:"",session:t,workspace:null,answer:e.content,evidence:{results:s.sources,pictures:s.pictures},accounting:null,intent:{route:o??"",reason:""},retrieval:{status:o==="needs_clarification"?o:"used",reason:null,web_status:n?n.status??"used":null,searched_for:n==null?void 0:n.searched_for,understood_as:r,fetched_at:n==null?void 0:n.fetched_at,warnings:(n==null?void 0:n.warnings)??[]},elapsed_ms:0,error:null}}function Ke(e){var t;return e.answer?e.answer:((t=e.retrieval)==null?void 0:t.status)==="insufficient_context"?"I can't tell what this refers to. Open the session it belongs to, or ask again with the details.":"No answer returned."}function Xe(e){const t=ue(e.url),s=p(e.title||"Untitled"),o=[t?new URL(t).hostname.replace(/^www\./,""):e.path||e.source_type||"",t?Ve(e):""].filter(Boolean);return`
    <li class="source">
      <span class="source-rank">${e.rank}</span>
      <div class="source-body">
        ${t?`<a class="result-title" href="${b(t)}" target="_blank" rel="noopener noreferrer">${s}</a>`:`<strong class="result-title">${s}</strong>`}
        <div class="source-about">${p(o.join(" · "))}</div>
        ${e.snippet?`<details class="excerpt"><summary>Excerpt</summary><p>${p(e.snippet)}</p></details>`:""}
      </div>
    </li>
  `}function J(e){return`<ul class="source-list">${e.map(Xe).join("")}</ul>`}function pe(e){const t=ze(e,new Date);return`
    ${t?`<p class="trust-summary">${p(t)}</p>`:""}
    ${Ye(e).map(s=>`<p class="trust-warning">${p(s)}</p>`).join("")}
  `}function fe(e){return`
    <details class="debug">
      <summary>Raw response</summary>
      <pre>${p(JSON.stringify(e,null,2))}</pre>
    </details>
  `}function he(e){return e.length===0?"":`
    <section class="chat">
      ${e.map(t=>Ze(t)).join("")}
    </section>
  `}function x(e,t){const s=e==="user";return`
    <article class="message ${s?"user-message":"assistant-message"}">
      <div class="avatar${s?"":" bot"}">${s?"●":"◎"}</div>
      <div class="message-body">
        <div class="message-label${s?"":" assistant-label"}">${s?"You":"Local AI Search"}</div>
        ${t}
      </div>
    </article>
  `}function me(e){var n,o;const{cited:t,uncited:s}=V(e);return`
    <div class="answer">${Ce(Ke(e),((n=e.evidence)==null?void 0:n.results)??[])}</div>
    ${Me(((o=e.evidence)==null?void 0:o.pictures)??[])}
    ${pe(e)}
    ${t.length>0?`<section class="sources"><h3>Sources cited</h3>${J(t)}</section>`:""}
    ${s.length>0?`<details class="sources"><summary>Found but not cited (${s.length})</summary>${J(s)}</details>`:""}
  `}function Ze(e){return`
    <section class="chat-turn">
      ${x("user",`<p>${p(e.query)}</p>`)}
      ${x("assistant",me(e.response)+fe(e.response))}
    </section>
  `}function et(e){return e.messages.length===0?`
      <section class="empty-state">
        <h2>Empty session</h2>
        <p>This session does not contain any messages yet.</p>
      </section>
    `:`
    ${e.first>0?`<button type="button" id="earlier-messages" class="earlier-messages">Show earlier messages (${e.first} more)</button>`:""}
    <section class="chat">
      ${e.messages.map(t=>{if(t.role==="user")return x("user",`<p>${p(t.content)}</p>`);const s=Ge(t,e.name);return x("assistant",s?me(s):`<div class="answer">${B(t.content)}</div>`)}).join("")}
    </section>
  `}function tt(e){var s;const t=((s=e.evidence)==null?void 0:s.results)??[];return`
    <section class="search-results">
      <h2>${p(e.query)}</h2>
      ${pe(e)}
      ${J(t)}
      ${fe(e)}
    </section>
  `}const st=150;function nt(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,state:r,setBusy:c,setResourceSelection:w,getLoadedSessionHtml:h,refreshNavigation:u}=e;let m=!1,d=null;function l(f){const y=t.querySelector(".draft"),$=t.parentElement;if(!y||!$)return;const q=$.scrollHeight-$.scrollTop-$.clientHeight<80;y.hidden=!f,y.innerHTML=f?Ie(f):"",q&&($.scrollTop=$.scrollHeight)}async function i(f){const y=Date.now(),$=(k,v)=>{const E=t.querySelector(k);E&&E.textContent!==v&&(E.textContent=v)},q=window.setInterval(()=>{if(d!==f){window.clearInterval(q);return}$(".loading-time",`${Math.round((Date.now()-y)/1e3)} s`)},1e3);let j=null,N="";for(;d===f;)try{const k=await Te(f,j,N.length);if(d!==f||k.stage==="done")return;j=k.stage,$(".loading-stage",Fe(k)),k.draft!==N&&(N=k.draft,l(N),await new Promise(v=>window.setTimeout(v,st)))}catch{return}}async function a(){if(!d)return!1;try{return(await Ae(d)).stopping}catch{return!1}}async function g(f){var ee,te,se;f.preventDefault();const y=r.selection.session,$=r.selection.workspace,q=n.value.trim(),j=r.mode;if(!q||m)return;const N=()=>`${h()}${he(o)}`,k=j==="web_only"?"":N();m=!0,c(!0),s.hidden=!0,t.innerHTML=`${k}${Re(q)}`,(ee=t.lastElementChild)==null||ee.scrollIntoView({block:"end"});const v=t.lastElementChild,E=Je();d=E,i(E);try{const S=await Ee(q,j,y,$,E);if(!(v!=null&&v.isConnected)){await u();return}if(w({session:S.session,workspace:S.workspace}),n.value="",S.mode==="web_only"){t.innerHTML=tt(S);return}o.push({query:q,response:S}),t.innerHTML=N();const C=t.querySelectorAll(".chat-turn");(te=C[C.length-1])==null||te.scrollIntoView({block:"start"}),await u()}catch(S){if(v!=null&&v.isConnected){const C=S instanceof le&&S.type==="cancelled";t.innerHTML=`${k}${C?Pe():Q(S instanceof Error?S.message:"Unknown error")}`,(se=t.lastElementChild)==null||se.scrollIntoView({block:"end"}),C&&n.focus()}}finally{m=!1,d=null,c(!1)}}return{submit:g,stop:a}}function ot(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,setResourceSelection:r,setLoadedSessionHtml:c}=e;function w(){const l=window.prompt("New session name:"),i=l==null?void 0:l.trim();i&&(h+=1,r({session:i,workspace:null}),o.length=0,c(""),t.innerHTML="",s.hidden=!1,n.value="",n.focus())}let h=0;async function u(l,i){var g;const a=++h;r({session:l,workspace:i}),o.length=0,c(""),t.innerHTML="",s.hidden=!0,n.value="";try{const f=await oe(l);if(a!==h)return;m(f,a),(g=t.lastElementChild)==null||g.scrollIntoView({block:"end"})}catch(f){a===h&&(t.innerHTML=Q(f instanceof Error?f.message:"Unable to load session"))}}function m(l,i){const a=et(l);c(a),t.innerHTML=`${a}${he(o)}`,d={history:l,request:i}}let d=null;return t.addEventListener("click",async l=>{const i=l.target instanceof Element?l.target.closest("#earlier-messages"):null;if(!i||!d)return;const{history:a,request:g}=d;i.disabled=!0;try{const f=await oe(a.name,a.first);if(g!==h||!i.isConnected||t.querySelector(".loading")){i.disabled=!1;return}const y=t.closest(".conversation"),$=y?y.scrollHeight-y.scrollTop:0;m({...a,first:f.first,messages:[...f.messages,...a.messages]},g),y&&(y.scrollTop=y.scrollHeight-$)}catch{i.disabled=!1,i.textContent="Could not load earlier messages. Try again"}}),{startNew:w,open:u}}function rt(e){const{output:t,emptyState:s,chatTurns:n,setResourceSelection:o,setLoadedSessionHtml:r,refreshNavigation:c}=e;function w(u){o({session:null,workspace:u.name}),n.length=0,r(""),t.innerHTML=Ue(u),s.hidden=!0}async function h(){const u=window.prompt("New workspace name:"),m=u==null?void 0:u.trim();if(m)try{const d=await _e(m);await c(),w(d)}catch(d){t.innerHTML=Q(d instanceof Error?d.message:"Unable to create workspace"),s.hidden=!0}}return{create:h,open:w}}const R=document.querySelector("#app");if(!R)throw new Error("missing #app");R.innerHTML=`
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
`;const P=document.querySelector("#query-form"),z=document.querySelector("#session-list"),ge=document.querySelector("#selected-session"),we=document.querySelector("#selected-workspace"),ye=document.querySelector("#new-session"),H=document.querySelector("#query"),O=document.querySelector("#mode"),U=document.querySelector("#output"),D=document.querySelector("#empty-state");if(!P||!z||!ge||!we||!ye||!H||!O||!U||!D)throw new Error("missing UI elements");const T={selection:{session:null,workspace:null},mode:"integrated"},Y=[];let G="";const $e=new URLSearchParams(window.location.search),ie=$e.get("query"),I=$e.get("mode");function K(e){T.selection={session:e.session,workspace:e.workspace},W.renderSelection(T.selection)}const ve=ot({output:U,emptyState:D,queryInput:H,chatTurns:Y,setResourceSelection:K,setLoadedSessionHtml:e=>{G=e}}),W=De({sessionList:z,selectedSession:ge,selectedWorkspace:we,getResourceSelection:()=>T.selection,createWorkspace:()=>ae.create(),openSession:(e,t)=>ve.open(e,t),openWorkspace:e=>{ae.open(e)}}),ae=rt({output:U,emptyState:D,chatTurns:Y,setResourceSelection:K,setLoadedSessionHtml:e=>{G=e},refreshNavigation:W.refresh}),F=P.querySelector("#ask"),L=P.querySelector("#stop"),ke=nt({setBusy:e=>{F&&L&&(F.hidden=e,F.disabled=e,L.hidden=!e,L.disabled=!1)},output:U,emptyState:D,queryInput:H,chatTurns:Y,state:T,setResourceSelection:K,getLoadedSessionHtml:()=>G,refreshNavigation:W.refresh}),_=R.querySelector(".app-shell"),M=R.querySelector("#toggle-navigation");function X(e){_==null||_.classList.toggle("navigation-open",e),M==null||M.setAttribute("aria-expanded",String(e))}M==null||M.addEventListener("click",()=>{X(!(_!=null&&_.classList.contains("navigation-open")))});z.addEventListener("click",e=>{e.target instanceof Element&&e.target.closest("button")&&X(!1)});ye.addEventListener("click",()=>{X(!1),ve.startNew()});O.addEventListener("change",()=>{T.mode=O.value});L==null||L.addEventListener("click",async()=>{L.disabled=!0,await ke.stop()||(L.disabled=!1)});P.addEventListener("submit",async e=>{await ke.submit(e)});ie&&(H.value=ie);(I==="integrated"||I==="ai_only"||I==="web_only")&&(T.mode=I,O.value=I);W.renderSelection(T.selection);W.refresh();const it=300*1e3;let ce=-1/0;function Z(){performance.now()-ce>it&&(ce=performance.now(),Ne().catch(()=>{}))}Z();H.addEventListener("focus",Z);H.addEventListener("input",Z);
