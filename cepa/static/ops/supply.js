import {h,t,num,aed,date} from '../ui.js'

const units=key=>({
  units:t('units','وحدة'),lots:t('lots','دفعة'),sets:t('sets','طقم'),kg:t('kg','كغ'),
  metres:t('metres','متر'),rolls:t('rolls','لفّة'),cartons:t('cartons','صندوق')
})[key]||key

export function allocation(order,coverage){
 if(!(order?.supplier_ids?.length>1))return h``
 const missing=coverage?.missing||[]
 const label=t('Split order','طلب موزّع')+' · '+order.line
 const note=coverage?.note
 return h`<div class="pp-list">
  <div data-order="split">
   <h3>${label}</h3>
   ${!order.allocated?h`<p class="warning">${t('Supplier shares need fresh evidence before concentration can be calculated.',
     'نسب المورّدين بحاجة إلى أدلة محدّثة لحساب تركز التوريد.')} · <bdi>${order.supplier_ids.join(' · ')}</bdi></p>`:
      order.lots.map(l=>h`<p>
       <strong><bdi>${l.name||l.supplier_id}</bdi></strong> · <bdi>${l.supplier_id}</bdi> · ${num(l.quantity)} ${units(l.unit)}
       · ${t('Quoted','العرض')} ${aed(l.amount_aed)}
       ${l.declaration_ref&&h`<br><small><bdi>${l.declaration_ref}</bdi>${l.declaration_page&&h` · ${t('p.','ص')} ${l.declaration_page}`} · ${date(l.declaration_until)}</small>`}
       ${missing.includes(l.supplier_id)&&h`<br><strong>${t('Missing final cost or UAE spend','ينقص إثبات التكلفة النهائية أو الإنفاق المحلي')}</strong>`}
      </p>`)}
   ${note&&h`<p>${t(...note)}</p>`}
  </div>
 </div>`
}
