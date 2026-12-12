const $=s=>document.querySelector(s);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const api=async(url,opt)=>{const r=await fetch(url,opt);const j=await r.json();if(!r.ok)throw new Error(j.error||"request failed");return j};
const post=(url,body)=>api(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body||{})});
const EX=["Espresso machine at store 114 is leaking and the queue is building","Freezer reads -4 C and ice cream is melting, store 120","Card payments failing at every register, store 143","Barista called in sick and I'm alone on the morning shift","Smell of gas near the oven","Ran out of oat milk and cups, delivery did not arrive"];
let selected=null,A={manual_minutes:6,review_minutes:4,auto_minutes:1,hourly_cost:25},P={stores:1000,per_store_week:2};
const tags=i=>`<span class="tag p${i.priority}">${esc(i.priority_label)}</span><span class="tag">${esc(i.category_label)}</span>${i.systemic?'<span class="tag sys">Outage pattern</span>':''}${i.duplicate_of?'<span class="tag">Duplicate</span>':''}`;
const q=o=>new URLSearchParams(o).toString();

async function kpis(){const m=await api("/api/metrics?"+q(A));window.M=m;const s=m.savings;
 $("#kpis").innerHTML=[
 [m.total,"incidents triaged",m.duplicates_linked+(m.duplicates_linked==1?" duplicate":" duplicates")+" linked"],
 [Math.round(m.auto_rate*100)+"%","handled without a person","measured on the data"],
 [m.median_triage_ms+" ms","median triage time","measured"],
 [m.open,"open now",m.open_p1+" critical"],
 [m.sla_breached,"past their SLA",m.sla_at_risk+" at risk"],
 [s.hours_saved+" h","hours saved (modelled)",s.percent_saved+"% of manual effort"]].map((k,i)=>`<div class="kpi ${i==4&&k[0]>0?"warn":""}"><b>${esc(k[0])}</b><span>${k[1]}</span><small>${esc(k[2])}</small></div>`).join("");
 const d=Object.values(m.daily),mx=Math.max(1,...d);
 window.chart=`<div class="muted">Incidents per day</div><div class="chart">${d.map(v=>`<div title="${v}" style="height:${100*v/mx}%"></div>`).join("")}</div>`;
 roi();}

async function roi(){const m=window.M;if(!m)return;const p=await api("/api/projection?"+q({...A,stores:P.stores,per_store_week:P.per_store_week,human_rate:m.human_rate}));
 const sl=(k,l,min,max,step,v,obj)=>`<div class="slider"><label><span>${l}</span><b id="v_${k}">${v}</b></label><input type="range" min="${min}" max="${max}" step="${step}" value="${v}" data-k="${k}" data-o="${obj}"></div>`;
 $("#roi").innerHTML=`<div class="muted">Assumptions</div>${sl("manual_minutes","Minutes to triage by hand",1,20,0.5,A.manual_minutes,"A")}${sl("review_minutes","Minutes to review a flagged case",1,20,0.5,A.review_minutes,"A")}${sl("auto_minutes","Minutes to glance at an auto-handled case",0,5,0.5,A.auto_minutes,"A")}${sl("hourly_cost","Loaded hourly cost (USD)",10,80,1,A.hourly_cost,"A")}
 <div class="muted" style="margin-top:12px">Scale (what-if, using this demo's person-needed rate of ${Math.round(m.human_rate*100)}%)</div>${sl("stores","Stores",50,5000,50,P.stores,"P")}${sl("per_store_week","Incidents per store per week",0.5,10,0.5,P.per_store_week,"P")}
 <div style="margin-top:10px"><span class="big">${p.hours_saved.toLocaleString()} h</span> <span class="muted">per year, about $${Math.round(p.cost_saved).toLocaleString()}</span><div class="muted">${p.incidents_per_year.toLocaleString()} incidents a year · ${p.percent_saved}% less triage effort · modelled estimate, not measured</div></div><div style="margin-top:12px">${window.chart||""}</div>`;
 document.querySelectorAll("#roi input").forEach(el=>el.oninput=()=>{(el.dataset.o=="A"?A:P)[el.dataset.k]=+el.value;$("#v_"+el.dataset.k).textContent=el.value;clearTimeout(window.t);window.t=setTimeout(kpis,150)});}

async function rows(){const f={status:$("#fstatus").value,category:$("#fcat").value};Object.keys(f).forEach(k=>!f[k]&&delete f[k]);
 const list=await api("/api/incidents?"+q(f));
 $("#rows").innerHTML=list.map(i=>`<tr class="clk ${i.id==selected?"sel":""}" data-id="${i.id}"><td>${i.id.replace("INC-","")}</td><td>${esc(i.text.slice(0,70))}${i.text.length>70?"…":""}<div class="muted">store ${esc(i.store_id||"?")}</div></td><td>${tags(i)}<div class="muted">${esc(i.status.replace("_"," "))}</div></td></tr>`).join("")||`<tr><td colspan=3 class="muted">Nothing matches.</td></tr>`;
 document.querySelectorAll("#rows tr[data-id]").forEach(r=>r.onclick=()=>show(r.dataset.id));}

async function show(id){selected=id;const i=await api("/api/incidents/"+id);const g=i.guidance;
 const acts=i.actions.map(a=>`<div class="act ${a.status=="pending_approval"?"pending":""}"><b>${esc(a.title)}</b> <span class="tag st">${esc(a.status.replace("_"," "))}</span>${a.cost_estimate?`<span class="muted"> est. $${a.cost_estimate}</span>`:""}<div class="muted">to ${esc(a.to)}${a.decided_by?` · decided by ${esc(a.decided_by)}`:""}</div>
 ${a.status=="pending_approval"?`<div class="row"><button data-a="${a.id}" data-v="approve">Approve</button><button class="ghost" data-a="${a.id}" data-v="reject">Reject</button></div>`:""}</div>`).join("");
 $("#detail").innerHTML=`<h2>${esc(i.id)} · store ${esc(i.store_id||"?")}</h2><div>${tags(i)}<span class="tag st">${esc(i.status.replace("_"," "))}</span></div>
 <p>${esc(i.text)}</p><div class="kv">Routed to <b>${esc(i.team)}</b> · confidence <b>${Math.round(i.confidence*100)}%</b> · SLA due <b>${esc(i.sla_due.replace("T"," ").replace("Z"," UTC"))}</b></div>
 <div class="box"><b>Why this triage</b><ul style="margin:6px 0 0;padding-left:18px">${i.reasons.map(r=>`<li>${esc(r)}</li>`).join("")}</ul></div>
 ${g?`<div class="box"><b>Safe first steps</b> <span class="muted">from ${esc(g.citations[0]||g.runbook)}</span><ol style="margin:6px 0 0;padding-left:20px">${g.steps.map(s=>`<li>${esc(s)}</li>`).join("")}</ol><div class="muted" style="margin-top:6px">Escalate when: ${esc(g.escalate_when)}</div></div>`:""}
 <b>Actions</b>${acts||'<p class="muted">None.</p>'}
 <div class="row">${i.status=="guided"?'<button data-fb="1">Steps fixed it</button><button class="ghost" data-fb="0">Still broken</button>':""}${i.status!="resolved"&&i.status!="linked"?'<button class="ghost" data-res="1">Mark resolved</button>':""}</div>
 ${i.status=="needs_review"?`<div class="row"><select id="newcat">${["safety","food_safety","equipment","facilities","it_pos","supply","staffing"].map(c=>`<option>${c}</option>`).join("")}</select><button data-cat="1">Set category</button></div>`:""}
 <div class="err" id="derr"></div><div class="box"><b>Audit trail</b>${i.audit.map(a=>`<div class="muted">${esc(a.ts.slice(11,19))} · ${esc(a.event.replace("_"," "))} · ${esc(a.actor)}</div>`).join("")}</div>`;
 const run=async fn=>{try{await fn();await refresh();await show(id)}catch(e){$("#derr").textContent=e.message}};
 document.querySelectorAll("[data-a]").forEach(b=>b.onclick=()=>run(()=>post(`/api/incidents/${id}/actions/${b.dataset.a}/${b.dataset.v}`,{who:"Demo reviewer"})));
 document.querySelectorAll("[data-fb]").forEach(b=>b.onclick=()=>run(()=>post(`/api/incidents/${id}/feedback`,{worked:b.dataset.fb=="1"})));
 document.querySelectorAll("[data-res]").forEach(b=>b.onclick=()=>run(()=>post(`/api/incidents/${id}/resolve`,{who:"Demo reviewer"})));
 document.querySelectorAll("[data-cat]").forEach(b=>b.onclick=()=>run(()=>post(`/api/incidents/${id}/category`,{category:$("#newcat").value,who:"Demo reviewer"})));}

async function refresh(){await Promise.all([kpis(),rows()])}
$("#chips").innerHTML=EX.map((e,i)=>`<button class="chip" data-i="${i}">${esc(e.slice(0,38))}…</button>`).join("");
document.querySelectorAll(".chip").forEach(c=>c.onclick=()=>{$("#text").value=EX[c.dataset.i]});
$("#go").onclick=async()=>{$("#err").textContent="";$("#go").disabled=true;try{const i=await post("/api/incidents",{text:$("#text").value,store_id:$("#store").value});$("#text").value="";
 $("#result").innerHTML=`<div class="box"><div>${tags(i)}</div><div class="kv">Routed to <b>${esc(i.team)}</b> in <b>${i.triage_ms} ms</b> · status <b>${esc(i.status.replace("_"," "))}</b></div></div>`;await refresh();await show(i.id)}catch(e){$("#err").textContent=e.message}$("#go").disabled=false};
$("#fstatus").onchange=$("#fcat").onchange=rows;refresh();
