import {h,t,sourceLink} from './ui.js'

const options = {
  '':['Keep open for review','أبقِ المسألة قيد المراجعة'],
  not_caused_by_separation:['Separation did not cause a classification change','لم ينتج تغيّر التصنيف عن الفصل'],
  exception_documented:['The qualifying reaction is documented','التفاعل المؤهّل موثّق'],
  separation_without_exception:['Separation without a qualifying reaction','فصل دون تفاعل مؤهّل']
}

export function productionSummary(record) {
  if(!record)return ''
  return h`<section class="market-test conditional-rule">
    <h3>${t('Production record','سجل الإنتاج')} · <bdi>${record.rule}</bdi></h3>
    <p>${t(...record.note)} ${t(...record.place)}</p>
    ${record.reported&&h`<p>${t('Exporter check · page ','تحقّق المصدّر · صفحة ')}${record.page}</p>`}
    ${record.sources.map(x=>sourceLink(x.url,t('Signed annex · p. ','الملحق الموقّع · ص. ')+x.page))}
  </section>`
}

export function productionForm(v, bill) {
  const record=v?.evidence?.national?.process_check
  if(!record||record.finding==='source_review')return ''
  const saved=record.reported?bill.process_record:null
  return h`<section data-production>
    ${productionSummary(record)}
    <label>${t('Did separating a material from a man-made mixture change the tariff classification?',
        'هل تغيّر التصنيف الجمركي بسبب فصل مادة من خليط اصطناعي؟')}
      <select name="production_finding">${Object.entries(options).map(([key,words])=>
        h`<option value="${key}" ${saved?.finding===key&&h`selected`}>${t(...words)}</option>`)}</select>
    </label>
    <div class="grid">
      <label>${t('Manufacturing file reference','مرجع ملف التصنيع')}
        <input name="production_reference" value="${saved?.reference||''}" minlength="2" maxlength="120" dir="auto" autocomplete="off"></label>
      <label>${t('Source page','صفحة المصدر')}
        <input name="production_page" value="${saved?.page||''}" maxlength="4" inputmode="numeric" dir="ltr" autocomplete="off"></label>
    </div>
    <small>${t('Use an original record. If you change the product or process, recheck the new bill before recording evidence.',
              'استند إلى السجل الأصلي. عند تغيير المنتج أو العملية، افحص القائمة الجديدة قبل تسجيل الإثبات.')}</small>
  </section>`
}

export function productionRecord(data,v){
  const scope=v?.evidence?.national?.process_check?.scope_sha256
  if(!scope||!data.production_finding)return null
  const reference=data.production_reference.trim()
  const digits=data.production_page.trim().replace(/[٠-٩۰-۹]/g,x=>String(x.charCodeAt(0)%16))
  if(reference.length<2||!/^[0-9]{1,4}$/.test(digits)||Number(digits)<1)
    throw new Error(t('Give the production record reference and page (1–9999).','أدخل مرجع سجل الإنتاج ورقم الصفحة من 1 إلى 9999.'))
  return {scope_sha256:scope,reference,page:Number(digits),finding:data.production_finding}
}
