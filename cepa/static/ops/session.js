import {h, $, t, date} from '../ui.js'
import {icon} from '../channel-view.js'

export function accountDialog({state,api,href,refresh}){
  const s=state.session, lab=s.kind==='demo', retained=s.kind==='private', dialog=$('#manage')
  const b=(id,label,cl='')=>h`<button data-manage="${id}" class="${cl}">${label}</button>`
  const head=h`<header><h2 id="acct-title">${t('Session & privacy','الجلسة والخصوصية')}</h2><button id="close">${t('Close','أغلق')}</button></header>`
  function set(body){
    dialog.setAttribute('aria-labelledby','acct-title')
    dialog.innerHTML=String(h`${head}${body}<p role="alert"></p>`)
    $('#close').onclick=()=>dialog.close()
  }
  function draw(){
    set(h`<p>${lab?t('A separate, fictional exercise is active in this browser. Use sample files only.','أنت في تجربة منفصلة ببيانات خيالية. استخدم ملفات تجريبية فقط.'):
      retained?t('Private journal on this installation. Anyone with this browser profile or your single-use key can access it.','سجل خاص على هذا الجهاز. يمكن لمن يستخدم المتصفح أو يملك مفتاح الاستعادة الوصول إليه.'):
      t('Temporary session. Cases expire after 24 hours. Start a private journal to keep product versions and monitor changes.','جلسة مؤقتة. تنتهي الملفات بعد ٢٤ ساعة. افتح سجلاً خاصاً لحفظ إصدارات المنتج ومراقبة التغييرات.')}</p>
      ${s.expires&&h`<p>${t('Session expiry','انتهاء الجلسة')} · ${date(s.expires*1000,true)}</p>`}
      ${!lab&&s.can_retain&&h`<section>
      <h3>${t('Private retention','مدة الاحتفاظ الخاصة')}</h3>
      <p>${t('Keeps cases, attachments, messages and product records together. At expiry the service deletes them on its next cleanup. Save a key for access after 30 days or after signing out.','يحتفظ بالحالات والمرفقات والرسائل وسجلات المنتجات معاً. تحذفها الخدمة عند أول تنظيف بعد انتهاء المدة. احفظ مفتاحاً للعودة بعد ٣٠ يوماً أو بعد تسجيل الخروج.')}</p>
      <label>${t('Retain from today','احتفظ بالسجلات من اليوم')}<select id="keep-for">${[30,90,180,365].map(n=>h`<option value="${n}">${n} ${t('days','يوماً')}</option>`)}</select></label>
      <div class="actions">${b('private',retained?t('Change retention','تعديل المدة'):t('Keep a private journal','حفظ سجل خاص'),'primary')}
      ${retained&&b('key',t('Replace return key','استبدل مفتاح الاستعادة'))}</div></section>
      ${!retained&&h`<details><summary>${t('Reopen a private journal','استعادة سجل خاص')}</summary>
      <label>${t('Single-use return key','مفتاح عودة لمرة واحدة')}<input id="recovery" autocomplete="off" maxlength="43" type="password"></label>
      <div class="actions">${b('recover',t('Reopen and end older sessions','افتح وأنهِ الجلسات السابقة'))}</div></details>`}`}
      ${retained&&h`<p><a href="${href('negotiate')}#phone-link">${t('Manage WhatsApp access','إدارة الوصول عبر واتساب')}</a></p>`}
      ${s.can_demo&&h`<section><h3>${t('Private exercise','محاكاة منفصلة')}</h3>
      <p>${t('Switches the exporter context for all OriginBridge tabs in this browser. The private journal stays separate. Supplier and reviewer links are individually scoped.','يبدّل سياق المصدّر في كل علامات التبويب لهذا المتصفح. يبقى السجل الخاص منفصلاً. لكل مورد أو مراجع صلاحية محددة.')}</p>
      <div class="actions">${lab?[b('leave',t('Return to exporter','العودة للمصدّر'),'primary'),b('reset_demo',t('Reset this exercise','إعادة ضبط التجربة'),'danger')]:
        b('demo',s.has_demo?t('Resume exercise','استئناف المحاكاة'):t('Start isolated exercise','ابدأ تجربة منفصلة'))}</div></section>`}
      ${!lab&&h`<section class="actions">${retained&&b('sign_out',t('Sign out','تسجيل الخروج'))}${b('delete',t('Erase this exporter workspace','احذف مساحة المصدّر الحالية'),'danger')}</section>`}`)
    dialog.querySelectorAll('[data-manage]').forEach(x=>x.onclick=()=>choose(x.dataset.manage))
  }
  async function choose(action){
    const msg={
      delete:t('Permanently erase cases, grants, documents, outcomes and passports in this exporter workspace?','هل تحذف نهائياً كل الحالات والأذونات والمستندات والنتائج والجوازات؟'),
      reset_demo:t('Erase all activity and links in this isolated exercise and start again?','حذف كل الأنشطة والروابط الخاصة بالتجربة وبدء تجربة جديدة؟'),
      private:t('Keep all records for the selected period and issue a new single-use key? Your previous return key will stop working.','حفظ جميع السجلات للفترة المحددة وإصدار مفتاح جديد يلغي السابق؟'),
      key:t('Invalidate the previous return key?','إلغاء مفتاح العودة السابق؟'),
      recover:t('Restore this private journal and invalidate its previous sessions?','استعادة السجل وإلغاء الجلسات السابقة؟'),
      sign_out:t('You will need your single-use return key to sign in again. Sign out now?','ستحتاج إلى مفتاح العودة لتسجيل الدخول مجدداً. تسجيل الخروج؟')
    }[action]
    if(msg&&!confirm(msg))return
    const payload={action,confirm:true,room:s.kind,revision:s.revision}
    if(action==='private')payload.days=Number($('#keep-for').value)
    if(action==='recover')payload.key=$('#recovery').value.trim()
    dialog.querySelectorAll('button').forEach(btn=>btn.disabled=true)
    try{
      const out=await api('session',payload)
      if(out.key){
        set(h`<h3>${t('Save this key privately now','احفظ مفتاحك الآن بسرية')}</h3>
          <p>${t('The key is shown once. Keep it in your password manager. Never send it to a reviewer, supplier or chat.','يظهر المفتاح مرة واحدة. خزّنه في مدير كلمات المرور. لا تشاركه مع مراجع أو مورد أو عبر المحادثة.')}</p>
          <output dir="ltr">${out.key}</output>
          <div class="actions">${b('copy',t('Copy key','نسخ المفتاح'))}</div>`)
        $('[data-manage=copy]').onclick=async e=>{
          try{await navigator.clipboard.writeText(out.key);e.target.textContent=t('Copied','تم النسخ')}
          catch{e.target.textContent=t('Select the key above','حدد المفتاح أعلاه')}
        }
        dialog.onclose=()=>{dialog.replaceChildren();refresh()}
        return
      }
      if(action==='recover'){
        dialog.onclose=()=>{dialog.replaceChildren();location.replace(href('today',null))}
        set(h`<p>${t('Journal restored. The old key and earlier sessions are now invalid. Use Replace return key in Session before signing out.','استُعيد السجل. أُبطل المفتاح والجلسات السابقة. استبدل مفتاح العودة من «الجلسة» قبل تسجيل الخروج.')}</p>`)
        return
      }
      location.replace(href(out.mode==='demo'?'studio':'today',null))
    }catch(e){
      dialog.querySelector('[role=alert]').textContent=e.message
      dialog.querySelectorAll('button').forEach(btn=>btn.disabled=false)
    }
  }
  draw()
  dialog.onclose=()=>dialog.replaceChildren()
  dialog.showModal()
}
