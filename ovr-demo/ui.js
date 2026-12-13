"use strict";
const app = document.querySelector("#app");
let lang = localStorage.getItem("ovr-lang") === "en" ? 1 : 0;
let activeAction = null;
let schema, state, current = "home", tracking = null, selected = null;
const t = (ar, en) => lang ? en : ar;
const tr = pair => pair[lang];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const field = (n,k) => schema.sections[n].fields.find(f => f.key === k);
const actionFields = {resubmit:[3,2,1,4,6,5],assess:[7,8,9,12],review:[10,11],return:[16],respond:[13],"reporter-feedback":[14],"manager-feedback":[15],close:[11]};
const stages = {
  intake:["مراجعة وتدقيق إدارة المخاطر","Risk Management intake"],
  assessment:["التقييم الأولي","Initial assessment"],review:["مراجعة المخاطر","Risk review"],
  response:["خطة منع التكرار","Prevention plan"],
  feedback:["تأكيد مراجعة الرد","Feedback review"],closed:["مغلق","Closed"],returned:["مسترجع","Returned"]
};
const actions = {
  resubmit:["تعديل البلاغ وإعادة إرساله","Amend and resubmit report"],
  return:["إرجاع البلاغ للمُبلّغ","Return to reporter"],
  route:["إحالة لرئيس القسم بعد التدقيق","Refer to department head after screening"],
  receive:["تأكيد استلام البلاغ","Acknowledge receipt"],assess:["إرسال التقييم","Submit assessment"],
  review:["اعتماد التقييم وإحالة البلاغ","Approve and route"],respond:["إرسال خطة منع التكرار","Submit prevention plan"],
  "reporter-feedback":["إرسال مراجعة المُبلّغ","Submit reporter feedback"],
  "manager-feedback":["إرسال مراجعة المدير","Submit manager feedback"],close:["إغلاق البلاغ","Close report"]
};
const errors = {
  quality_unavailable:["قسم إدارة الجودة غير متاح. تواصل مع مسؤول النظام.","Quality Management is unavailable. Contact the administrator."],
  signature_badge_missing:["اطلب من مسؤول النظام تسجيل رقمك الوظيفي في حسابك قبل التوقيع.","Ask the administrator to add your employee number before signing."],
  english_name_invalid:["اكتب الاسم الإنجليزي بأحرف لاتينية.","Enter the English spelling using Latin letters."],
  account_has_history:["للحساب سجل بلاغات. عطّله لحفظ تاريخه.","Disable this account to preserve its report history."],
  too_many_requests:["محاولات كثيرة. حاول بعد خمس دقائق.","Too many attempts. Try again in five minutes."],
  account_pending:["حسابك بانتظار موافقة مسؤول النظام.","Your account is awaiting administrator approval."],
  account_disabled:["الحساب معطّل. تواصل مع مسؤول النظام.","This account is disabled. Contact the administrator."],
  email_domain:["اختر نطاق البريد الوظيفي.","Select a work email domain."],
  password_policy:["اختر كلمة مرور من 8 خانات على الأقل، غير شائعة وتختلف عن اسم المستخدم والبريد وكلمة المرور الحالية.","Choose a password of at least 8 characters, different from common passwords, your username, email and current password."],
  username_taken:["اسم المستخدم مستخدم بالفعل.","That username is already taken."],
  credentials:["اسم المستخدم أو كلمة المرور غير صحيحة.","Incorrect username or password."],
  save_mismatch:["تعذّر تأكيد التعديل. راجع القيم ثم أعد الحفظ.","Could not confirm the change. Review the values and save again."],
  invalid_mobile:["أدخل رقم جوال يبدأ بـ 05 ويتكوّن من 10 أرقام. يجب أن تتنوع الأرقام الثمانية الأخيرة.","Enter a 10-digit mobile number starting with 05. The last eight digits cannot all be identical."],
  digits:["استخدم الأرقام الإنجليزية من 0 إلى 9 في الحقول الرقمية.","Use the digits 0–9 in numeric fields."],
  invalid:["راجع البيانات المدخلة.","Check the entered values."],required:["أكمل الحقول المطلوبة والملاحظات عند عدم الرضا.","Complete required fields and explain any dissatisfaction."],
  factors:["اختر ثلاثة عوامل مساهمة كحد أقصى.","Choose up to three contributing factors."],dates:["تحقق من تسلسل وقت الحدث والاكتشاف ومن أن الوقت ليس في المستقبل.","Check that discovery follows the event and is not in the future."],
  denied:["هذه العملية غير متاحة لهذا الحساب أو في حالة البلاغ الحالية.","This action is unavailable for this account or report stage."],
  missing:["تعذّر العثور على البلاغ بهذا الرقم والمفتاح.","No report matches this reference and key."],
  unavailable:["النظام مشغول مؤقتًا. أعد المحاولة بعد قليل.","The service is temporarily busy. Please try again shortly."],
  internal:["تعذّر إكمال الطلب. تواصل مع الدعم إذا استمرت المشكلة.","The request could not be completed. Contact support if this continues."],
  timeout:["انتهت مهلة إرسال الطلب. أعد المحاولة.","The request timed out. Please try again."],
  network:["تعذّر الاتصال بالنظام.","Could not reach the system."]
};
let lastInteraction=Date.now();
for(const event of ["pointerdown","keydown"])document.addEventListener(event,()=>{lastInteraction=Date.now();},{passive:true});
async function api(path, data) {
  if(path==="register" || (path==="create" && data?.[5]?.anonymous)){
    const work=await api("work/"+path);
    if(work.difficulty){
      const prefix="0".repeat(work.difficulty), encoder=new TextEncoder();
      for(let nonce=0;;nonce++){
        const bytes=new Uint8Array(await crypto.subtle.digest("SHA-256",encoder.encode(work.challenge+":"+nonce)));
        if(Array.from(bytes.slice(0,3),x=>x.toString(16).padStart(2,"0")).join("").startsWith(prefix)){
          data={...data,proof:{challenge:work.challenge,nonce}};break;
        }
      }
    }
  }
  const options = data === undefined ? {} : {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)};
  if(Date.now()-lastInteraction>20000 && data===undefined)options.headers={"X-OVR-Passive":"1"};
  let response;
  try { response = await fetch("/api/" + path, options); }
  catch { throw new Error("network"); }
  const body = await response.json();
  if (!response.ok) throw new Error(body.error);
  return body;
}
function button(label, id, css="") {
  return '<button type="button" class="' + css + '" id="' + id + '">' + esc(label) + '</button>';
}
function on(id, event, fn) {
  const el = document.getElementById(id);
  if (el) el.addEventListener(event, async e => {
    try { await fn(e); }
    catch (err) { notice(tr(errors[err.message] || errors.network), true); }
  });
}
function notice(message, error=false) {
  const el = document.querySelector("#notice");
  if (!el) return;
  el.textContent = message;
  el.className = error ? "notice error" : "notice";
  el.scrollIntoView({block:"nearest"});
}
function heading(title, subtitle) {
  return '<div class="page-title"><h1>' + title + '</h1><p>' + subtitle + '</p></div>';
}
const facilityLabel = () => t("تجمع حائل الصحي - مستشفى الولادة والأطفال", "Hail Health Cluster - Maternity and Children's Hospital");
function refreshHeader() {
  document.querySelector("#facility-footer").textContent = facilityLabel();
  document.documentElement.lang = lang ? "en" : "ar";
  document.documentElement.dir = lang ? "ltr" : "rtl";
  document.querySelector("#hospital").textContent = t("مستشفى الولادة والأطفال","Maternity and Children's Hospital");
  document.querySelector("#quality").textContent = t("قسم الجودة وسلامة المرضى","Quality and Patient Safety Department");
  document.querySelector("#language").textContent = lang ? "العربية" : "English";
}
let reportFilter="all";

function closeAccountMenu(event){
  const menu=document.getElementById("account-menu");
  if(!menu || menu.hidden)return;
  if(event.type!=="scroll" && event.target.closest?.("#account-page,#account-menu"))return;
  menu.hidden=true;
  document.getElementById("account-page").setAttribute("aria-expanded","false");
}
document.addEventListener("pointerdown",closeAccountMenu);
document.addEventListener("focusin",closeAccountMenu);
window.addEventListener("scroll",closeAccountMenu,{capture:true,passive:true});
let displayedPage=null;
function render() {
  const pageKey=JSON.stringify([state.account,current,current==="detail"?selected?.id:null]);
  const navigating=displayedPage!==pageKey;
  displayedPage=pageKey;
  activeAction=null;
  refreshHeader();
  const loggedIn=Boolean(state.account);
  const accountButton=document.querySelector("#account-page");
  accountButton.hidden=!loggedIn;
  const about=document.querySelector("#about-site");
  about.hidden=loggedIn || current!=="home";
  document.querySelector("#about-label").textContent=t("حول الموقع","About");
  about.onclick=()=>{current="about";render();};
  accountButton.textContent=t("حسابي","My account");
  document.querySelector("#account-menu")?.remove();
  accountButton.setAttribute("aria-expanded","false");
  accountButton.setAttribute("aria-controls","account-menu");
  const canReview=loggedIn && !state.profile.needs_setup && ["manager","admin"].includes(state.profile.role);
  const pendingCount=state.pending_accounts?.length||0;
  if(canReview && pendingCount){
    const badge=document.createElement("span");
    badge.className="pending-account-badge";
    badge.textContent=pendingCount;
    accountButton.append(" ",badge);
    accountButton.setAttribute("aria-label",t("حسابي، طلبات بانتظار الاعتماد","My account, pending registrations")+" ("+pendingCount+")");
  } else accountButton.removeAttribute("aria-label");
  accountButton.insertAdjacentHTML("afterend",'<div id="account-menu" class="account-menu" hidden>'+(loggedIn?'<div class="account-menu-person"><strong>'+esc(tr(state.profile.names))+'</strong><small>'+esc(roleLabel())+'</small></div>':"")+
    button(t("حسابي","My account"),"open-account","outline")+
    (canReview?button(t("طلبات التسجيل","Registration requests")+(pendingCount?" ("+pendingCount+")":""),"open-registrations","outline"):"")+
    (canReview?button(t("طلبات الحسابات المرفوضة","Rejected registrations"),"open-rejected","outline"):"")+
    button(t("تسجيل الخروج","Sign out"),"quick-logout","outline")+'</div>');
  const accountMenu=document.querySelector("#account-menu");
  const allowLeave=()=>current!=="new" || window.confirm(t("مغادرة البلاغ دون حفظ المسودة؟","Leave without saving this draft?"));
  accountButton.onclick=()=>{
    accountMenu.hidden=!accountMenu.hidden;
    accountButton.setAttribute("aria-expanded",String(!accountMenu.hidden));
  };
  accountMenu.onkeydown=e=>{if(e.key==="Escape"){accountMenu.hidden=true;accountButton.setAttribute("aria-expanded","false");accountButton.focus();}};
  on("open-rejected","click",async()=>{if(allowLeave()){current="rejected";await refresh();}});
  on("open-registrations","click",async()=>{
    if(!allowLeave())return;
    current="registrations";render();await refresh();
  });
  on("open-account","click",()=>{if(allowLeave()){current="account";render();}});
  const isDraft=current==="new";
  const side=isDraft?'<aside class="draft-sidebar">'+button(t("إلغاء البلاغ","Cancel report"),"cancel-draft","cancel-draft")+'</aside>':"";
  const back=current!=="home" && !isDraft ? '<div class="controls">'+
    button(loggedIn?t("العودة للرئيسية","Back to dashboard"):t("تسجيل الدخول","Sign in"),"home","outline")+'</div>':"";
  app.innerHTML='<div class="'+(isDraft?"workspace":"guest-workspace")+'">'+side+
    '<div class="workspace-body">'+back+'<div id="notice" role="status"></div><div id="page"></div></div></div>';
  on("cancel-draft","click",()=>{
    if (!window.confirm(t("إلغاء البلاغ الجديد؟ لن تُحفظ البيانات المدخلة.","Cancel this new report? Entered information will not be saved."))) return;
    current="home";selected=null;tracking=null;render();
  });
  const logout=async ()=>{
    await api("logout",{});
    tracking=null; selected=null; reportFilter="all"; current="home"; await refresh();
  };
  on("logout","click",logout);
  on("quick-logout","click",()=>{if(allowLeave())return logout();});
  on("home","click",()=>{ current="home"; selected=null; tracking=null; render(); });
  if (current === "detail") detail();
  else if (current === "new") create();
  else if (current === "track") track();
  else if (current === "receipt") receipt();
  else if (current==="about" && !loggedIn) aboutSite();
  else if (current==="register" && !loggedIn) register();
  else if(state.profile?.role==="admin" && (state.profile.needs_setup || current==="admin-users")) administration();
  else if(state.profile?.role==="admin" && current==="home") adminHome();
  else if(state.profile?.role==="admin" && current==="admin-departments") departmentAdmin();
  else if(current==="rejected" && canReview) rejectedRequests();
  else if(current==="registrations" && ["admin","manager"].includes(state.profile?.role)) registrations();
  else if (current==="account" && loggedIn) myAccount();
  else if(state.profile?.role==="admin" && ["reports-register","quality-results"].includes(current)) reportRegister();
  else if(current==="reports-register" && ["risk","admin"].includes(state.profile?.role)) reportRegister();
  else if (loggedIn) overview();
  else login();
  if(navigating){
    const main=document.getElementById("page");
    main.tabIndex=-1;
    main.focus({preventScroll:true});
    window.scrollTo({top:0,left:0,behavior:"instant"});
  }
}
function roleLabel() {
  const role=state.profile.role;
  if(role==="admin") return t("مدير الجودة","Quality Director");
  if(role==="risk") return t("إدارة المخاطر","Risk Management");
  const department=tr(field(1,"reporting").choices[state.profile.department]);
  const unit=department.replace(/\s*\(مدير النظام\)\s*$/,"").replace(/\s*\(System Admin\)\s*$/i,"");
  return role==="manager"?t("رئيس "+unit,"Head of "+unit):t("موظف "+unit,unit+" employee");
}
function profile(account) {
  const name=tr(state.profile.names);
  const hour=Number(new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Riyadh",hour:"2-digit",hourCycle:"h23"}).format(new Date()));
  const greeting=hour<12?t("صباح الخير","Good morning"):t("مساء الخير","Good evening");
  return '<section class="profile"><div class="profile-main"><p class="profile-context">'+t("لوحة البلاغات","Reports dashboard")+'</p><h1>'+esc(greeting+(lang?", ":"، ")+name)+
    '</h1><p class="profile-role">'+esc(roleLabel(account))+'</p></div>'+
    '<time class="profile-date">'+esc(new Intl.DateTimeFormat(lang?"en-GB":"ar-SA-u-ca-gregory",{weekday:"long",day:"numeric",month:"long",timeZone:"Asia/Riyadh"}).format(new Date()))+'</time></section>';
}
function aboutSite(){
  document.querySelector("#page").innerHTML='<article class="about-site"><header class="about-title"><img src="/logo.png" alt="'+t("شعار تجمع حائل الصحي","Hail Health Cluster logo")+'"><h1>'+t("حول الموقع","About the site")+'</h1><p>'+t("نظام بلاغات الحوادث والوقائع","Occurrence Variance Reporting System")+'</p></header>'+
    '<section><h2>'+t("نبذة عن الموقع","About the system")+'</h2><p>'+
    t("منصة داخلية لقسم الجودة وسلامة المرضى في مستشفى الولادة والأطفال بتجمع حائل الصحي. تتيح للموظفين الإبلاغ بسرية عن الحوادث والمخاطر المحتملة، ومتابعة رد القسم المعني. تراجع إدارة المخاطر البلاغات مع الأقسام لدراسة أسبابها والعمل على منع تكرارها.",
      "This portal serves the Quality and Patient Safety Department at the Maternity and Children’s Hospital, Hail Health Cluster. Staff can report incidents and potential hazards confidentially and follow the responding department’s feedback. Risk Management reviews reports with the departments involved to understand their causes and prevent recurrence.")+'</p></section>'+
    '<section><h2>'+t("تواصل معنا","Contact us")+'</h2><p>'+t("للاستفسار عن إجراءات الإبلاغ، تواصل مع قسم الجودة وسلامة المرضى في مستشفى الولادة والأطفال.","For questions about incident reporting, contact the Quality and Patient Safety Department at the Maternity and Children’s Hospital.")+'</p><div id="about-contacts"></div></section>'+
    '<footer class="about-credit"><small>'+t("مطوّر النظام","System developer")+'</small><a class="developer-profile" href="https://www.linkedin.com/in/thamer-al-fraidy-108206277" target="_blank" rel="noopener noreferrer" dir="ltr"><span class="linkedin-mark" aria-hidden="true">in</span><span><strong>Thamer alfraidy</strong><small>LinkedIn</small></span><span aria-hidden="true">↗</span></a></footer></article>';
  if(schema.contact_email){
    const link=document.createElement("a");
    link.href="mailto:"+schema.contact_email;
    link.dir="ltr";
    link.textContent=schema.contact_email;
    document.querySelector("#about-contacts").append(link);
  }
}
function login() {
  document.querySelector("#page").innerHTML='<div class="access-layout">'+
    '<section class="access-intro"><div class="access-art" aria-hidden="true"><i></i><i></i><i></i></div><div class="access-copy"><h1>'+
    t("تقرير الحوادث والوقائع","Occurrence Variance Reporting")+'</h1><p>'+
    t("أبلغ عن الحوادث والمخاطر بسرية، وتابع الإجراءات المتخذة لمنع التكرار.","Confidentially report incidents and hazards, and follow the actions taken to prevent recurrence.")+
    '</p><div class="guest-actions">'+button(t("بلاغ مجهول","Anonymous report"),"guest-report","outline")+button(t("تتبّع بلاغ مجهول","Track anonymous report"),"guest-track","outline")+'</div></div></section><section class="access-card"><h2>'+t("تسجيل الدخول","Sign in")+'</h2><form id="login">'+
    '<label>'+t("اسم المستخدم","Username")+'<input id="username" dir="ltr" autocomplete="username" autocapitalize="none" spellcheck="false" pattern="[A-Za-z0-9]+(?:(?:[._+]|-)[A-Za-z0-9]+)*" maxlength="64" required></label>'+
    '<div class="access-password"><label>'+t("كلمة المرور","Password")+'<input id="password" dir="ltr" type="password" autocomplete="current-password" maxlength="128" required></label>'+
    button(t("إظهار","Show"),"show-password","access-toggle")+'</div>'+
    '<button type="submit">'+t("دخول","Sign in")+'</button></form>'+button(t("إنشاء حساب","Create account"),"register","outline register-link")+
    '</section></div>';
  on("guest-report","click",()=>{current="new";render();});
  on("guest-track","click",()=>{current="track";render();});
  on("register","click",()=>{current="register";render();});
  on("show-password","click",e=>{
    const input=document.querySelector("#password");
    const reveal=input.type==="password";
    input.type=reveal?"text":"password";
    e.currentTarget.textContent=reveal?t("إخفاء","Hide"):t("إظهار","Show");
  });
  on("username","input",e=>{e.target.value=e.target.value.replace(/[^A-Za-z0-9._+\-]/g,"");});
  on("login","submit",async e=>{
    e.preventDefault();
    const submit=e.target.querySelector("button");
    submit.disabled=true;
    try {
      await api("login",{username:document.querySelector("#username").value,password:document.querySelector("#password").value});
      await refresh();
    } finally { submit.disabled=false; }
  });
}
function mobileAttributes(){
  return 'dir="ltr" inputmode="numeric" autocomplete="tel-national" maxlength="10" pattern="05(?!([0-9])\\1{7}$)[0-9]{8}" title="'+esc(tr(errors.invalid_mobile))+'"';
}
function mobileField(profile={}) {
  return '<label>'+t("رقم الجوال","Mobile number")+'<input name="mobile" '+mobileAttributes()+' value="'+esc(profile.mobile||"")+'"></label>';
}
function badgeField(profile={}){
  return '<label>'+t("الرقم الوظيفي","Employee number")+'<input name="badge" inputmode="numeric" pattern="[0-9]{1,32}" maxlength="32" value="'+esc(profile.badge||"")+'"></label>';
}
function reporterContactFields(profile={}) {
  return badgeField(profile)+mobileField(profile)+'<label>'+t("المسمّى الوظيفي","Job title")+'<input name="title" autocomplete="organization-title" maxlength="120" value="'+esc(profile.title||"")+'"></label>';
}
function myAccount() {
  const profile=state.profile;
  const role=roleLabel(state.account);
  document.querySelector("#page").innerHTML='<section class="account-hero"><div>'+
    '<p>'+t("حسابي","My account")+'</p><h1>'+esc(tr(profile.names))+'</h1><span>'+esc(role)+'</span></div></section>'+
    '<div class="account-layout"><section class="panel account-identity"><h2>'+t("معلومات الحساب","Account information")+'</h2>'+
    '<dl><div><dt>'+t("اسم المستخدم","Username")+'</dt><dd><bdi>'+esc(profile.username)+'</bdi></dd></div>'+
    (profile.department!=null?'<div><dt>'+t("القسم","Department")+'</dt><dd>'+esc(tr(field(1,"reporting").choices[profile.department]))+'</dd></div>':"")+
    (profile.email?'<div><dt>'+t("البريد الوظيفي","Work email")+'</dt><dd><bdi>'+esc(profile.email)+'</bdi></dd></div>':"")+
    (profile.badge?'<div><dt>'+t("الرقم الوظيفي","Employee number")+'</dt><dd><bdi>'+esc(profile.badge)+'</bdi></dd></div>':"")+
    (profile.title?'<div><dt>'+t("المسمّى الوظيفي","Job title")+'</dt><dd>'+esc(profile.title)+'</dd></div>':"")+
    '</dl><div class="account-exit">'+button(t("تسجيل الخروج","Sign out"),"logout","outline")+'</div></section>'+
    (profile.can_edit_contact?'<section class="panel account-reporter"><div class="account-reporter-intro">'+
    '<h2>'+t("بيانات المُبلّغ","Reporter details")+'</h2><p>'+
    t("يُعبّأ رقم جوالك ومسمّاك الوظيفي تلقائيًا عند فتح بلاغ جديد.","Your mobile number and job title are filled in when you open a new report.")+
    '</p></div><form id="contact-form"><div class="account-contact-fields">'+mobileField(profile)+'</div>'+
    '<div class="account-save"><button type="submit">'+t("حفظ رقم الجوال","Save mobile number")+'</button></div></form></section>':"")+'</div>';
  if(profile.can_edit_contact && profile.role!=="admin"){
    document.querySelector(".account-layout").insertAdjacentHTML("beforeend",'<section class="panel"><h2>'+t("تغيير كلمة المرور","Change password")+'</h2><form id="personal-password" class="account-contact-fields"><label>'+t("كلمة المرور الحالية","Current password")+'<input name="current" type="password" autocomplete="current-password" required></label><label>'+t("كلمة المرور الجديدة (٨ خانات فأكثر)","New password (8 or more characters)")+'<input name="password" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label><button>'+t("حفظ كلمة المرور","Save password")+'</button></form></section>');
    on("personal-password","submit",async e=>{
      e.preventDefault();
      await api("profile/password",Object.fromEntries(new FormData(e.target)));
      current="home";await refresh();
      notice(t("تم تغيير كلمة المرور. سجّل الدخول بالكلمة الجديدة.","Password changed. Sign in with your new password."));
    });
  }
  on("contact-form","submit",async e=>{
    e.preventDefault();
    const form=e.target;
    const values=new FormData(form);
    const save=form.querySelector('button[type="submit"]');
    save.disabled=true;
    try {
      await api("profile",{mobile:values.get("mobile")});
      await refresh();
      notice(t("تم حفظ البيانات.","Details saved."));
    } finally { save.disabled=false; }
  });
}
function registrations(){
  const requests=state.pending_accounts||[];
  const rows=requests.map((a,i)=>{
    const items=[[t("الاسم","Name"),tr(a.names)],[t("اسم المستخدم","Username"),a.username],[t("البريد الوظيفي","Work email"),a.email],[t("رقم الجوال","Mobile number"),a.mobile],[t("المسمّى الوظيفي","Job title"),a.job_title],[t("الدور المطلوب","Requested role"),registrationRoles()[a.role]],[t("القسم","Department"),a.department==null?"—":tr(field(1,"reporting").choices[a.department])]];
    return '<details class="request-card"><summary><strong>'+esc(tr(a.names))+'</strong><bdi>'+esc(a.email||a.username)+'</bdi><span>'+t("تفاصيل الطلب","Request details")+'</span></summary><dl>'+items.map(([label,value])=>'<div><dt>'+label+'</dt><dd><bdi>'+esc(value||"—")+'</bdi></dd></div>').join("")+'</dl><div class="controls">'+button(t("اعتماد الحساب","Approve account"),"approve-"+i)+button(t("رفض الطلب","Reject request"),"reject-"+i,"return-report")+'</div></details>';
  }).join("");
  document.getElementById("page").innerHTML=heading(t("طلبات تسجيل الموظفين","Employee registrations"),t("بانتظار المراجعة","Awaiting review")+" · "+requests.length)+(rows||'<p class="panel">'+t("لا توجد طلبات بانتظار الاعتماد.","No requests awaiting approval.")+'</p>');
  requests.forEach((a,i)=>["approve","reject"].forEach(action=>on(action+"-"+i,"click",async e=>{
    const controls=e.currentTarget.closest(".controls").querySelectorAll("button");
    let reason="";
    if(action==="reject"){
      const dialog=directoryDialog(t("رفض طلب الحساب","Reject registration"),
        '<form><label>'+t("سبب الرفض","Reason for rejection")+'<textarea name="reason" rows="3" required maxlength="2000"></textarea></label><button class="return-report">'+t("تأكيد رفض الحساب","Confirm rejection")+'</button></form>');
      const form=dialog.querySelector("form");
      reason=await new Promise(resolve=>{
        dialog.addEventListener("close",()=>resolve(""),{once:true});
        form.onsubmit=event=>{
          event.preventDefault();
          const value=form.elements.reason.value.trim();
          if(!value){form.elements.reason.focus();return;}
          resolve(value);dialog.close();
        };
      });
      if(!reason)return;
    }
    controls.forEach(b=>b.disabled=true);
    try{
      await api("department/"+action,{username:a.username,reason});
      await refresh();
      notice(action==="approve"?t("تم اعتماد الحساب.","Account approved."):t("تم رفض طلب التسجيل.","Registration rejected."));
    }finally{controls.forEach(b=>b.disabled=false);}
  })));
}
async function rejectedRequests(){
  const page=document.querySelector("#page");
  page.innerHTML=heading(t("طلبات الحسابات المرفوضة","Rejected registrations"),"");
  try{
    const entries=await api("rejected-registrations");
    if(current!=="rejected" || !page.isConnected)return;
    const panel=document.createElement("section");panel.className="panel";
    panel.innerHTML='<h2>'+t("طلبات إنشاء الحساب","Account registrations")+'</h2>'+(entries.map(a=>{
      const rows=[[t("الاسم","Name"),tr(a.names)],[t("اسم المستخدم","Username"),a.username],[t("البريد","Email"),a.email],
        [t("الجوال","Mobile"),a.mobile],[t("الرقم الوظيفي","Employee number"),a.badge],[t("المسمى","Job title"),a.job_title],
        [t("الدور","Role"),registrationRoles()[a.role]],[t("القسم","Department"),a.department==null?"—":tr(field(1,"reporting").choices[a.department])],
        [t("تاريخ الرفض","Rejected on"),dateTime(a.at)],[t("سبب الرفض","Rejection reason"),a.reason]];
      return '<article class="rejection-entry"><strong>'+esc(tr(a.names))+'</strong><small>'+esc(a.reason)+'</small><details><summary>'+t("ⓘ تفاصيل","ⓘ Details")+'</summary><dl>'+rows.map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v||"—")+'</dd>').join("")+'</dl></details></article>';
    }).join("")||'<p>'+t("لا توجد طلبات تسجيل مرفوضة.","No rejected registrations.")+'</p>');
    page.append(panel);
  }catch(err){notice(tr(errors[err.message]||errors.network),true);}
}
let qualityResults=[];
const qualityFilters={department:"",period:"",stage:""};
function qualityDashboard(){
  const page=document.querySelector("#page");
  const departments=field(1,"reporting").choices;
  const cats=field(10,"category").choices;
  const ids=[...new Set([...schema.departments,...state.reports.map(r=>r.reporting)])].filter(i=>departments[i]);
  ids.sort(departmentOrder(departments));
  const choices=(entries,first)=>'<option value="">'+first+'</option>'+entries.map(([key,label])=>'<option value="'+esc(key)+'">'+esc(label)+'</option>').join("");
  const pick=(key,label,options)=>'<label>'+label+'<select id="q-'+key+'">'+options+'</select></label>';
  const box=document.createElement("section");
  box.className="quality-board";
  page.querySelector(".admin-tiles").before(box);
  box.innerHTML='<div class="quality-heading"><h2>'+t("لوحة أداء الجودة","Quality performance")+'</h2><button class="outline" id="q-open">'+t("عرض السجل المحدد","View matching reports")+'</button></div><div class="quality-controls">'+
    pick("period",t("فترة رفع البلاغ","Submission period"),choices([["30",t("آخر ٣٠ يومًا","Last 30 days")],["90",t("آخر ٩٠ يومًا","Last 90 days")]],t("كل الفترات","All time")))+
    pick("department",t("القسم المُبلّغ","Reporting department"),choices(ids.map(id=>[id,tr(departments[id])]),t("كل الأقسام","All departments")))+
    pick("stage",t("مرحلة البلاغ","Report stage"),choices(Object.entries(stages).map(([k,v])=>[k,tr(v)]),t("كل المراحل","All stages")))+'</div><div id="q-cards" class="quality-cards"></div><div id="q-charts" class="quality-charts"></div>';
  const open=rows=>{qualityResults=rows;current="quality-results";render();};
  let filtered=[];
  const redraw=()=>{
    const cutoff=Date.now()-Number(qualityFilters.period)*86400000;
    filtered=state.reports.filter(r=>(!qualityFilters.period||Date.parse(r.created)>=cutoff) &&
      (!qualityFilters.department||String(r.reporting)===qualityFilters.department) && (!qualityFilters.stage||r.stage===qualityFilters.stage));
    const closed=filtered.filter(r=>r.stage==="closed");
    const measured=filtered.filter(r=>["met","late","overdue"].includes(r.deadlines?.receipt?.state));
    const met=measured.filter(r=>r.deadlines.receipt.state==="met");
    const late=filtered.filter(r=>!["closed","returned"].includes(r.stage)&&Object.values(r.deadlines||{}).some(d=>d.state==="overdue"));
    const percent=(n,total)=>total?Math.round(n*100/total)+"%":"—";
    const cards=[[t("إجمالي البلاغات","Total reports"),filtered.length,filtered],[t("نسبة البلاغات المغلقة","Closure rate"),percent(closed.length,filtered.length),closed],
      [t("الالتزام بمهلة الاستلام","On-time receipt"),percent(met.length,measured.length),met],[t("متأخرة حاليًا","Currently overdue"),late.length,late]];
    box.querySelector("#q-cards").innerHTML=cards.map(([label,value],i)=>'<button class="quality-card" id="q-card-'+i+'"><span>'+label+'</span><strong dir="ltr">'+value+'</strong></button>').join("");
    cards.forEach((c,i)=>on("q-card-"+i,"click",()=>open(c[2])));
    const charts=box.querySelector("#q-charts");charts.replaceChildren();
    function chart(title,keys,label){
      const groups=new Map();
      for(const r of filtered)for(const k of new Set(keys(r))){
        if(!groups.has(k)) groups.set(k,[]);
        groups.get(k).push(r);
      }
      const top=[...groups].sort((a,b)=>b[1].length-a[1].length||label(a[0]).localeCompare(label(b[0]),lang?"en":"ar")).slice(0,3);
      const panel=document.createElement("section");panel.className="quality-chart";
      panel.innerHTML='<h3>'+title+'</h3>'+(top.length?"":'<p class="muted">'+t("لا توجد بيانات للفترة المحددة","No data for this selection")+'</p>');
      for(const [index,[k,rows]] of top.entries()){
        const item=document.createElement("button");item.className="quality-bar";
        item.innerHTML='<small aria-hidden="true">'+(index+1)+'</small><span>'+esc(label(k))+'</span><b>'+rows.length+'</b><progress value="'+rows.length+'" max="'+top[0][1].length+'"></progress>';
        item.onclick=()=>open(rows);panel.append(item);
      }
      charts.append(panel);
    }
    chart(t("الأقسام الأكثر إبلاغًا","Top reporting departments"),r=>[r.reporting],k=>tr(departments[k]));
    chart(t("تصنيفات الحوادث الأكثر تكرارًا","Most frequent event categories"),r=>r.categories||[],k=>cats[k]?tr(cats[k]):"—");
  };
  for(const key of Object.keys(qualityFilters)){
    const select=box.querySelector("#q-"+key);select.value=qualityFilters[key];
    select.onchange=()=>{qualityFilters[key]=select.value;redraw();};
  }
  on("q-open","click",()=>open(filtered));redraw();
}

function adminHome(){
  const tiles=[["admin-departments",t("تعديل الأقسام","Manage departments")],["admin-users",t("تعديل المستخدمين","Manage users")],["reports-register",t("التقارير","Reports")],["admin-reports",t("البلاغات","Incident inbox")]];
  document.getElementById("page").innerHTML=profile(state.account)+'<nav class="admin-tiles">'+tiles.map(([id,label],i)=>'<button class="admin-tile" id="'+id+'"><span aria-hidden="true">'+'<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="'+["M3 21h18M5 21V5l9-2v18m0-13h5v13M8 8h2m-2 4h2m-2 4h2","M16 21v-2a5 5 0 0 0-5-5H8a5 5 0 0 0-5 5v2m16-7a5 5 0 0 1 3 5M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Zm4-4a4 4 0 0 1 0 8","M4 3v17h17M8 16v-4m5 4V7m5 9v-6","M3 14l3-9h12l3 9v5H3Zm0 0h6l1 2h4l1-2h6"][i]+'"/></svg>'+'</span><strong>'+esc(label)+'</strong></button>').join("")+'</nav>';
  qualityDashboard();
  tiles.forEach(([id])=>on(id,"click",()=>{current=id;render();}));
}
function directoryPage(items,offset,draw){
  const size=8, pages=Math.max(1,Math.ceil(items.length/size));
  const page=Math.min(offset,pages-1);
  return {items:items.slice(page*size,(page+1)*size),footer:pages===1?"":'<nav class="dir-pages">'+button(t("السابق","Previous"),"dir-prev","outline")+'<span>'+t("صفحة ","Page ")+(page+1)+' / '+pages+'</span>'+button(t("التالي","Next"),"dir-next","outline")+'</nav>',bind(){
    for(const [id,next] of [["dir-prev",page-1],["dir-next",page+1]]){
      const el=document.getElementById(id);
      if(el){el.disabled=next<0||next>=pages;el.onclick=()=>draw(next);}
    }
  }};
}
function directoryDialog(title,body){
  const dialog=document.createElement("dialog");
  dialog.className="directory-dialog";
  dialog.setAttribute("aria-labelledby","directory-title");
  dialog.innerHTML='<header><h2 id="directory-title">'+esc(title)+'</h2>'+button(t("إغلاق","Close"),"directory-close","outline")+'</header>'+body+'<p role="status" class="dialog-status"></p>';
  document.body.append(dialog);
  dialog.addEventListener("close",()=>dialog.remove(),{once:true});
  dialog.querySelector("#directory-close").onclick=()=>dialog.close();
  dialog.showModal();
  return dialog;
}
function departmentAdmin(){
  const page=document.getElementById("page");
  page.innerHTML=heading(t("إدارة الأقسام","Department directory"),"")+'<section class="panel directory-panel"><div class="dir-toolbar"><label>'+t("بحث باسم القسم","Search departments")+'<input type="search" id="dept-search"></label>'+button(t("إضافة قسم","Add department"),"dept-new")+'</div><div id="dept-results"></div></section>';
  const search=page.querySelector("#dept-search"),results=page.querySelector("#dept-results");
  let offset=0;
  const names=id=>field(1,"reporting").choices[id];
  function edit(id,remove=false){
    const existing=id!=null;
    const [ar,en]=existing?names(id):["",""];
    const title=remove?t("إزالة القسم","Remove department"):existing?t("تعديل القسم","Edit department"):t("إضافة قسم","Add department");
    const formBody=remove?'<p>'+esc(tr(names(id)))+'</p><p>'+t("سيُزال القسم من الاختيارات الجديدة وتُحفظ بلاغاته السابقة.","The department will be removed from new selections. Its historical reports will be retained.")+'</p>':
      '<label>'+t("الاسم بالعربية","Arabic name")+'<input name="ar" dir="rtl" required maxlength="120" value="'+esc(ar)+'"></label><label>'+t("الاسم بالإنجليزية","English name")+'<input name="en" dir="ltr" required maxlength="120" value="'+esc(en)+'"></label>';
    const dialog=directoryDialog(title,'<form>'+formBody+'<button type="submit" class="'+(remove?"return-report":"")+'">'+(remove?t("تأكيد الإزالة","Confirm removal"):t("حفظ القسم","Save department"))+'</button></form>');
    dialog.querySelector("form").onsubmit=async e=>{
      e.preventDefault();const submit=e.submitter;submit.disabled=true;
      try{
        await api("admin/departments",{action:remove?"remove":existing?"edit":"add",id,...Object.fromEntries(new FormData(e.target))});
        schema=await api("schema");
        if(existing && (remove?schema.departments.includes(id):names(id)[0]!==e.target.elements.ar.value.trim() || names(id)[1]!==e.target.elements.en.value.trim())) throw new Error("save_mismatch");
        dialog.close();draw();notice(t("تم تحديث الأقسام.","Departments updated."));
      }catch(err){dialog.querySelector(".dialog-status").textContent=tr(errors[err.message]||errors.network);}finally{submit.disabled=false;}
    };
  }
  function draw(){
    const query=search.value.trim().toLowerCase();
    const ids=schema.departments.filter(id=>names(id).some(name=>name.toLowerCase().includes(query))).sort(departmentOrder(field(1,"reporting").choices));
    const pager=directoryPage(ids,offset,next=>{offset=next;draw();});
    results.innerHTML='<div class="dept-grid">'+pager.items.map(id=>'<article><strong>'+esc(tr(names(id)))+'</strong><small dir="auto">'+esc(names(id)[lang?0:1])+'</small><div>'+button(t("تعديل","Edit"),"dept-edit-"+id,"outline")+button(t("إزالة","Remove"),"dept-remove-"+id,"dept-remove")+'</div></article>').join("")+'</div>'+(ids.length?"":t("لا توجد أقسام مطابقة.","No matching departments."))+pager.footer;
    pager.bind();for(const id of pager.items){on("dept-edit-"+id,"click",()=>edit(id));on("dept-remove-"+id,"click",()=>edit(id,true));}
  }
  search.oninput=()=>{offset=0;draw();};on("dept-new","click",()=>edit(null));draw();
}
async function administration() {
  const page=document.querySelector("#page");
  page.innerHTML='<div class="admin-dashboard"><section class="admin-hero"><div><h1>'+t("إدارة المستخدمين","User management")+'</h1><p>'+t("طلبات التسجيل وحسابات الموظفين والصلاحيات","Registration requests, employee accounts and permissions")+'</p></div>'+
    (state.profile.needs_setup?"":button(t("إضافة مستخدم","Add user"),"admin-add-user"))+'</section>'+
    '<details class="panel registration admin-security"><summary>'+t("تغيير كلمة مرور الأدمن","Change admin password")+'</summary><form id="admin-password" class="access-card">'+
    '<label>'+t("كلمة المرور الحالية","Current password")+'<input name="current" type="password" autocomplete="current-password" required></label>'+
    '<label>'+t("كلمة المرور الجديدة","New password")+'<input name="password" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label>'+
    '<button type="submit">'+t("حفظ كلمة المرور","Save password")+'</button></form></details>'+
    '<div id="admin-stats" class="admin-stats"></div><section class="panel admin-directory"><div class="admin-title"><h2>'+t("دليل الحسابات","Account directory")+'</h2><span id="admin-count" role="status"></span></div>'+
    '<div class="admin-filters"><label>'+t("البحث بالاسم أو المستخدم أو البريد","Search by name, username or email")+'<input id="admin-search" type="search"></label>'+
    '<label>'+t("الدور","Role")+'<select id="admin-role"></select></label><label>'+t("الحالة","Status")+'<select id="admin-status"></select></label></div>'+
    '<div id="admin-list">'+t("جارٍ تحميل الحسابات…","Loading accounts…")+'</div></section><details class="panel admin-audit"><summary>'+
    t("سجل تغييرات الحسابات","Account activity")+'</summary><div id="admin-audit"></div></details></div>';

  on("admin-password","submit",async e=>{
    e.preventDefault();
    const values=new FormData(e.target);
    await api("admin/password",{current:values.get("current"),password:values.get("password")});
    current="home";
    await refresh();
    notice(t("تغيّرت كلمة المرور. سجّل الدخول بالكلمة الجديدة.","Password changed. Sign in with the new password."));
  });
  if (state.profile.needs_setup) {
    page.querySelector("#admin-list").closest("section").hidden=true;
    page.querySelector(".admin-audit").hidden=true;
    page.querySelector("#admin-stats").hidden=true;
    page.querySelector(".admin-security").open=true;
    notice(t("غيّر كلمة المرور المؤقتة لفتح لوحة الإدارة.","Change the temporary password to unlock administration."));
    return;
  }
  const list=page.querySelector("#admin-list");
  const audit=page.querySelector("#admin-audit");
  const search=page.querySelector("#admin-search");
  const labels={
    reporter:t("مُبلّغ","Reporter"),manager:t("رئيس قسم","Department head"),risk:t("إدارة المخاطر","Risk Management"),admin:t("أدمن","Administrator"),
    deleted:t("محذوف","Deleted"),pending:t("بانتظار الموافقة","Pending"),active:t("مفعّل","Active"),disabled:t("معطّل","Disabled")
  };
  const options=(keys,value)=>keys.map(key=>'<option value="'+key+'"'+(key===value?" selected":"")+'>'+labels[key]+'</option>').join("");
  const departments=field(1,"reporting").choices;
  const roles=["reporter","manager","risk","admin"];
  const statuses=["pending","active","disabled"];
  const roleFilter=page.querySelector("#admin-role");
  const statusFilter=page.querySelector("#admin-status");
  const all='<option value="">'+t("الكل","All")+'</option>';
  roleFilter.innerHTML=all+options(roles);
  statusFilter.innerHTML=all+options(statuses);
  const stats=page.querySelector("#admin-stats");
  const count=page.querySelector("#admin-count");
  let data,offset=0;
  const draw=()=>{
    const query=search.value.trim().toLowerCase();
    const accounts=data.accounts.filter(a=>
      (!roleFilter.value||a.role===roleFilter.value) && (!statusFilter.value||a.status===statusFilter.value) &&
      [a.username,...a.names,a.email||""].some(value=>value.toLowerCase().includes(query))
    ).sort((a,b)=>statuses.indexOf(a.status)-statuses.indexOf(b.status)||tr(a.names).localeCompare(tr(b.names)));
    count.textContent=t("عدد النتائج: ","Results: ")+accounts.length;
    stats.innerHTML=statuses.map(status=>'<button type="button" class="admin-stat '+status+'" data-status="'+status+'" aria-pressed="'+(statusFilter.value===status)+'"><span>'+
      labels[status]+'</span><strong>'+data.accounts.filter(a=>a.status===status).length+'</strong></button>').join("");
    const pager=directoryPage(accounts,offset,next=>{offset=next;draw();});
    list.innerHTML=accounts.length?pager.items.map(a=>{
      const editable=!a.protected && a.username!==state.profile.username;
      const dept=a.department==null?"—":tr(departments[a.department])||"—";
      const identity='<span class="admin-person"><strong>'+esc(tr(a.names))+'</strong><small><bdi>'+esc(a.username)+'</bdi>'+
        (a.email?' · <bdi>'+esc(a.email)+'</bdi>':"")+'</small></span><span class="admin-dept">'+esc(dept)+'</span><span class="admin-role">'+esc(labels[a.role])+
        '</span><span class="admin-state '+a.status+'">'+esc(labels[a.status])+'</span>';
      if(!editable) return '<div class="admin-row"><div class="admin-row-grid">'+identity+'<small>'+t("حساب محمي","Protected")+'</small></div></div>';
      return '<div class="admin-row"><div class="admin-row-grid">'+identity+button(t("إدارة","Manage"),"account-"+a.username,"outline")+'</div><template><form class="admin-edit admin-account" data-username="'+esc(a.username)+'">'+
        '<fieldset><legend>'+t("هوية الموظف","Employee identity")+'</legend><div class="account-edit-grid"><label>'+t("اسم الموظف","Employee name")+'<input name="name" required maxlength="60" value="'+esc(a.names[0])+'"></label>'+englishNameField(a.english_name)+'<label>'+t("اسم المستخدم","Username")+'<input name="new_username" required maxlength="64" value="'+esc(a.username)+'"></label><label>'+t("البريد الوظيفي","Work email")+'<input name="email" type="email" required value="'+esc(a.email)+'"></label>'+reporterContactFields(a)+'</div></fieldset><fieldset><legend>'+t("الصلاحيات والدخول","Access and sign-in")+'</legend><div class="account-edit-grid"><label>'+t("الدور","Role")+'<select name="role">'+options(["reporter","manager","risk"],a.role)+'</select></label>'+
        '<label>'+t("الحالة","Status")+'<select name="status">'+options(["pending","active","disabled"],a.status)+'</select></label>'+
        '<label>'+t("القسم","Department")+'<select name="department"><option value="">—</option>'+
        departmentOptions(departments,(name,i)=>'<option value="'+i+'"'+(a.department===i?" selected":"")+'>'+esc(tr(name))+'</option>',a.department)+'</select></label>'+
        '<label>'+t("كلمة مرور جديدة (اختياري)","New password (optional)")+'<input name="password" type="password" autocomplete="new-password" minlength="8" maxlength="128"></label>'+
        '</div></fieldset><div class="edit-footer"><button type="submit">'+t("حفظ الحساب","Save account")+'</button>'+button(t("حذف الحساب","Delete account"),"delete-user","return-report")+'</div></form></template></div>';
    }).join(""):'<p>'+t("لا توجد نتائج.","No results.")+'</p>';
    list.insertAdjacentHTML("beforeend",pager.footer);pager.bind();
    for(const a of pager.items)on("account-"+a.username,"click",e=>{
      const dialog=directoryDialog(tr(a.names),e.currentTarget.closest(".admin-row").querySelector("template").innerHTML);
      const form=dialog.querySelector("form");
      const syncDepartment=()=>{
        const department=form.elements.department;
        department.required=form.elements.role.value!=="risk";
      };
      form.elements.role.onchange=syncDepartment;
      syncDepartment();
      const changes=new Map();
      const save=form.querySelector('[type="submit"]');
      save.disabled=true;
      for(const control of form.querySelectorAll("input,select")){
        const initial=control.value;
        const caption=control.closest("label");
        const edit=document.createElement("button");
        edit.type="button";edit.className="edit-pencil";edit.textContent="✎";
        edit.setAttribute("aria-label",t("تعديل ","Edit ")+caption.firstChild.textContent);
        caption.prepend(edit);
        let previous=initial,removeEditor=null;
        function track(){
          if(control.value===initial)changes.delete(control.name);
          else changes.set(control.name,control.value);
          caption.classList.toggle("field-changed",changes.has(control.name));
          save.disabled=changes.size===0;
        }
        function lock(focusPencil=false){
          if(control.disabled)return;
          track();edit.hidden=false;control.disabled=true;
          if(removeEditor){const dispose=removeEditor;removeEditor=null;dispose();control.hidden=false;}
          if(focusPencil)edit.focus();
        }
        function unlock(){
          previous=control.value;control.disabled=false;edit.hidden=true;
          if(control.name==="department"){
            control.hidden=true;
            removeEditor=departmentEditor(control,departments,()=>lock(true),lock);
          }else control.focus();
        }
        control.disabled=true;
        edit.onclick=e=>{e.preventDefault();unlock();};
        control.addEventListener("input",track);
        if(control.name!=="department")control.addEventListener("blur",()=>lock());
        else dialog.addEventListener("close",()=>removeEditor?.(),{once:true});
        control.addEventListener("keydown",e=>{
          if(e.isComposing)return;
          if(e.key==="Escape"){e.preventDefault();e.stopPropagation();control.value=previous;syncDepartment();lock(true);}
          if(e.key==="Enter" && control.tagName==="INPUT"){e.preventDefault();lock(true);}
        });
        if(control.tagName==="SELECT")control.addEventListener("change",()=>lock(true));
      }
      form.addEventListener("submit",e=>saveAccount(e,dialog,changes));
      dialog.querySelector("#delete-user").onclick=async ()=>{
        if(!confirm(t("حذف حساب ","Delete account ")+a.username+"؟"))return;
        try{await api("admin/accounts",{operation:"delete",username:a.username});data=await api("admin/accounts");dialog.close();draw();}
        catch(err){dialog.querySelector(".dialog-status").textContent=tr(errors[err.message]||errors.network);}
      };
    });
    audit.innerHTML=data.audit.map(item=>'<p><bdi>'+esc(item.target)+'</bdi> · '+esc(labels[item.role])+' · '+esc(labels[item.status])+
      ' · '+esc(dateTime(item.at))+(item.password_reset?' · '+t("تغيير كلمة المرور","Password changed"):"")+'</p>').join("") ||
      '<p>'+t("لا توجد تغييرات بعد.","No changes yet.")+'</p>';
  };
  try {
    data=await api("admin/accounts");
    if(!list.isConnected) return;
    draw();
  } catch(err) {
    if(!list.isConnected) return;
    list.textContent=t("تعذّر تحميل الحسابات.","Could not load accounts.");
    notice(tr(errors[err.message]||errors.network),true);
    return;
  }
  search.addEventListener("input",()=>{offset=0;draw();});
  roleFilter.addEventListener("change",()=>{offset=0;draw();});
  statusFilter.addEventListener("change",()=>{offset=0;draw();});
  stats.addEventListener("click",e=>{
    const tile=e.target.closest("[data-status]");
    if(!tile) return;
    offset=0;statusFilter.value=statusFilter.value===tile.dataset.status?"":tile.dataset.status;
    draw();
    [...stats.querySelectorAll("button")].find(button=>button.dataset.status===tile.dataset.status)?.focus();
  });
  on("admin-add-user","click",()=>{
    const dialog=directoryDialog(t("إضافة مستخدم","Add user"),'<form class="admin-edit"><label>'+t("اسم الموظف","Employee name")+'<input name="name" required maxlength="60"></label>'+englishNameField()+'<label>'+t("اسم المستخدم (قبل @)","Username (before @)")+'<input name="username" dir="ltr" required maxlength="64"></label><label>'+t("نطاق البريد","Email domain")+'<select name="domain">'+schema.email_domains.map(d=>'<option value="'+esc(d)+'">@'+esc(d)+'</option>').join("")+'</select></label><label>'+t("الدور","Role")+'<select name="role">'+options(["reporter","manager","risk"],"reporter")+'</select></label><label>'+t("القسم","Department")+'<select name="department"><option value="">—</option>'+departmentOptions(departments,(name,i)=>'<option value="'+i+'">'+esc(tr(name))+'</option>')+'</select></label>'+reporterContactFields()+'<label>'+t("كلمة المرور (٨ خانات على الأقل)","Password (8 characters minimum)")+'<input name="password" type="password" autocomplete="new-password" required minlength="8" maxlength="128"></label><button>'+t("إنشاء الحساب","Create account")+'</button></form>');
    const form=dialog.querySelector("form");
    function sync(){
      const select=form.elements.department, risk=form.elements.role.value==="risk";
      select.disabled=risk;
      select.required=!risk;
      if(risk) select.value=schema.quality_department??"";
    }
    form.elements.role.onchange=sync;sync();
    form.onsubmit=async e=>{
      e.preventDefault();const values=Object.fromEntries(new FormData(form));const submit=form.querySelector("button");submit.disabled=true;
      try{await api("admin/accounts",{...values,operation:"create",username:values.username.trim().toLowerCase(),department:values.department?Number(values.department):null,status:"active"});
        data=await api("admin/accounts");search.value=values.username.trim();roleFilter.value=statusFilter.value="";offset=0;dialog.close();draw();notice(t("تم إنشاء الحساب.","Account created."));}
      catch(err){dialog.querySelector(".dialog-status").textContent=tr(errors[err.message]||errors.network);}finally{submit.disabled=false;}
    };
  });
  async function saveAccount(e,dialog,changes){
    e.preventDefault();
    const form=e.target;
    const account=data.accounts.find(a=>a.username===form.dataset.username);
    const updates=Object.fromEntries(changes);
    for(const name of changes.keys()){
      const control=form.elements.namedItem(name);
      const wasLocked=control.disabled;
      control.disabled=false;
      if(!control.validity.valid){
        control.closest("label").querySelector(".edit-pencil").click();
        control.reportValidity();return;
      }
      control.disabled=wasLocked;
    }
    if(!Object.keys(updates).length)return;
    if("department" in updates) updates.department=updates.department===""?null:Number(updates.department);
    const save=form.querySelector('[type="submit"]');save.disabled=true;
    try {
      await api("admin/accounts",{username:account.username,...updates});
      data=await api("admin/accounts");
      dialog.close();draw();
      notice(t("تم حفظ الحساب.","Account saved."));
    } catch(err) {dialog.querySelector(".dialog-status").textContent=tr(errors[err.message]||errors.network);}
    finally{save.disabled=false;}
  }

}
function departmentEditor(control,choices,commit,close){
  const panel=document.createElement("div");
  panel.className="account-dept-search";
  control.closest("label").after(panel);
  panel.innerHTML='<input type="search"><div class="dept-results"></div><p hidden></p>';
  const search=panel.querySelector("input"),results=panel.querySelector(".dept-results"),empty=panel.querySelector("p");
  const label=t("ابحث عن القسم بالعربية أو الإنجليزية","Search departments in Arabic or English");
  search.placeholder=label;search.setAttribute("aria-label",label);
  empty.textContent=t("لا توجد أقسام مطابقة","No matching departments");
  const normalize=text=>text.normalize("NFKD").replace(/\p{M}/gu,"").toLowerCase();
  function filter(){
    results.replaceChildren();
    const query=normalize(search.value.trim());
    for(const option of control.options){
      if(!option.value||!normalize(choices[Number(option.value)].join(" ")).includes(query))continue;
      const item=document.createElement("button");item.type="button";item.textContent=option.textContent;
      item.setAttribute("aria-pressed",String(option.selected));
      item.onclick=()=>{control.value=option.value;commit();};
      results.append(item);
    }
    empty.hidden=Boolean(results.childElementCount);
  }
  search.oninput=filter;
  panel.onkeydown=e=>{
    if(e.key==="Escape"){e.preventDefault();e.stopPropagation();close(true);}
    if(e.target===search && (e.key==="ArrowDown" || e.key==="Enter")){
      e.preventDefault();const first=results.firstElementChild;
      if(e.key==="ArrowDown")first?.focus();else first?.click();
    }
  };
  panel.onfocusout=e=>{if(e.relatedTarget && !panel.contains(e.relatedTarget))close(false);};
  const outside=e=>{if(!panel.contains(e.target)&&!control.closest("label").contains(e.target))close(false);};
  panel.ownerDocument.addEventListener("pointerdown",outside,true);
  filter();search.focus();
  return ()=>{document.removeEventListener("pointerdown",outside,true);panel.remove();};
}
function departmentOrder(choices){
  const pinned=["ادارة التقنية والتحول الرقمي","ادارة الجودة","المعلوماتية الصحية والانظمة","الدعم الفني والشبكات"];
  const rank=id=>{
    const name=choices[id][0].normalize("NFKD").replace(/\p{M}/gu,"").replace(/^قسم\s+/,"").trim();
    const index=pinned.indexOf(name);
    return index<0?pinned.length:index;
  };
  const collator=new Intl.Collator(lang?"en":"ar",{sensitivity:"base",numeric:true});
  return (a,b)=>rank(a)-rank(b)||collator.compare(tr(choices[a]),tr(choices[b]))||a-b;
}
function departmentOptions(choices, render, current=null) {
  const ids=schema.departments;
  const selectable=Array.isArray(ids)?ids:choices.map((_,i)=>i);
  const indices=current!=null && !selectable.includes(current)?[...selectable,current]:selectable;
  return [...indices].sort(departmentOrder(choices)).map(i=>render(choices[i],i)).join("");
}
function registrationRoles() {
  return {reporter:t("موظف","Employee"),manager:t("رئيس قسم","Department head"),risk:t("إدارة المخاطر","Risk Management")};
}
function englishNameField(value=""){
  return '<label>'+t("الاسم بالإنجليزية (اختياري)","English spelling (optional)")+'<input name="english_name" dir="ltr" maxlength="120" value="'+esc(value||"")+'"></label>';
}
function register() {
  const departments=field(1,"reporting").choices;
  document.querySelector("#page").innerHTML='<section class="access-card registration"><h2>'+t("إنشاء حساب","Create an account")+'</h2><form id="register-form">'+
    '<label>'+t("اسم العرض","Display name")+'<input name="name" maxlength="60" required></label>'+englishNameField()+
    '<div class="work-email-field"><label for="work-email-prefix">'+t("البريد الوظيفي","Work email")+'</label>'+
    '<div class="work-email-control" dir="ltr"><input id="work-email-prefix" name="username" maxlength="64" pattern="[A-Za-z0-9]+(?:(?:[._+]|-)[A-Za-z0-9]+)*" autocomplete="username" autocapitalize="none" placeholder="'+t("الجزء قبل @","Part before @")+'" required>'+
    '<select name="domain" aria-label="'+t("نطاق البريد","Email domain")+'" required>'+
    schema.email_domains.map(domain=>'<option value="'+esc(domain)+'"'+(domain==="moh.gov.sa"?' selected':'')+'>@'+esc(domain)+'</option>').join("")+
    '</select></div></div>'+
    '<p class="muted">'+t("تسجل الدخول بالجزء اللي قبل @ فقط.","Sign in using only the part before @.")+'</p>'+
    '<label>'+t("الدور المطلوب","Requested role")+'<select id="registration-role" name="role" required><option value="">'+t("اختر الدور","Select role")+'</option>'+
    Object.entries(registrationRoles()).map(([key,label])=>'<option value="'+key+'">'+label+'</option>').join("")+'</select></label>'+
    '<fieldset id="registration-department"><legend>'+t("القسم","Department")+'</legend>'+
    departmentPicker(departments,"department",t("القسم","Department"),false,null)+'</fieldset>'+
    '<label id="risk-quality" hidden>'+t("القسم","Department")+'<input readonly value="'+esc(schema.quality_department==null?t("قسم إدارة الجودة غير متاح","Quality Management unavailable"):tr(departments[schema.quality_department]))+'"></label>'+
    reporterContactFields()+
    '<label>'+t("كلمة المرور","Password")+'<input name="password" dir="ltr" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label>'+
    '<button type="submit">'+t("إنشاء حساب","Create account")+'</button></form></section>';
  bindDepartmentPickers(document.querySelector("#register-form"));
  on("registration-role","change",e=>{
    const department=document.querySelector("#registration-department");
    department.disabled=e.target.value==="risk";
    department.hidden=department.disabled;
    document.querySelector("#risk-quality").hidden=!department.disabled;
  });
  on("register-form","submit",async e=>{
    e.preventDefault();
    const values=new FormData(e.target);
    if(values.get("role")!=="risk" && !values.has("department")){
      const picker=e.target.querySelector(".department-picker");
      picker.open=true;
      picker.querySelector("[data-department-search]").focus();
      notice(t("اختر القسم لإكمال التسجيل.","Select a department to complete registration."));
      return;
    }
    const submit=e.target.querySelector('button[type="submit"]');
    submit.disabled=true;
    try {
      const result=await api("register",{badge:values.get("badge"),name:values.get("name"),english_name:values.get("english_name"),username:values.get("username"),domain:values.get("domain"),role:values.get("role"),department:values.has("department")?Number(values.get("department")):null,password:values.get("password"),mobile:values.get("mobile"),title:values.get("title")});
      current="home";
      await refresh();
      if(result.pending) notice(t("تم إرسال طلب حسابك للاعتماد. يمكنك تسجيل الدخول بعد الموافقة.","Your account request has been submitted for approval. You can sign in once approved."));
    } finally { submit.disabled=false; }
  });
}
async function loadSummaries(){
  const first=await api("state");
  let cursor=first.next_cursor;
  while(cursor){
    const batch=await api("state?before="+encodeURIComponent(cursor));
    first.reports.push(...batch.reports);
    if(first.stats && batch.stats){
      for(const kind of ["depts","categories"]) for(const [key,value] of Object.entries(batch.stats[kind])) first.stats[kind][key]=(first.stats[kind][key]||0)+value;
    }
    cursor=batch.next_cursor;
  }
  return first;
}
async function refresh() { state = await loadSummaries(); schema = await api("schema"); render(); }
function scoreInfo(score) {
  if (!score) return ["", ""];
  if (score <= 3) return ["low",t("منخفض","Low")];
  if (score <= 6) return ["moderate",t("متوسط","Moderate")];
  if (score <= 12) return ["high",t("مرتفع","High")];
  return ["extreme",t("شديد","Extreme")];
}
const dateTime = value => new Intl.DateTimeFormat(lang ? "en-GB" : "ar-SA-u-ca-gregory",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Riyadh"}).format(new Date(value));
function downloadRegister(rows) {
  const xmlText=value=>String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
  const main="http://schemas.openxmlformats.org/spreadsheetml/2006/main";
  const rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships";
  const relationship=(type,target)=>'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="'+rel+'/'+type+'" Target="'+target+'"/></Relationships>';
  const files={
    "[Content_Types].xml":'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
    "_rels/.rels":relationship("officeDocument","xl/workbook.xml"),
    "xl/workbook.xml":'<workbook xmlns="'+main+'" xmlns:r="'+rel+'"><sheets><sheet name="OVR" sheetId="1" r:id="rId1"/></sheets></workbook>',
    "xl/_rels/workbook.xml.rels":relationship("worksheet","worksheets/sheet1.xml"),
    "xl/worksheets/sheet1.xml":'<worksheet xmlns="'+main+'"><cols><col min="1" max="6" width="25" customWidth="1"/></cols><sheetData>'+rows.map((row,i)=>'<row r="'+(i+1)+'">'+row.map((value,k)=>'<c r="'+String.fromCharCode(65+k)+(i+1)+'" t="inlineStr"><is><t>'+xmlText(value)+'</t></is></c>').join("")+'</row>').join("")+'</sheetData></worksheet>'
  };
  const word=n=>[n&255,(n>>>8)&255];
  const long=n=>[...word(n),...word(n>>>16)];
  const parts=[], directory=[];
  let offset=0;
  const encoder=new TextEncoder();
  for(const [path,xml] of Object.entries(files)){
    const name=encoder.encode(path), bytes=encoder.encode(xml);
    let crc=-1;
    for(const byte of bytes){crc^=byte;for(let bit=0;bit<8;bit++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}
    const info=[...word(20),0,0,0,0,0,0,33,0,...long(~crc),...long(bytes.length),...long(bytes.length),...word(name.length),0,0];
    const local=new Uint8Array([...long(0x04034b50),...info,...name]);
    parts.push(local,bytes);
    directory.push(...long(0x02014b50),...word(20),...info,0,0,0,0,0,0,0,0,0,0,...long(offset),...name);
    offset+=local.length+bytes.length;
  }
  const total=Object.keys(files).length;
  parts.push(new Uint8Array(directory),new Uint8Array([...long(0x06054b50),0,0,0,0,...word(total),...word(total),...long(directory.length),...long(offset),0,0]));
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob(parts,{type:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}));
  link.download="OVR-reports.xlsx";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
function reportRegister(){
  const source=current==="quality-results"?qualityResults:state.reports;
  const headers=[t("رقم البلاغ","Report number"),t("القسم المُبلّغ","Reporting department"),t("مستوى خطورة الحادثة","Incident Risk Level"),t("حالة البلاغ","Report status"),t("تاريخ رفع البلاغ","Submission date"),t("تاريخ إغلاق البلاغ","Closure date")];
  const page=document.querySelector("#page");
  page.innerHTML=heading(t("التقارير","Reports"),"")+'<section class="panel"><div class="admin-filters"><label>'+t("رقم البلاغ","Report number")+'<input id="find-report" type="search"></label><label>'+t("تاريخ الرفع من","Submitted from")+'<input type="date" id="from-date"></label><label>'+t("إلى","Through")+'<input type="date" id="to-date"></label><label>'+headers[3]+'<select id="stage-filter"><option value="">'+t("الكل","All")+'</option>'+Object.entries(stages).map(([key,name])=>'<option value="'+key+'">'+esc(tr(name))+'</option>').join("")+'</select></label></div>'+button(t("تنزيل Excel","Download Excel"),"export-register")+button(t("طباعة / حفظ PDF","Print / Save PDF"),"pdf-register","outline")+'<div class="report-register" id="register-table"></div></section>';
  const date=value=>value?new Date(Date.parse(value)+10800000).toISOString().slice(0,10):"";
  const val=id=>page.querySelector("#"+id).value;
  let rows=[];
  const draw=()=>{
    const results=source.filter(r=>{
      const day=date(r.created);
      return r.id.toLowerCase().includes(val("find-report").trim().toLowerCase()) && (!val("stage-filter")||r.stage===val("stage-filter")) && (!val("from-date")||day>=val("from-date")) && (!val("to-date")||day<=val("to-date"));
    });
    rows=results.map(r=>[r.id,tr(field(1,"reporting").choices[r.reporting]),r.score?scoreInfo(r.score)[1]+" ("+r.score+")":t("لم يُقيّم","Not assessed"),tr(stages[r.stage]),date(r.created),date(r.closed_at)]);
    page.querySelector("#register-table").innerHTML='<table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+rows.map((row,i)=>'<tr>'+row.map((value,k)=>'<td>'+(k===0?button(esc(value),"register-"+i,"outline"):esc(value))+'</td>').join("")+'</tr>').join("")+'</tbody></table>'+(!rows.length?t("لا توجد نتائج","No results"):"");
    results.forEach((r,i)=>on("register-"+i,"click",()=>openReport(r.id)));
  };
  page.querySelector(".admin-filters").addEventListener("input",draw);
  on("pdf-register","click",async ()=>{
    await api("export-event",{});
    const doc=document.createElement("article");doc.className="ovr-print-document";
    doc.innerHTML='<div class="ovr-document-masthead"><img src="/logo.png" alt=""><strong>'+esc(facilityLabel())+'</strong></div><h1>'+t("سجل البلاغات","Incident register")+'</h1><table><thead><tr>'+headers.map(v=>'<th>'+esc(v)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join("")+'</tr>').join("")+'</tbody></table>';
    page.querySelector(".ovr-print-document")?.remove();page.append(doc);
    window.print();
  });
  on("export-register","click",async ()=>{await api("export-event",{});downloadRegister([headers,...rows]);});
  draw();
}
function overview() {
  const reports = [...state.reports].sort((a,b)=>Date.parse(b.created)-Date.parse(a.created));
  const flagged = reports.filter(r=>Object.values(r.deadlines).some(d=>d.state==="overdue"));
  const depts=field(1,"reporting").choices;
  const needsAction=report=>!report.flagged && report.actions.length>0;
  const groups=[
    ["all",t("كل البلاغات","All reports"),reports],
    ...(state.profile.role==="admin"?[]:[["action",t("تحتاج إجراء منك","Your action needed"),reports.filter(needsAction)]]),
    ["open",t("قيد المتابعة","In progress"),reports.filter(r=>!["closed","returned"].includes(r.stage))],
    ["closed",t("المغلقة","Closed"),reports.filter(r=>r.stage==="closed")]
  ];
  if (state.profile.role==="risk") groups.push(["late",t("تجاوزت المهلة","Overdue"),flagged]);
  groups.push(["returned",t("مسترجع","Returned"),reports.filter(r=>r.stage==="returned")]);
  const all=current==="all-reports" || current==="admin-reports";
  if(state.profile.role==="risk") groups.push(["flagged",t("بلاغات موسومة","Flagged reports"),reports.filter(r=>r.flagged)]);
  const visible=all?(groups.find(([key])=>key===reportFilter)?.[2] ?? reports):reports.slice(0,3);
  document.querySelector("#page").innerHTML=profile(state.account)+
    '<section class="panel inbox"><div class="inbox-head"><h2>'+(all?t("كل البلاغات","All reports"):t("متابعة البلاغات","Report inbox"))+'</h2>'+'<div class="inbox-actions">'+(state.profile?.role==="reporter"?button(t("بلاغ جديد","New report"),"inbox-new"):"")+
    (["risk","admin"].includes(state.profile?.role)?button(t("التقارير","Reports"),"register-reports","outline"):"")+
    '</div></div>'+
    '<div class="report-filters" role="group" aria-label="'+t("تصفية البلاغات","Filter reports")+'">'+groups.map(([key,label,items])=>
      '<button type="button" id="filter-'+key+'" aria-pressed="'+(key===reportFilter)+'"><span>'+label+'</span><strong'+(key==="action" && items.length?' class="action-count"':"")+'>'+items.length+'</strong></button>'
    ).join("")+'</div>'+
    '<div class="inbox-head"><h2>'+ (all?t("قائمة البلاغات","Report list"):t("آخر ثلاثة بلاغات","Latest three reports"))+'</h2>'+(all?"":button(t("عرض كل البلاغات","View all reports"),"all-reports","outline"))+'</div>'+
    (all?'<div class="admin-filters"><label>'+t("بحث برقم البلاغ أو القسم","Search by number or department")+'<input id="inbox-query" type="search"></label><label>'+t("تاريخ الرفع من","Submitted from")+'<input id="inbox-from" type="date"></label><label>'+t("إلى","Through")+'<input id="inbox-to" type="date"></label></div><p id="inbox-count" role="status"></p>':"")+
    (visible.length ? visible.map((r,i)=>'<button class="report-row" id="report-'+i+'"><span class="row-title"><b dir="ltr">'+esc(r.id)+
      '</b><small>'+esc(tr(depts[r.reporting]))+' · '+dateTime(r.created)+'</small></span><span class="row-states"><span class="pill">'+
      tr(stages[r.stage])+'</span>'+(needsAction(r)?'<span class="pill pending-action">'+t("بانتظار إجراء منك","Your action needed")+'</span>':"")+
      (flagged.includes(r)?'<span class="pill extreme">'+t("تجاوز المهلة","Overdue")+'</span>':"")+'</span><span class="row-arrow" aria-hidden="true">›</span></button>').join("") :
      '<div class="empty-state"><span aria-hidden="true">✓</span><p>'+t("لا توجد بلاغات في هذا العرض.","No reports in this view.")+'</p></div>')+'</section>';
  on("all-reports","click",()=>{reportFilter="all";current="all-reports";render();});
  const filterRows=()=>{
    const query=document.getElementById("inbox-query").value.trim().toLowerCase();
    const from=document.getElementById("inbox-from").value,to=document.getElementById("inbox-to").value;
    let matches=0;
    visible.forEach((r,i)=>{
      const day=new Date(Date.parse(r.created)+10800000).toISOString().slice(0,10);
      const show=[r.id,...depts[r.reporting]].some(v=>v.toLowerCase().includes(query))&&(!from||day>=from)&&(!to||day<=to);
      document.getElementById("report-"+i).hidden=!show;
      if(show) matches++;
    });
    document.getElementById("inbox-count").textContent=t("عدد النتائج: ","Results: ")+matches;
  };
  if(all){for(const id of ["inbox-query","inbox-from","inbox-to"]) on(id,"input",filterRows);filterRows();}
  on("register-reports","click",()=>{current="reports-register";render();});
  on("inbox-new","click",()=>{current="new";render();});
  on("track","click",()=>{ current="track"; render(); });
  groups.forEach(([key])=>on("filter-"+key,"click",()=>{
    reportFilter=key;
    current="all-reports";
    render();
    document.querySelector("#filter-"+key).focus({preventScroll:true});
  }));
  visible.forEach((r,i)=>on("report-"+i,"click",()=>openReport(r.id)));
}
function collect(form) {
  const data={};
  for (const el of form.querySelectorAll("[data-field]")) {
    const wrap=el.closest("[data-wrap]");
    if (wrap.hidden || wrap.closest("fieldset").hidden || el.disabled) continue;
    const [n,k] = el.dataset.field.split(".");
    data[n] ??= {};
    const f=field(n,k);
    if (el.type==="radio" && !el.checked) continue;
    if (f.kind==="multi") {
      data[n][k] ??= [];
      if (el.checked) data[n][k].push(Number(el.value));
    } else if (f.kind==="check") data[n][k]=el.checked;
    else if (el.value!=="") data[n][k]=f.kind==="select" ? Number(el.value) : el.value;
  }
  return data;
}
function departmentPicker(choices,name,label,multi,v,attr=""){
    const search=esc(t("ابحث في الأقسام","Search departments"));
    return '<details class="department-picker"><summary aria-label="'+label+'"><span data-department-caption></span></summary>'+
      '<div class="department-menu"><input type="search" data-department-search aria-label="'+search+'" placeholder="'+search+'">'+
      '<div class="department-options">'+departmentOptions(choices,(pair,i)=>'<label data-department-option data-search="'+esc(pair.join(" "))+'"><input'+attr+
      ' name="'+name+'" type="'+(multi?"checkbox":"radio")+'" value="'+i+'"'+
      ((multi?(v||[]).includes(i):v===i)?' checked':'')+'><span>'+esc(tr(pair))+'</span></label>')+
      '</div><p data-department-empty hidden>'+t("لا توجد أقسام مطابقة","No matching departments")+'</p></div></details>';
}
function fieldHTML(n,f,v) {
  const name=n+"."+f.key;
  const label=esc(tr(f.label));
  const attr=' data-field="'+name+'"';
  let control;
  if (n===1 && ["reporting","responding","involved"].includes(f.key)) {
    const multi=f.kind==="multi";
    control=departmentPicker(f.choices,name,label,multi,v,attr);
  } else if (f.kind==="multi" || f.kind==="check") {
    const list=f.kind==="multi" ? f.choices : [f.label];
    control='<div class="options">'+list.map((p,i)=>'<label data-option="'+i+'"><input type="checkbox"'+attr+' value="'+i+'"'+ ((f.kind==="check" ? v===true : (v||[]).includes(i)) ? " checked" : "")+'> '+esc(tr(p))+'</label>').join("")+'</div>';
  } else if (f.kind==="select") {
    control='<select'+attr+' aria-label="'+label+'"><option value="">'+t("اختر","Select")+'</option>'+f.choices.map((p,i)=>'<option value="'+i+'"'+(v===i?" selected":"")+'>'+esc(tr(p))+'</option>').join("")+'</select>';
  } else if (f.kind==="area") {
    control='<textarea'+attr+' aria-label="'+label+'" maxlength="6000">'+esc(v)+'</textarea>';
  } else {
    const type = f.kind==="digits" ? "text" : f.kind;
    const extra = n===5 && f.key==="mobile" ? " "+mobileAttributes() : f.kind==="digits" ? ' dir="ltr" inputmode="numeric" pattern="[0-9]{1,32}" maxlength="32"' : ' maxlength="240"';
    control='<input'+attr+extra+' aria-label="'+label+'" type="'+type+'" value="'+esc(v)+'">';
  }
  if (f.kind==="date") {
    const today=new Date(Date.now()+3*60*60*1000).toISOString().slice(0,10);
    control=control.replace("<input",'<input dir="ltr" max="'+today+'"');
  }
  if (f.kind==="datetime-local") {
    const [day="",time=""]=(v||"").split("T");
    const required=f.required?" required":"";
    control='<input type="hidden"'+attr+' value="'+esc(v)+'">'+
      '<div class="date-control"><label>'+t("التاريخ","Date")+
      '<input type="date" dir="ltr" data-time-part="date" value="'+esc(day)+'"'+required+'></label>'+
      '<label>'+t("الوقت","Time")+'<input type="time" dir="ltr" data-time-part="time" value="'+esc(time)+'"'+required+'></label>'+
      '<button type="button" class="outline" data-now="'+name+'">'+t("الآن","Now")+'</button></div>';
  }
  return '<div class="field '+(["multi","area","check"].includes(f.kind)?"wide":"")+'" data-wrap="'+name+'">'+(f.kind!=="check" ? '<span>'+label+(f.required?' <b class="required">*</b>':'')+'</span>' : '')+control+((n===14||n===15)&&f.key==="satisfied"?'<small data-comment-hint="'+n+'" hidden>'+t("يُرجى ذكر السبب في التعليق (اختياري).","Please give the reason in the comments (optional).")+'</small>':"")+'</div>';
}
function filters() {
  return '<div class="quick wide"><button type="button" data-filter="all">'+t("الكل","All")+'</button><button type="button" data-filter="10">'+t("الولادة","Labor & delivery")+'</button><button type="button" data-filter="6">'+t("الأدوية","Medication")+'</button><button type="button" data-filter="8">'+t("السقوط","Falls")+'</button><button type="button" data-filter="28">'+t("هوية المريض أو المولود","Patient / newborn ID")+'</button></div>';
}
function formHTML(numbers, values, label, numbered=true) {
  return '<form id="ovr-form">'+numbers.map(n=>'<fieldset class="panel" data-section="'+n+'"><legend>'+(numbered?'<b>'+n+'</b> ':"")+tr(schema.sections[n].label)+'</legend><div class="fields">'+
    (n===5?'<p class="wide muted">'+t("عند اختيار إخفاء الهوية، تُحجب بيانات تواصلك عن الأقسام. تستطيع إدارة المخاطر إظهارها عند مراجعة البلاغ أو الحاجة إلى التواصل معك.","If you hide your identity, departments cannot see your contact details. Risk Management can reveal them when reviewing your report or contacting you.")+'</p>':"") + (n===10?filters():"") + schema.sections[n].fields.filter(f=>f.key!=="employee_number").map(f=>fieldHTML(n,f,values[n]?.[f.key])).join("")+
    (n===3 && !numbered?'<p id="person-section-hint" class="wide muted" aria-live="polite" hidden>'+t("بيانات الشخص المعني تظهر في القسم التالي.","Involved person details are in the next section.")+'</p>':"")+
    (n===12?'<div class="wide" id="matrix" aria-live="polite"></div>':"")+'</div></fieldset>').join("")+'<div class="form-submit"><button type="submit">'+label+'</button></div></form>';
}
function bindDepartmentPickers(form){
  const normalize=value=>value.normalize("NFKD").replace(/\p{M}/gu,"").toLowerCase();
  for (const picker of form.querySelectorAll(".department-picker")) {
    const search=picker.querySelector("[data-department-search]");
    const caption=picker.querySelector("[data-department-caption]");
    const options=[...picker.querySelectorAll("[data-department-option]")];
    const updateCaption=()=>{
      const names=options.filter(option=>option.querySelector("input").checked).map(option=>option.querySelector("span").textContent);
      caption.textContent=names.join(t("، ",", "))||t("اختر القسم","Select department");
    };
    const filter=()=>{
      const query=normalize(search.value.trim());
      let count=0;
      for (const option of options) {
        option.hidden=!normalize(option.dataset.search).includes(query);
        if (!option.hidden) count++;
      }
      picker.querySelector("[data-department-empty]").hidden=Boolean(count);
    };
    search.addEventListener("input",filter);
    search.addEventListener("keydown",e=>{if(e.key==="Enter")e.preventDefault();});
    picker.addEventListener("toggle",()=>{if(picker.open)search.focus();else {search.value="";filter();}});
    picker.addEventListener("change",e=>{
      updateCaption();
      if (e.target.type==="radio") {picker.open=false;picker.querySelector("summary").focus();}
    });
    for (const option of options) option.querySelector("input").addEventListener("invalid",()=>{
      picker.open=true;
      search.value="";
      filter();
    });
    updateCaption();
  }
}
function configureForm(submit) {
  const form=document.querySelector("#ovr-form");
  const wrap=(n,k)=>form.querySelector('[data-wrap="'+n+'.'+k+'"]');
  const section=n=>form.querySelector('[data-section="'+n+'"]');
  if(activeAction==="assess" && section(7) && section(12)){
    const matrixSection=section(12);
    const group=document.createElement("div");
    group.className="wide embedded-risk";group.dataset.section="12";
    const title=document.createElement("h3");title.textContent=tr(schema.sections[12].label);
    group.append(title,matrixSection.querySelector(".fields"));matrixSection.remove();
    section(7).querySelector(".fields").append(group);
  }
  const show=(el,visible)=>{if (el) el.hidden=!visible;};
  const sync=()=>{
    const val=(n,k)=>wrap(n,k)?.querySelector("[data-field]");
    if (section(2)) {
      const hasPerson=["0","1"].includes(val(3,"type").value);
      const personType=val(2,"setting").value;
      show(section(2),hasPerson);
      show(form.querySelector("#person-section-hint"),hasPerson);
      const patient=["0","1"].includes(personType);
      show(wrap(2,"mrn"),patient);
      show(wrap(2,"employee_department"),personType==="2");
      for (const key of ["name","dob","gender"]) show(wrap(2,key),personType!=="");
    }
    show(wrap(7,"harm"),val(7,"injury")?.value==="0");
    if(val(7,"harm"))val(7,"harm").required=val(7,"injury")?.value==="0";
    show(wrap(7,"injury_types"),val(7,"injury")?.value==="0");
    show(wrap(11,"closed"),false);
    show(wrap(7,"med_code"),val(7,"medication")?.checked);
    show(wrap(10,"med_code"),wrap(10,"category")?.querySelector('input[value="6"]')?.checked);
    const count=wrap(9,"factors")?.querySelectorAll("input:checked").length;
    wrap(9,"factors")?.querySelectorAll("input").forEach(input=>{ input.disabled=count>=3 && !input.checked; });
    for (const el of form.querySelectorAll("[data-field]")) {
      const [n,k]=el.dataset.field.split(".");
      const f=field(n,k);
      if (f.kind!=="multi" && f.kind!=="check") el.required=!wrap(n,k).hidden && !section(n).hidden && f.required;
    }
    for(const note of form.querySelectorAll("[data-comment-hint]")){
      const n=note.dataset.commentHint;
      note.hidden=val(n,"satisfied")?.value!=="1" || Boolean(val(n,"comments")?.value.trim());
    }
    const matrix=document.querySelector("#matrix");
    if (matrix) {
      const i=val(12,"impact").value, l=val(12,"likelihood").value;
      matrix.innerHTML=matrixHTML(i,l,["risk","admin"].includes(selected?.role));
    }
  };
  const syncTime=container=>{
    const date=container.querySelector('[data-time-part="date"]').value;
    const time=container.querySelector('[data-time-part="time"]').value;
    container.querySelector("[data-field]").value=date&&time?date+"T"+time:"";
  };
  form.querySelectorAll("[data-now]").forEach(button=>button.addEventListener("click",()=>{
    const [date,time]=new Date(Date.now()+3*60*60*1000).toISOString().slice(0,16).split("T");
    const container=button.closest("[data-wrap]");
    container.querySelector('[data-time-part="date"]').value=date;
    container.querySelector('[data-time-part="time"]').value=time;
    syncTime(container);
  }));
  bindDepartmentPickers(form);
  form.addEventListener("change",sync);
  form.addEventListener("input",e=>{
    if(e.target.dataset.field?.endsWith(".comments")) sync();
    if(e.target.matches('input[inputmode="numeric"]')) e.target.value=e.target.value.replace(/[^0-9]/g,"");
  });
  form.querySelectorAll("[data-filter]").forEach(b=>b.addEventListener("click",()=>{
    form.querySelectorAll("[data-filter]").forEach(c=>c.setAttribute("aria-pressed",String(c===b)));
    const filter=b.dataset.filter;
    wrap(10,"category").querySelectorAll("[data-option]").forEach(el=>{
      el.hidden=!["all","peds"].includes(filter) && el.dataset.option!==filter && !el.querySelector("input").checked;
    });

  }));
  sync();
  form.addEventListener("invalid",e=>{
    const label=e.target.closest("[data-wrap]")?.querySelector(":scope > span")?.textContent?.replace("*","").trim();
    if (label) notice(t("راجع حقل ","Check the field ")+label,true);
  },true);
  form.addEventListener("submit",async e=>{
    e.preventDefault();
    const save=form.querySelector("button[type=submit]");
    save.disabled=true;
    try {
      form.querySelectorAll("[data-now]").forEach(button=>syncTime(button.closest("[data-wrap]")));
      const data=collect(form);
      if(data[1]?.date && data[1]?.discovery && data[1].discovery < data[1].date) throw new Error("dates");
      await submit(data);
    }
    catch(err) { notice(tr(errors[err.message] || errors.network),true); }
    finally { save.disabled=false; }
  });
}
function matrixHTML(i,l,showTable=false) {
  const result=i!=="" && l!=="" ? (+i+1)*(+l+1) : 0;
  const [color,label]=scoreInfo(result);
  const summary=result?'<p><strong>'+t("مستوى خطورة الحادثة","Incident Risk Level")+' – </strong><span class="pill '+color+'">'+t("خطورة "+label,label+" risk")+' '+result+'</span></p>':"";
  if (!showTable) return summary;
  return summary +
    '<table class="matrix"><thead><tr><th>'+t("الأثر / الاحتمالية","Impact / Likelihood")+'</th>'+
    field(12,"likelihood").choices.map(c=>'<th>'+tr(c)+'</th>').join("")+'</tr></thead><tbody>'+
    [4,3,2,1,0].map(row=>'<tr><th>'+tr(field(12,"impact").choices[row])+'</th>'+[0,1,2,3,4].map(col=>{
      const score=(row+1)*(col+1);
      return '<td class="'+scoreInfo(score)[0]+(String(row)===i && String(col)===l?" selected":"")+'">'+score+'</td>';
    }).join("")+'</tr>').join("")+'</tbody></table>';
}
function create() {
  const reporter=state.profile?.role==="reporter";
  if(reporter && !schema.departments.includes(state.profile.department)){
    document.querySelector("#page").innerHTML=heading(t("تحديث قسم الحساب","Update account department"),t("قسم حسابك السابق خارج القائمة المعتمدة. اطلب من مسؤول النظام تحديد قسمك الحالي لتقديم البلاغ.","Ask your administrator to assign your current approved department before submitting a report."));
    return;
  }
  document.querySelector("#page").innerHTML=heading(t("بلاغ حادثة أو واقعة","New occurrence report"),t("اكتب وصفًا موضوعيًا للواقعة. جميع التواريخ والأوقات بتوقيت الرياض.","Describe the occurrence objectively. Dates and times use Riyadh time."))+
    formHTML([3,2,1,4,6,5],{1:{reporting:reporter?state.profile.department:undefined},5:{anonymous:!reporter,name:state.profile?tr(state.profile.names):undefined,email:state.profile?.email,mobile:state.profile?.mobile,title:state.profile?.title}},t("إرسال البلاغ","Submit report"),false);
  if (!reporter) document.querySelector('[data-field="5.anonymous"]').disabled=true;
  configureForm(async data=>{
    if (!reporter) data[5]={...data[5],anonymous:true};
    tracking=await api("create",data);
    state=await loadSummaries();current="receipt";render();
  });
}
function receipt() {
  document.querySelector("#page").innerHTML=heading(t("تم استلام البلاغ","Report submitted"),t("احتفظ برقم البلاغ للرجوع إليه.","Keep the reference for future use."))+'<section class="panel receipt"><code dir="ltr">'+esc(tracking.id)+'</code>'+
    (tracking.token?'<p>'+t("البلاغ مجهول. احفظ المفتاح الآن لتتبّع الرد، إذ يُعرض هنا مرة واحدة فقط.","This report is anonymous. Save the tracking key now. It is displayed only here.")+'</p><code dir="ltr">'+esc(/^\d{6}$/.test(tracking.token)?tracking.token.slice(0,3)+"-"+tracking.token.slice(3):tracking.token)+'</code>':'')+
    button(t("عرض البلاغ","Open report"),"open-receipt")+'</section>';
  on("open-receipt","click",()=>openReport(tracking.id,tracking.token));
}
function track() {
  document.querySelector("#page").innerHTML=heading(t("تتبّع بلاغ مجهول","Track anonymous report"),t("أدخل رقم البلاغ ومفتاح التتبّع.","Enter the report reference and private tracking key."))+
    '<form id="tracking" class="panel"><label>'+t("رقم البلاغ","Report reference")+'<input id="ref" dir="ltr" required autocomplete="off"></label><label>'+t("مفتاح التتبّع","Tracking key")+'<input id="key" dir="ltr" required autocomplete="off" type="password"></label><button>'+t("فتح البلاغ","Open report")+'</button></form>';
  on("tracking","submit",e=>{ e.preventDefault();return openReport(document.querySelector("#ref").value.trim().toUpperCase(),document.querySelector("#key").value.trim().replace(/[٠-٩]/g,c=>String("٠١٢٣٤٥٦٧٨٩".indexOf(c)))); });
}
async function openReport(id,token) {
  selected=await api("report",{id,token});
  tracking={id,token}; current="detail"; render();
}
function remaining(due) {
  const minutes=Math.max(0,Math.ceil((new Date(due)-Date.now())/60000));
  const days=Math.floor(minutes/1440), hours=Math.floor((minutes%1440)/60);
  return lang ? days+"d "+hours+"h "+minutes%60+"m" : days+" يوم "+hours+" ساعة "+minutes%60+" دقيقة";
}
function deadlineHTML(r) {
  const names={receipt:t("استلام إدارة المخاطر","Risk Management receipt"),response:t("رد القسم المعني","Department response"),feedback:t("إتاحة الرد في المنصة","Feedback available in portal")};
  const states={pending:t("قيد الانتظار","Pending"),met:t("ضمن المهلة","On time"),late:t("اكتمل متأخرًا","Completed late"),overdue:t("تجاوز المهلة","Overdue")};
  return Object.entries(r.deadlines).map(([key,d])=>'<div class="sla"><span>'+names[key]+'</span><b>'+states[d.state]+'</b><small>'+dateTime(d.due)+ (d.state==="pending" ? " · "+remaining(d.due) : "")+'</small></div>').join("");
}
function reportFieldText(f,value) {
  if (f.kind==="check") return value?t("نعم","Yes"):t("لا","No");
  if (f.kind==="multi") return value.map(i=>tr(f.choices[i])).join(t("، ",", "));
  return f.choices?tr(f.choices[value]):value;
}
function printDocument(r) {
  const sectionNumbers=Object.keys(r.sections).map(Number).sort((a,b)=>a-b);
  const meta=(label,value,iso=false)=>'<div><dt>'+esc(label)+'</dt><dd'+(iso?' dir="ltr"':'')+'>'+esc(value)+'</dd></div>';
  const sections=sectionNumbers.map(number=>{
    const section=schema.sections[number];
    const record=r.sections[number];
    const rows=section.fields
      .filter(f=>record[f.key]!==undefined && record[f.key]!==null && record[f.key]!=="")
      .map(f=>'<div class="ovr-document-field'+(f.kind==="area"?' ovr-document-narrative':'')+'"><dt>'+esc(tr(f.label))+
        '</dt><dd dir="auto">'+esc(reportFieldText(f,record[f.key])||"—")+'</dd></div>');
    if(number==11 && record.review_notes)rows.unshift(meta(t("ملاحظات مراجعة المخاطر","Risk review notes"),record.review_notes));
    if (!rows.length) return "";
    const matrix=number===12 && ["risk","admin"].includes(r.role) && Number.isInteger(record.impact) && Number.isInteger(record.likelihood)
      ? '<div class="print-risk">'+matrixHTML(String(record.impact),String(record.likelihood),true)+'</div>' : "";
    return '<section class="ovr-document-section"><h2><b>'+number+'</b>'+esc(tr(section.label))+
      '</h2><dl>'+rows.join("")+'</dl>'+matrix+'</section>';
  }).join("");
  return '<article class="ovr-print-document" aria-label="'+t("نسخة البلاغ للطباعة","Printable report")+'">'+
    '<div class="ovr-document-masthead"><img src="/logo.png" alt=""><div><strong>'+esc(facilityLabel())+'</strong><p>'+
    t("قسم الجودة وسلامة المرضى","Quality and Patient Safety Department")+'</p></div></div>'+
    '<div class="ovr-document-title"><h1>'+t("تقرير حادثة أو واقعة","Incident / Occurrence Report")+'</h1>'+
    '<span>'+esc(tr(stages[r.stage]))+'</span></div>'+
    '<dl class="ovr-document-meta">'+meta(t("رقم البلاغ","Report reference"),r.id,true)+
    meta(t("تاريخ رفع البلاغ","Submitted on"),dateTime(r.created))+
    (r.score==null?"":meta(t("مستوى خطورة الحادثة","Incident Risk Level"),scoreInfo(r.score)[1]+" ("+r.score+")"))+'</dl>'+
    sections+
    '<div class="ovr-document-end">'+esc(facilityLabel())+'<b dir="ltr">'+esc(r.id)+'</b></div></article>';
}
function sectionSummary(n,record,r) {
  const values=schema.sections[n].fields.filter(f=>record?.[f.key]!==undefined).map(f=>{
    const value=record[f.key];
    const display=reportFieldText(f,value);
    return '<div><dt>'+tr(f.label)+'</dt><dd>'+esc(display||"—")+'</dd></div>';
  }).join("");
  let extra="";
  if(n===5 && record?.anonymous && r.role==="risk")return '<section class="panel summary"><h2>'+tr(schema.sections[5].label)+'</h2>'+button(t("إظهار بيانات المُبلّغ","Show reporter details"),"reveal-reporter","outline")+'<dl id="private-reporter" hidden></dl></section>';
  if (n===5) extra='<div><dt>'+t("تاريخ البلاغ","Report date")+'</dt><dd>'+dateTime(r.created)+'</dd></div>';
  if (n===11) extra='<div><dt>'+t("حالة الإغلاق","Closure status")+'</dt><dd>'+tr(stages[r.stage])+'</dd></div>'+deadlineHTML(r);
  if(n===11 && record?.review_notes)extra+='<p>'+t("ملاحظات مراجعة المخاطر","Risk review notes")+' · '+esc(record.review_notes)+'</p>';
  if (n===12 && record) extra=matrixHTML(String(record.impact),String(record.likelihood),["risk","admin"].includes(r.role));
  return '<section class="panel summary"><h2><b>'+n+'</b> '+tr(schema.sections[n].label)+'</h2><dl>'+values+'</dl>'+(!(values||extra)?'<p class="muted">—</p>':"")+extra+'</section>';
}
function workflow(r) {
  const order=r.workflow===2 ? ["intake","assessment","review","response","feedback","closed"] : Object.keys(stages).filter(step=>!["intake","returned"].includes(step));
  if (["returned"].includes(r.stage)) return "";
  const index=order.indexOf(r.stage);
  const responsibleDepartment=r.sections["1"]?.[r.stage==="response"?"responding":"reporting"];
  const department=field(1,"reporting").choices[responsibleDepartment];
  const departmentHead=department?esc(t("رئيس ","Head of ")+tr(department)):t("رئيس القسم المعني","Responding department head");
  const next={
    intake:t("إدارة المخاطر","Risk Management"),
    assessment:departmentHead, review:t("إدارة المخاطر","Risk Management"),
    response:departmentHead,
    feedback:t("المُبلّغ والمدير المباشر، ثم إدارة المخاطر للإغلاق","Reporter and direct manager, then Risk Management for closure")
  };
  return '<section class="panel workflow"><h2>'+t("مسار البلاغ","Report workflow")+'</h2><ol>'+
    order.map((step,i)=>'<li class="'+(i<index?"done":i===index?"current":"")+'"'+(i===index?' aria-current="step"':"")+'><b>'+(i<index?"✓":i+1)+'</b>'+esc(tr((r.workflow===2?schema.workflow_labels:stages)[step]))+'</li>').join("")+
    '</ol><p>'+ (r.actions.length?t("إجراء متاح لك","Your action is available"):r.stage!=="closed"?t("بانتظار ","Waiting for ")+next[r.stage]:t("اكتملت معالجة البلاغ","Report workflow complete"))+'</p></section>';
}
function detail() {
  const r=selected;
  const alertKey="ovr-flag-dismiss:"+state.account+":"+r.id;
  const hiddenAlert=r.role==="risk" && sessionStorage.getItem(alertKey)===String(r.owner_flag_count);
  const ownerNotice=r.role==="risk" && r.owner_flag_count?
    '<div class="owner-flag-actions">'+button((hiddenAlert?t("عرض أوسمة الحساب","View account flags"):t("مراجعة حساب المُبلّغ الموسوم","Review flagged reporter account"))+" ("+r.owner_flag_count+")","inspect-owner","outline")+
    (hiddenAlert?"":button(t("إخفاء التنبيه","Dismiss alert"),"dismiss-owner","outline"))+'</div>':"";
  const numbers=["risk","admin"].includes(r.role)?[...Array.from({length:15},(_,i)=>i+1),...(r.stage==="returned"?[16]:[])]:Object.keys(r.sections).map(Number).sort((a,b)=>a-b);
  document.querySelector("#page").innerHTML=heading(r.id,tr((r.workflow===2?schema.workflow_labels:stages)[r.stage]))+
    '<p class="print-confidential">'+esc(facilityLabel())+'</p>'+workflow(r)+'<div class="controls">'+
    button(t("طباعة / حفظ PDF","Print / Save PDF"),"print","outline")+
    r.actions.map((a,i)=>button(tr(actions[a]),"action-"+i,a==="return"?"return-report":"")).join("")+(r.can_flag_owner!==undefined?button(t("وسم البلاغ","Flag report"),"manage-flag","outline"):"")+'</div><div id="action-area"></div>'+
    (r.flag||ownerNotice?'<aside class="'+(hiddenAlert&&!r.flag?'quiet-flag':'panel private-marker')+'">'+(r.flag?esc(r.flag.kind==="duplicate"?t("مكرر","Duplicate")+" · "+r.flag.original:t("اشتباه إساءة استخدام","Suspected misuse"))+' · '+esc(r.flag.reason):"")+
      ownerNotice+'</aside>':"")+
    (Object.keys(r.deadlines).length?'<div class="sla-strip panel">'+deadlineHTML(r)+'</div>':"")+
    '<div class="summaries">'+numbers.map(n=>sectionSummary(n,r.sections[n],r)).join("")+'</div>'+printDocument(r);
  on("dismiss-owner","click",()=>{sessionStorage.setItem(alertKey,String(r.owner_flag_count));detail();});
  on("inspect-owner","click",async ()=>{
    const reference={...tracking};
    const info=await api("owner-flags",reference);
    if(selected!==r || current!=="detail")return;
    const rows=info.flags.map((item,i)=>'<article><strong dir="ltr">'+esc(item.report)+'</strong><p>'+esc(item.kind==="duplicate"?t("مكرر","Duplicate"):t("اشتباه إساءة استخدام","Suspected misuse"))+' · '+esc(item.reason)+'</p>'+button(t("فتح البلاغ","Open report"),"source-"+i,"outline")+button(t("إزالة وسم الحساب","Clear account flag"),"clear-owner-"+i,"outline")+'</article>').join("");
    const dialog=directoryDialog(t("مراجعة أوسمة الحساب","Review account flags"),(info.flags.length?'<h3>'+esc(tr(info.names))+'</h3><bdi>'+esc(info.username)+'</bdi>':"")+'<div class="flag-sources">'+(rows||t("لا توجد أوسمة حالية.","No active flags."))+'</div>');
    info.flags.forEach((item,i)=>{
      on("source-"+i,"click",async()=>{dialog.close();await openReport(item.report);});
      on("clear-owner-"+i,"click",async e=>{
        if(!window.confirm(t("إزالة وسم الحساب المرتبط بهذا البلاغ؟ سيبقى وسم البلاغ محفوظًا.","Clear the account flag linked to this report? The report flag will be retained.")))return;
        const trigger=e.currentTarget;trigger.disabled=true;
        try{await api("action",{...reference,action:"clear-owner-flag",report:item.report});dialog.close();await openReport(reference.id);}
        catch(err){dialog.querySelector(".dialog-status").textContent=tr(errors[err.message]||errors.network);}
        finally{trigger.disabled=false;}
      });
    });
  });
  on("reveal-reporter","click",async e=>{
    const toggle=e.currentTarget,box=document.getElementById("private-reporter");
    if(!box.hidden){box.hidden=true;box.replaceChildren();toggle.textContent=t("إظهار بيانات المُبلّغ","Show reporter details");return;}
    toggle.disabled=true;
    try{
      const info=await api("reporter-details",tracking);
      box.innerHTML=schema.sections[5].fields.filter(f=>f.key!=="anonymous" && info[f.key]).map(f=>'<div><dt>'+esc(tr(f.label))+'</dt><dd>'+esc(info[f.key])+'</dd></div>').join("");
      box.hidden=false;toggle.textContent=t("إخفاء بيانات المُبلّغ","Hide reporter details");
    }finally{toggle.disabled=false;}
  });
  on("print","click",()=>window.print());
  const save=async (action,data={})=>{
    await api("action",{...tracking,action,...data});
    state=await loadSummaries(); await openReport(tracking.id,tracking.token);
    notice(t("تم حفظ الإجراء.","Action saved."));
  };
  on("manage-flag","click",()=>{
    activeAction="flag";
    const flag=r.flag||{};
    const area=document.querySelector("#action-area");
    area.innerHTML='<form class="panel admin-edit" id="flag-form"><label>'+t("تصنيف داخلي","Internal classification")+'<select name="kind"><option value="duplicate">'+t("بلاغ مكرر","Duplicate report")+'</option><option value="suspected_misuse">'+t("اشتباه إساءة استخدام","Suspected misuse")+'</option></select></label>'+
      '<label id="original-field">'+t("رقم البلاغ الأصلي","Original report number")+'<input name="original" dir="ltr" placeholder="OVR-0001"></label><label>'+t("سبب الوسم","Reason")+'<textarea name="reason" maxlength="500" required></textarea></label>'+
      (r.can_flag_owner?'<label><input type="checkbox" name="markOwner">'+t("وسم حساب المُبلّغ للمراجعة","Flag reporter account for review")+'</label>':"")+
      '<button type="submit">'+t("حفظ الوسم","Save flag")+'</button>'+(r.flag?button(t("إزالة الوسم","Remove flag"),"unflag","outline"):"")+'</form>';
    const form=document.getElementById("flag-form"), fields=form.elements;
    fields.kind.value=flag.kind||"duplicate";fields.original.value=flag.original||"";fields.reason.value=flag.reason||"";
    if(fields.markOwner) fields.markOwner.checked=Boolean(flag.mark_owner);
    const sync=()=>{fields.original.required=fields.kind.value==="duplicate";document.getElementById("original-field").hidden=!fields.original.required;};
    fields.kind.onchange=sync;sync();
    on("flag-form","submit",e=>{e.preventDefault();return save("flag",{kind:fields.kind.value,original:fields.original.value.trim().toUpperCase(),reason:fields.reason.value,mark_owner:Boolean(fields.markOwner?.checked)});});
    on("unflag","click",()=>save("unflag"));
  });
  r.actions.forEach((action,i)=>on("action-"+i,"click",async ()=>{
    activeAction=action;
    const area=document.querySelector("#action-area");
    if(action==="close"){
      area.innerHTML='<form class="panel" id="close-report"><label>'+t("ملاحظات الإغلاق","Closure notes")+'<textarea name="notes" maxlength="6000"></textarea></label><button type="submit">'+tr(actions.close)+'</button></form>';
      const form=area.querySelector("form");
      form.elements.notes.required=[14,15].some(n=>r.sections[n]?.satisfied===1);
      form.onsubmit=async e=>{e.preventDefault();const btn=form.querySelector("button");btn.disabled=true;
        try{await save("close",{"11":{notes:form.elements.notes.value}});}catch(err){notice(tr(errors[err.message]||errors.network),true);}finally{btn.disabled=false;}};
      form.elements.notes.focus();return;
    }
    if (!actionFields[action]) {
      const trigger=document.getElementById("action-"+i);
      const dialog=document.createElement("dialog");
      dialog.className="confirm-action-dialog";
      dialog.setAttribute("aria-labelledby","dialog-action-title");
      const title=tr(actions[action]);
      dialog.innerHTML='<h2 id="dialog-action-title">'+esc(title)+'</h2><p dir="ltr"><bdi>'+esc(r.id)+'</bdi></p>'+
        '<p class="dialog-message" role="status"></p><div class="controls">'+button(t("تأكيد الإجراء","Confirm action"),"confirm")+
        button(t("إلغاء","Cancel"),"dismiss-confirm","outline")+'</div>';
      document.body.append(dialog);
      const confirm=dialog.querySelector("#confirm"),dismiss=dialog.querySelector("#dismiss-confirm");
      let pending=false,done=false;
      dialog.addEventListener("cancel",e=>{if(pending)e.preventDefault();});
      dialog.addEventListener("close",()=>{
        dialog.remove();activeAction=null;
        (trigger.isConnected?trigger:document.getElementById("print"))?.focus({preventScroll:true});
      },{once:true});
      dismiss.onclick=()=>dialog.close();
      confirm.onclick=async ()=>{
        if(pending)return;
        pending=true;confirm.disabled=true;dismiss.disabled=true;
        const message=dialog.querySelector(".dialog-message");
        message.textContent=t("جارٍ الحفظ…","Saving…");
        try {
          await api("action",{...tracking,action});
          done=true;
          confirm.hidden=true;
          dismiss.textContent=t("تم","Done");
          message.textContent=action==="route"?t("تمت إحالة البلاغ لرئيس القسم.","Report referred to the department head."):t("تم تنفيذ الإجراء.","Action completed.");
          state=await loadSummaries();await openReport(r.id,tracking.token);
        } catch(err){
          message.textContent=done?t("تم حفظ الإجراء. حدّث الصفحة لعرض الحالة الجديدة.","Action saved. Refresh to see the new status."):tr(errors[err.message]||errors.network);
        } finally {
          pending=false;dismiss.disabled=false;confirm.disabled=done;
          (done?dismiss:confirm).focus({preventScroll:true});
        }
      };
      dialog.showModal();
      return;
    } else {
      const defaults={...r.sections};
      if (action==="review" && r.sections["7"]?.medication) defaults[10]={category:[6],med_code:r.sections["7"].med_code};
      const fields=action==="resubmit" && !r.sections[1]?[4]:r.workflow===2 && action==="review" ? [10,11,12] : actionFields[action];
      const labels={
        assess:t("اعتماد مراجعة القسم وإعادة البلاغ للمخاطر","Approve department review and return to Risk Management"),
        review:t("استكمال البلاغ وإحالته لمنع التكرار","Complete risk review and refer for prevention"),
        respond:t("اعتماد خطة منع التكرار وإتاحتها للملاحظات","Confirm prevention plan and share for feedback")
      };
      const label=r.workflow===2 ? labels[action] || tr(actions[action]) : tr(actions[action]);
      const reply=r.sections[11]?.reply;
      const replyPreview=action==="reporter-feedback" ? '<section class="panel"><h2>'+t("رد إدارة المخاطر للمُبلّغ","Risk Management reply to reporter")+'</h2><p dir="auto">'+(reply?esc(reply).replace(/\n/g,"<br>"):t("لم يُسجّل رد نصي في البند ١١.","No written reply was recorded in item 11."))+'</p></section>' : "";
      const signer=state.profile;
      const signed=fields.find(n=>[8,13,15].includes(n));
      if(signed && signer) defaults[signed]={...defaults[signed],name:signer.names[0],signature:signer.names[0],badge:signer.badge||"",title:signer.title||"",date:new Date(Date.now()+10800000).toISOString().slice(0,10)};
      area.innerHTML=replyPreview+formHTML(fields,defaults,label);
      if(signed)for(const key of ["name","signature","date","badge","title"]){
        const input=area.querySelector('[data-field="'+signed+'.'+key+'"]');
        if(input && (input.value || key==="badge"))input.readOnly=true;
      }

      if(action==="resubmit"){
        const privateChoice=area.querySelector('[data-field="5.anonymous"]');
        if(privateChoice)privateChoice.disabled=true;
      }
      let editMatrix=false;
      if(action==="review" && fields.includes(12) && r.sections[12]){
        const matrix=area.querySelector('[data-section="12"]');
        const inputs=matrix.querySelectorAll("select");
        inputs.forEach(input=>input.disabled=true);
        matrix.querySelector("legend").insertAdjacentHTML("afterend",button(t("تعديل المصفوفة","Edit matrix"),"edit-matrix","outline"));
        on("edit-matrix","click",e=>{
          e.preventDefault(); editMatrix=true;
          inputs.forEach(input=>input.disabled=false);
          e.currentTarget.hidden=true; inputs[0].focus();
        });
      }
      configureForm(data=>save(action,{...data,edit_matrix:editMatrix}));
    }
    const first=area.querySelector("input:not([type=hidden]),select,textarea");
    first?.focus({preventScroll:true});
  }));
}
on("language","click",()=>{
  const form=document.querySelector("#ovr-form");
  const values=form ? [...form.querySelectorAll("[data-field], [data-time-part]")].map(el=>({value:el.value,checked:el.checked})) : null;
  const registration=document.querySelector("#register-form");
  const draft=registration?new FormData(registration):null;
  const editingMatrix=document.querySelector("#edit-matrix")?.hidden;
  const opened=activeAction;
  const username=document.querySelector("#username")?.value;
  const ref=document.querySelector("#ref")?.value, key=document.querySelector("#key")?.value;
  lang=1-lang;localStorage.setItem("ovr-lang",lang?"en":"ar");render();
  if(draft){
    const fresh=document.querySelector("#register-form");
    for(const [key,value] of draft){
      const control=fresh.elements.namedItem(key);
      if(control) control.value=value;
    }
    fresh.elements.role.dispatchEvent(new Event("change"));
    fresh.querySelector(".department-picker").dispatchEvent(new Event("change"));
  }
  if (opened && current==="detail") document.querySelector("#action-"+selected.actions.indexOf(opened))?.click();
  if(editingMatrix) document.querySelector("#edit-matrix")?.click();
  if (values) {
    const controls=[...document.querySelectorAll("#ovr-form [data-field], #ovr-form [data-time-part]")];
    controls.forEach((el,i)=>{el.value=values[i].value;el.checked=values[i].checked;});
    controls[0]?.dispatchEvent(new Event("change",{bubbles:true}));
    document.querySelectorAll(".department-picker").forEach(picker=>picker.dispatchEvent(new Event("change",{bubbles:true})));
  }
  if (username !== undefined) document.querySelector("#username").value=username;
  if (current==="track") {
    document.querySelector("#ref").value=ref || "";
    document.querySelector("#key").value=key || "";
  }
});
(async ()=>{
  try { await refresh(); }
  catch { app.textContent=t("تعذّر بدء النظام.","Could not initialize the system."); }
})();
setInterval(async ()=>{
  try {
    if (current==="home" && !document.querySelector("dialog[open], #account-menu:not([hidden])") && ["risk","admin","manager"].includes(state?.profile?.role) && !document.activeElement?.closest("button, input, select, textarea")) await refresh();
    if (current==="detail" && !activeAction && !document.querySelector("dialog[open]") && selected?.role==="risk") await openReport(tracking.id,tracking.token);
  } catch { /* The next refresh can recover the dashboard. */ }
},30000);
