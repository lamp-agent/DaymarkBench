const form=get("plan"), message=get("save-message");
const inputs=Array.from(form.querySelectorAll("[data-key]"));
function valid(node,ok,zh,en){
  node.setCustomValidity(ok?"":labels(zh,en));
}
function check(){
  for(const key of ["study","agent"]){
    const el=get(key);
    valid(el,/^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/.test(el.value),
          "请填写有效代号。","Enter a valid code.");
  }
  valid(get("seed"),![__PRACTICE__,__EXAMPLE__].includes(get("seed").valueAsNumber),
        "此种子保留给演练。","This seed is reserved for practice.");
  for(const el of inputs){
    valid(el,!!el.value.trim(),"该项需要现场决定。","Record this site decision.");
  }
}
form.addEventListener("input",()=>{
  message.textContent="";
  check();
});
form.onsubmit=event=>{
  event.preventDefault();
  check();
  if(!form.reportValidity())return;
  const plan={
    kit:"__KIT__",
    study:get("study").value,
    agent:get("agent").value,
    blocks:get("blocks").valueAsNumber,
    seed:get("seed").valueAsNumber,
    lang:get("language").value,
    decisions:Object.fromEntries(inputs.map(el=>[el.dataset.key,el.value.trim()])),
    confirmed:get("confirm").checked
  };
  const file=new Blob([JSON.stringify(plan,null,2)+"\n"],{type:"application/json"});
  const url=URL.createObjectURL(file), link=document.createElement("a");
  link.href=url;
  link.download="plan.json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
  message.textContent=labels("请检查下载目录中的 plan.json，转移到包外的私有目录后再运行 prepare。",
                             "Check for plan.json in Downloads and move it to a private folder outside the kit before running prepare.");
};
get("clear").onclick=()=>{
  if(!window.confirm(labels("清除尚未保存的内容？","Clear all unsaved entries?")))return;
  form.reset();
  check();
  message.textContent="";
  get("study").focus();
};
