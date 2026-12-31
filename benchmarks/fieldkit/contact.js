const contactForm=get("contact");
const role=get("contact-role");
const fields=Array.from(contactForm.querySelectorAll("input[type=text]"));
const message=get("contact-message");
function resetFields(){
  message.textContent="";
  for(const field of fields){
    field.value="";
    field.setCustomValidity("");
  }
  get("contact-confirm").checked=false;
}
role.onchange=resetFields;
for(const field of fields)field.oninput=()=>{
  field.setCustomValidity("");
  get("contact-confirm").checked=false;
  message.textContent="";
};
get("contact-clear").onclick=()=>{
  if(!window.confirm(labels("清空这份联系说明？","Clear this contact sheet?")))return;
  role.value="";
  resetFields();
  role.focus();
};
function makeContactSheet(){
  const participant=role.value==="participant";
  const zh=participant?"参与者现场联系说明":"评审者现场联系说明";
  const en=participant?"Participant contact sheet":"Reviewer contact sheet";
  const sheet=document.implementation.createHTMLDocument("DaymarkBench · "+en);
  sheet.documentElement.lang=lang()?"en":"zh-CN";
  function append(parent,tag,value){
    const element=sheet.createElement(tag);
    if(value!==undefined)element.textContent=value;
    parent.append(element);
    return element;
  }
  const charset=sheet.createElement("meta");
  charset.setAttribute("charset","utf-8");
  sheet.head.prepend(charset);
  const csp=append(sheet.head,"meta");
  csp.setAttribute("http-equiv","Content-Security-Policy");
  csp.setAttribute("content","default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'");
  const viewport=append(sheet.head,"meta");
  viewport.name="viewport";
  viewport.content="width=device-width,initial-scale=1";
  append(sheet.head,"style",
    "*{box-sizing:border-box}body{max-width:760px;margin:0 auto;padding:5vw;color:#15373a;background:#f8f8f3;font:16px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}"+
    "header{font-weight:700;color:#006459;border-bottom:2px solid;padding-bottom:12px}h1{font:700 clamp(26px,4vw,38px)/1.25 Georgia,serif;margin:22px 0 4px}"+
    "h2{font-size:16px;margin:0;color:#006459}section{padding:13px 0;border-top:1px solid #ccd7d0;break-inside:avoid}p{margin:5px 0}"+
    "small{display:block;color:#49666a;font-size:14px;margin-bottom:5px}aside{margin:18px 0;padding:12px 16px;border-left:3px solid #006459;background:#e4f1ea;font-size:14px}"+
    "@page{size:A4;margin:16mm}@media print{body{background:white;padding:0;font-size:11pt}section{padding:6pt 0}aside{margin:8pt 0;font-size:10pt}}");
  function pair(parent,tag,chinese,english){
    append(parent,tag,lang()?english:chinese).lang=lang()?"en":"zh-CN";
    append(parent,"small",lang()?chinese:english).lang=lang()?"zh-CN":"en";
  }
  append(sheet.body,"header","DaymarkBench");
  pair(sheet.body,"h1",zh,en);
  const note=append(sheet.body,"aside");
  pair(note,"p",
    participant?"请在同意前核对安排。代号由主持人另表保管，可用于撤回。退出网页不会通知主持人。":
      "请仅交回最终评审。退出网页不会通知主持人。请按约定清理个人草稿。",
    participant?"Check these terms before agreeing. The coordinator keeps a separate key for withdrawal. Leaving the page sends no notice.":
      "Return only the final review. Leaving the page sends no notice. Remove private drafts as agreed.");
  for(const field of fields){
    const row=append(sheet.body,"section");
    const label=field.closest("label");
    pair(row,"h2",label.querySelector(".zh").textContent,label.querySelector(".en").textContent);
    append(row,"p",field.value.trim());
  }
  return "<!doctype html>\n"+sheet.documentElement.outerHTML+"\n";
}
contactForm.onsubmit=event=>{
  event.preventDefault();
  for(const field of fields){
    field.setCustomValidity(field.value.trim()?"":labels("请填写可用的现场说明。","Enter the site instructions."));
  }
  if(!contactForm.reportValidity()||!["participant","reviewer"].includes(role.value))return;
  const source=makeContactSheet();
  const url=URL.createObjectURL(new Blob([source],{type:"text/html;charset=utf-8"}));
  const a=document.createElement("a");
  a.href=url;
  a.download=role.value+"-site.html";
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
  message.textContent=labels("请在包外打开并核对下载的 ","Open and check the downloaded ")+
    a.download+labels("，只发给对应角色。"," outside the kit. Share it only with the intended role.");
};
role.value="";
resetFields();
