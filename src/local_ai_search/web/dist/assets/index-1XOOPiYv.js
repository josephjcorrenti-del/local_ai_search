var ke=Object.defineProperty;var be=(e,t,s)=>t in e?ke(e,t,{enumerable:!0,configurable:!0,writable:!0,value:s}):e[t]=s;var te=(e,t,s)=>be(e,typeof t!="symbol"?t+"":t,s);(function(){const t=document.createElement("link").relList;if(t&&t.supports&&t.supports("modulepreload"))return;for(const o of document.querySelectorAll('link[rel="modulepreload"]'))n(o);new MutationObserver(o=>{for(const r of o)if(r.type==="childList")for(const c of r.addedNodes)c.tagName==="LINK"&&c.rel==="modulepreload"&&n(c)}).observe(document,{childList:!0,subtree:!0});function s(o){const r={};return o.integrity&&(r.integrity=o.integrity),o.referrerPolicy&&(r.referrerPolicy=o.referrerPolicy),o.crossOrigin==="use-credentials"?r.credentials="include":o.crossOrigin==="anonymous"?r.credentials="omit":r.credentials="same-origin",r}function n(o){if(o.ep)return;o.ep=!0;const r=s(o);fetch(o.href,r)}})();function Se(e){if(typeof e!="object"||e===null)return!1;const t=e;return t.ok===!1&&typeof t.error=="object"&&t.error!==null&&typeof t.error.type=="string"&&typeof t.error.message=="string"}class ae extends Error{constructor(s,n){super(n);te(this,"type");this.type=s}}async function N(e,t){const s=await fetch(e,t);let n;try{n=await s.json()}catch{throw new Error(s.ok?"The server returned an invalid response.":`Request failed with status ${s.status}.`)}if(!s.ok)throw Se(n)?new ae(n.error.type,n.error.message):new Error(`Request failed with status ${s.status}.`);return n}function qe(){return N("/api/v1/navigation")}function Le(){return N("/api/v1/model/load",{method:"POST"})}function Ne(e,t,s,n,o){return N("/api/v1/query",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:e,mode:t,session:s||null,workspace:n||null,query_id:o})})}function Ee(e,t){return N(`/api/v1/queries/${e}${t?`?after=${t}`:""}`)}function Ae(e){return N(`/api/v1/queries/${e}/cancel`,{method:"POST"})}function se(e,t){const s=t===void 0?"":`?before=${t}`;return N(`/api/v1/sessions/${encodeURIComponent(e)}${s}`)}async function Te(e){return(await N("/api/v1/workspaces",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:e})})).workspace}function p(e){return e.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;")}function k(e){return p(e)}function ce(e){return e&&/^https?:\/\//i.test(e)?e:null}function ne(e){return/^https:\/\/[a-z]+\.(wikimedia|wikipedia)\.org\//.test(e)?e:null}function _e(e){const t=e.flatMap(s=>{const n=ne(s.image),o=ne(s.page);if(!n||!o)return[];const r=Number(s.width)>0&&Number(s.height)>0?` width="${Number(s.width)}" height="${Number(s.height)}"`:"",c=[s.maker,s.license].filter(Boolean).join(", ");return`
      <figure class="picture">
        <a href="${k(o)}" target="_blank" rel="noopener noreferrer">
          <img src="${k(n)}" alt="${k(s.file||s.title)}"${r} loading="lazy" referrerpolicy="no-referrer">
        </a>
        <figcaption>${p(s.title)}<small>${p(c)}</small></figcaption>
      </figure>
    `});return t.length>0?`<div class="pictures">${t.join("")}</div>`:""}function Me(e,t){return p(e).split(/(`[^`]+`)/).map(s=>/^`[^`]+`$/.test(s)?`<code>${s.slice(1,-1)}</code>`:t(s.replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>"))).join("")}const je=/^(\s*)([-*\u2022]|\d{1,3}[.)])\s+(.*)$/;function le(e,t=s=>s){const s=u=>Me(u,t),n=[],o=[];let r=[],c=null;function g(){r.length>0&&(n.push(`<p>${r.map(s).join("<br>")}</p>`),r=[])}function h(u=-1){var m;for(;o.length>0&&o[o.length-1].indent>u;)n.push(`</li></${(m=o.pop())==null?void 0:m.tag}>`)}for(const u of e.split(`
`)){if(u.trim().startsWith("```")){c?(n.push(`<pre class="code"><code>${p(c.join(`
`))}</code></pre>`),c=null):(g(),h(),c=[]);continue}if(c){c.push(u);continue}const m=je.exec(u);if(m){g();const l=m[1].length,i=/\d/.test(m[2]),a=i?"ol":"ul";h(l);const f=o[o.length-1];f&&f.indent===l&&f.tag===a?n.push("</li>"):(f&&f.indent===l&&h(l-1),n.push(`<${a}>`),o.push({indent:l,tag:a}));const w=i?` value="${parseInt(m[2],10)}"`:"";n.push(`<li${w}>${s(m[3])}`);continue}if(!u.trim()){g();continue}if(o.length>0&&/^\s/.test(u)){n.push(`<br>${s(u.trim())}`);continue}h();const d=/^#{1,6}\s+(.*)$/.exec(u);d?(g(),n.push(`<p><strong>${s(d[1].replaceAll("**",""))}</strong></p>`)):r.push(u)}return c&&n.push(`<pre class="code"><code>${p(c.join(`
`))}</code></pre>`),g(),h(),n.join("")}function Ce(e,t){const s=new Map(t.map(n=>[n.rank,ce(n.url)]));return le(e,n=>n.replace(/\[(\d+)\]/g,(o,r)=>{const c=s.get(Number(r));return c?`<a class="evidence-reference" href="${k(c)}" target="_blank" rel="noopener noreferrer" aria-label="Open source ${r}">${o}</a>`:o}))}function He(e){return`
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
      ${We(e.workspaces)}
    </section>

    <section class="navigation-group session-navigation">
      <h2>Sessions</h2>
      ${Ie(e.sessions)}
    </section>
  `}function Ie(e){return e.length===0?`
      <p class="navigation-empty">No sessions</p>
    `:e.map(t=>`
        <button
          type="button"
          class="session-button"
          data-session="${k(t.name)}"
        >
          ${p(t.name)}
        </button>
      `).join("")}function We(e){return e.length===0?`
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
      `).join("")}function xe(e){return`
    <p class="pending-question">${p(e)}</p>
    <section class="loading">
      <div class="spinner"></div>
      <p><span class="loading-stage">Working...</span> <span class="loading-time" aria-hidden="true"></span></p>
    </section>
  `}function Oe(){return'<p class="stopped-note">Stopped. Your question is still in the box below.</p>'}function J(e){return`
    <section class="error-card">
      <h2>That didn't work</h2>
      <p>${p(e)}</p>
    </section>
  `}function Re(e){const t=e.sessions.length>0?`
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
  `}function Pe(e){const{sessionList:t,selectedSession:s,selectedWorkspace:n,getResourceSelection:o,createWorkspace:r,openSession:c,openWorkspace:g}=e;function h(d){const{session:l,workspace:i}=d;t.querySelectorAll(".session-button").forEach(a=>{a.classList.toggle("selected",!i&&a.dataset.session===l)}),t.querySelectorAll(".workspace-button").forEach(a=>{a.classList.toggle("selected",a.dataset.workspace===i)}),t.querySelectorAll(".workspace-session-button").forEach(a=>{a.classList.toggle("selected",a.dataset.workspace===i&&a.dataset.session===l)})}function u(d){const{session:l,workspace:i}=d;s.textContent=l?`Selected: ${l}`:"No session selected",n.textContent=i?`Selected: ${i}`:"No workspace selected",h(d)}async function m(){try{const d=await qe();t.innerHTML=He(d);const l=t.querySelector("#new-workspace");l==null||l.addEventListener("click",async()=>{await r()}),t.querySelectorAll(".session-button").forEach(i=>{i.addEventListener("click",async()=>{const a=i.dataset.session||"";a&&await c(a,null)})}),t.querySelectorAll(".workspace-button").forEach(i=>{i.addEventListener("click",()=>{const a=i.dataset.workspace||"",f=d.workspaces.find(w=>w.name===a);f&&g(f)})}),t.querySelectorAll(".workspace-session-button").forEach(i=>{i.addEventListener("click",async()=>{const a=i.dataset.session||"",f=i.dataset.workspace||"";!a||!f||await c(a,f)})}),h(o())}catch(d){t.innerHTML=`
        <p class="navigation-empty">
          Unable to load navigation: ${p(String(d))}
        </p>
      `}}return{refresh:m,renderSelection:u}}function Ue(e){switch(e==null?void 0:e.stage){case"followup":return"Reading your question...";case"search":return"Searching the web...";case"answer":return e.sources>0?`Writing an answer from ${e.sources} source${e.sources===1?"":"s"}...`:"Writing an answer...";default:return"Working..."}}function De(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),e=>e.toString(16).padStart(2,"0")).join("")}function Fe(e){const t=(e??"").replace(/```[\s\S]*?(```|$)|`[^`\n]+`/g,"");return new Set([...t.matchAll(/\[(\d+)\]/g)].map(s=>Number(s[1])))}function B(e){var n;const t=Fe(e.answer),s=((n=e.evidence)==null?void 0:n.results)??[];return{cited:s.filter(o=>t.has(o.rank)),uncited:s.filter(o=>!t.has(o.rank))}}function ue(e,t){return`${e} ${t}${e===1?"":"s"}`}function Je(e,t){const s=Math.floor((t.getTime()-Date.parse(e))/6e4);if(!Number.isFinite(s))return"";if(s<2)return"just now";if(s<60)return`${s} minutes ago`;const n=Math.floor(s/60);return n<48?`${ue(n,"hour")} ago`:`${Math.floor(n/24)} days ago`}function Be(e){const t=/^(\d{4})-(\d{2})-(\d{2})/.exec(e.published??"");if(!t)return"date unknown";const s="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[Number(t[2])-1];return s?`${Number(t[3])} ${s} ${t[1]}`:"date unknown"}function Qe(e,t){var c,g,h,u;const s=((c=e.evidence)==null?void 0:c.results)??[],n=e.retrieval;if(s.length===0)return(h=(g=e.evidence)==null?void 0:g.pictures)!=null&&h.length?"Free pictures from Wikipedia":n!=null&&n.web_status?"No web sources found":e.mode==="ai_only"||(n==null?void 0:n.status)!=="needs_clarification"&&(n==null?void 0:n.status)!=="insufficient_context"&&((u=e.intent)==null?void 0:u.route)!=="about_app"?"From the model's own knowledge, no sources used":"";const o=[ue(s.length,"source")];e.mode!=="web_only"&&o.push(`${B(e).cited.length} cited`);const r=n!=null&&n.fetched_at?Je(n.fetched_at,t):"";return r&&o.push(`searched ${r}`),o.join(" · ")}function Ve(e){var n;const t=e.retrieval,s=[];return t!=null&&t.understood_as&&s.push(`Understood as: ${t.understood_as}`),t!=null&&t.searched_for&&s.push(`Spelling corrected. Searched for: ${t.searched_for}`),(t==null?void 0:t.web_status)==="stale"&&s.push("A new search was not possible, so these are older saved results."),s.push(...(t==null?void 0:t.warnings)??[]),e.mode==="integrated"&&(((n=e.evidence)==null?void 0:n.results)??[]).length>0&&B(e).cited.length===0&&s.push("The answer cites none of its sources. Check its claims."),s}function ze(e,t){const{details:s}=e;if(!s)return null;const{web:n,route:o,understood_as:r}=s;return{ok:!0,mode:"integrated",query:"",session:t,workspace:null,answer:e.content,evidence:{results:s.sources,pictures:s.pictures},accounting:null,intent:{route:o??"",reason:""},retrieval:{status:o==="needs_clarification"?o:"used",reason:null,web_status:n?n.status??"used":null,searched_for:n==null?void 0:n.searched_for,understood_as:r,fetched_at:n==null?void 0:n.fetched_at,warnings:(n==null?void 0:n.warnings)??[]},elapsed_ms:0,error:null}}function Ye(e){var t;return e.answer?e.answer:((t=e.retrieval)==null?void 0:t.status)==="insufficient_context"?"I can't tell what this refers to. Open the session it belongs to, or ask again with the details.":"No answer returned."}function Ge(e){const t=ce(e.url),s=p(e.title||"Untitled"),o=[t?new URL(t).hostname.replace(/^www\./,""):e.path||e.source_type||"",t?Be(e):""].filter(Boolean);return`
    <li class="source">
      <span class="source-rank">${e.rank}</span>
      <div class="source-body">
        ${t?`<a class="result-title" href="${k(t)}" target="_blank" rel="noopener noreferrer">${s}</a>`:`<strong class="result-title">${s}</strong>`}
        <div class="source-about">${p(o.join(" · "))}</div>
        ${e.snippet?`<details class="excerpt"><summary>Excerpt</summary><p>${p(e.snippet)}</p></details>`:""}
      </div>
    </li>
  `}function F(e){return`<ul class="source-list">${e.map(Ge).join("")}</ul>`}function de(e){const t=Qe(e,new Date);return`
    ${t?`<p class="trust-summary">${p(t)}</p>`:""}
    ${Ve(e).map(s=>`<p class="trust-warning">${p(s)}</p>`).join("")}
  `}function pe(e){return`
    <details class="debug">
      <summary>Raw response</summary>
      <pre>${p(JSON.stringify(e,null,2))}</pre>
    </details>
  `}function fe(e){return e.length===0?"":`
    <section class="chat">
      ${e.map(t=>Ke(t)).join("")}
    </section>
  `}function I(e,t){const s=e==="user";return`
    <article class="message ${s?"user-message":"assistant-message"}">
      <div class="avatar${s?"":" bot"}">${s?"●":"◎"}</div>
      <div class="message-body">
        <div class="message-label${s?"":" assistant-label"}">${s?"You":"Local AI Search"}</div>
        ${t}
      </div>
    </article>
  `}function he(e){var n,o;const{cited:t,uncited:s}=B(e);return`
    <div class="answer">${Ce(Ye(e),((n=e.evidence)==null?void 0:n.results)??[])}</div>
    ${_e(((o=e.evidence)==null?void 0:o.pictures)??[])}
    ${de(e)}
    ${t.length>0?`<section class="sources"><h3>Sources cited</h3>${F(t)}</section>`:""}
    ${s.length>0?`<details class="sources"><summary>Found but not cited (${s.length})</summary>${F(s)}</details>`:""}
  `}function Ke(e){return`
    <section class="chat-turn">
      ${I("user",`<p>${p(e.query)}</p>`)}
      ${I("assistant",he(e.response)+pe(e.response))}
    </section>
  `}function Xe(e){return e.messages.length===0?`
      <section class="empty-state">
        <h2>Empty session</h2>
        <p>This session does not contain any messages yet.</p>
      </section>
    `:`
    ${e.first>0?`<button type="button" id="earlier-messages" class="earlier-messages">Show earlier messages (${e.first} more)</button>`:""}
    <section class="chat">
      ${e.messages.map(t=>{if(t.role==="user")return I("user",`<p>${p(t.content)}</p>`);const s=ze(t,e.name);return I("assistant",s?he(s):`<div class="answer">${le(t.content)}</div>`)}).join("")}
    </section>
  `}function Ze(e){var s;const t=((s=e.evidence)==null?void 0:s.results)??[];return`
    <section class="search-results">
      <h2>${p(e.query)}</h2>
      ${de(e)}
      ${F(t)}
      ${pe(e)}
    </section>
  `}function et(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,state:r,setBusy:c,setResourceSelection:g,getLoadedSessionHtml:h,refreshNavigation:u}=e;let m=!1,d=null;async function l(f){const w=Date.now(),y=(S,M)=>{const $=t.querySelector(S);$&&$.textContent!==M&&($.textContent=M)},b=window.setInterval(()=>{if(d!==f){window.clearInterval(b);return}y(".loading-time",`${Math.round((Date.now()-w)/1e3)} s`)},1e3);let _=null;for(;d===f;)try{const S=await Ee(f,_);if(d!==f||S.stage==="done")return;_=S.stage,y(".loading-stage",Ue(S))}catch{return}}async function i(){if(!d)return!1;try{return(await Ae(d)).stopping}catch{return!1}}async function a(f){var X,Z,ee;f.preventDefault();const w=r.selection.session,y=r.selection.workspace,b=n.value.trim(),_=r.mode;if(!b||m)return;const S=()=>`${h()}${fe(o)}`,M=_==="web_only"?"":S();m=!0,c(!0),s.hidden=!0,t.innerHTML=`${M}${xe(b)}`,(X=t.lastElementChild)==null||X.scrollIntoView({block:"end"});const $=t.lastElementChild,U=De();d=U,l(U);try{const v=await Ne(b,_,w,y,U);if(!($!=null&&$.isConnected)){await u();return}if(g({session:v.session,workspace:v.workspace}),n.value="",v.mode==="web_only"){t.innerHTML=Ze(v);return}o.push({query:b,response:v}),t.innerHTML=S();const j=t.querySelectorAll(".chat-turn");(Z=j[j.length-1])==null||Z.scrollIntoView({block:"start"}),await u()}catch(v){if($!=null&&$.isConnected){const j=v instanceof ae&&v.type==="cancelled";t.innerHTML=`${M}${j?Oe():J(v instanceof Error?v.message:"Unknown error")}`,(ee=t.lastElementChild)==null||ee.scrollIntoView({block:"end"}),j&&n.focus()}}finally{m=!1,d=null,c(!1)}}return{submit:a,stop:i}}function tt(e){const{output:t,emptyState:s,queryInput:n,chatTurns:o,setResourceSelection:r,setLoadedSessionHtml:c}=e;function g(){const l=window.prompt("New session name:"),i=l==null?void 0:l.trim();i&&(h+=1,r({session:i,workspace:null}),o.length=0,c(""),t.innerHTML="",s.hidden=!1,n.value="",n.focus())}let h=0;async function u(l,i){var f;const a=++h;r({session:l,workspace:i}),o.length=0,c(""),t.innerHTML="",s.hidden=!0,n.value="";try{const w=await se(l);if(a!==h)return;m(w,a),(f=t.lastElementChild)==null||f.scrollIntoView({block:"end"})}catch(w){a===h&&(t.innerHTML=J(w instanceof Error?w.message:"Unable to load session"))}}function m(l,i){const a=Xe(l);c(a),t.innerHTML=`${a}${fe(o)}`,d={history:l,request:i}}let d=null;return t.addEventListener("click",async l=>{const i=l.target instanceof Element?l.target.closest("#earlier-messages"):null;if(!i||!d)return;const{history:a,request:f}=d;i.disabled=!0;try{const w=await se(a.name,a.first);if(f!==h||!i.isConnected||t.querySelector(".loading")){i.disabled=!1;return}const y=t.closest(".conversation"),b=y?y.scrollHeight-y.scrollTop:0;m({...a,first:w.first,messages:[...w.messages,...a.messages]},f),y&&(y.scrollTop=y.scrollHeight-b)}catch{i.disabled=!1,i.textContent="Could not load earlier messages. Try again"}}),{startNew:g,open:u}}function st(e){const{output:t,emptyState:s,chatTurns:n,setResourceSelection:o,setLoadedSessionHtml:r,refreshNavigation:c}=e;function g(u){o({session:null,workspace:u.name}),n.length=0,r(""),t.innerHTML=Re(u),s.hidden=!0}async function h(){const u=window.prompt("New workspace name:"),m=u==null?void 0:u.trim();if(m)try{const d=await Te(m);await c(),g(d)}catch(d){t.innerHTML=J(d instanceof Error?d.message:"Unable to create workspace"),s.hidden=!0}}return{create:h,open:g}}const x=document.querySelector("#app");if(!x)throw new Error("missing #app");x.innerHTML=`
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
`;const O=document.querySelector("#query-form"),Q=document.querySelector("#session-list"),me=document.querySelector("#selected-session"),ge=document.querySelector("#selected-workspace"),we=document.querySelector("#new-session"),T=document.querySelector("#query"),W=document.querySelector("#mode"),R=document.querySelector("#output"),P=document.querySelector("#empty-state");if(!O||!Q||!me||!ge||!we||!T||!W||!R||!P)throw new Error("missing UI elements");const L={selection:{session:null,workspace:null},mode:"integrated"},V=[];let z="";const ye=new URLSearchParams(window.location.search),oe=ye.get("query"),C=ye.get("mode");function Y(e){L.selection={session:e.session,workspace:e.workspace},H.renderSelection(L.selection)}const $e=tt({output:R,emptyState:P,queryInput:T,chatTurns:V,setResourceSelection:Y,setLoadedSessionHtml:e=>{z=e}}),H=Pe({sessionList:Q,selectedSession:me,selectedWorkspace:ge,getResourceSelection:()=>L.selection,createWorkspace:()=>re.create(),openSession:(e,t)=>$e.open(e,t),openWorkspace:e=>{re.open(e)}}),re=st({output:R,emptyState:P,chatTurns:V,setResourceSelection:Y,setLoadedSessionHtml:e=>{z=e},refreshNavigation:H.refresh}),D=O.querySelector("#ask"),q=O.querySelector("#stop"),ve=et({setBusy:e=>{D&&q&&(D.hidden=e,D.disabled=e,q.hidden=!e,q.disabled=!1)},output:R,emptyState:P,queryInput:T,chatTurns:V,state:L,setResourceSelection:Y,getLoadedSessionHtml:()=>z,refreshNavigation:H.refresh}),E=x.querySelector(".app-shell"),A=x.querySelector("#toggle-navigation");function G(e){E==null||E.classList.toggle("navigation-open",e),A==null||A.setAttribute("aria-expanded",String(e))}A==null||A.addEventListener("click",()=>{G(!(E!=null&&E.classList.contains("navigation-open")))});Q.addEventListener("click",e=>{e.target instanceof Element&&e.target.closest("button")&&G(!1)});we.addEventListener("click",()=>{G(!1),$e.startNew()});W.addEventListener("change",()=>{L.mode=W.value});q==null||q.addEventListener("click",async()=>{q.disabled=!0,await ve.stop()||(q.disabled=!1)});O.addEventListener("submit",async e=>{await ve.submit(e)});oe&&(T.value=oe);(C==="integrated"||C==="ai_only"||C==="web_only")&&(L.mode=C,W.value=C);H.renderSelection(L.selection);H.refresh();const nt=300*1e3;let ie=-1/0;function K(){performance.now()-ie>nt&&(ie=performance.now(),Le().catch(()=>{}))}K();T.addEventListener("focus",K);T.addEventListener("input",K);
