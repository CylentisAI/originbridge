import {controls,formValues,interaction,retainPanels,downloadLocal,setNumber} from './commerceUI.js'
import {ruleText} from '../rule-text.js'
import {invoiceRegion} from './invoice.js'

function copy(t){
  return {
    hold:t('Keep the price','تثبيت السعر'),
    recover:t('Recover costs','استرداد التكاليف'),
    share:t('Split the benefit','تقاسم المنفعة'),
    protect:t('Protect buyer savings','حماية وفر المشتري'),
    volume:t('Volume discount','خصم الكمية'),
    negotiated:t('Your negotiated price','السعر المتفق عليه'),
    current:t('Current production','الإنتاج الحالي'),
    indicative:t('Indicative sourcing plan','خطة توريد تقديرية'),
    override:t('Your delivered price','سعر التوريد الذي أدخلته'),
    quote:t('Reviewed supplier offer','عرض مورد تمت مراجعته'),
    offer:t('Conditional supplier offer','عرض مورّد مشروط'),
    offer_pending:t('Finish the supplier evidence review before preparing a buyer copy.','أكمل مراجعة أدلة المورد قبل إعداد نسخة المشتري.'),
    offer_unavailable:t('No complete, current supplier offer meets the mandate. Review its limits and evidence.','لا يوجد عرض حالي كامل يطابق التفويض. راجع القيود والأدلة.'),
    override_ignored:t('The current supplier offer replaces your earlier manual price. Saving these terms clears that override.','يحل عرض المورد الحالي محل السعر اليدوي السابق. يزيل حفظ الشروط ذلك السعر.'),
    source_replaced:t('The supplier evidence changed. Review the new source before reusing your commercial terms.','تغيّرت أدلة المورد. راجع المصدر الجديد قبل إعادة استخدام الشروط التجارية.'),
    offer_expired:t('This mandate expired. Review the supplier round before using another quote.','انتهت صلاحية التفويض. راجع جولة التفاوض قبل استخدام عرض آخر.'),
    source:t('Supplier price +10%','سعر المورد +10%'),
    freight:t('Freight +20%','الشحن +20%'),
    fx:t('Quote exchange rate +10%','سعر صرف العرض +10%'),
    late:t('30 more days to collect','تأخير التحصيل 30 يومًا'),
    fewer:t('25% fewer shipments','انخفاض الشحنات بنسبة 25%'),
    standard:t('Preference denied','رفض المعاملة التفضيلية'),
    rule_after:t('The repriced production fails the origin or evidence check.','الإنتاج بالسعر المعدّل لا يجتاز فحص المنشأ أو الأدلة.'),
    no_price:t('I cannot substantiate a positive price at this limit.','تعذّر إثبات سعر موجب عند هذا الحد.'),
    invalid_bases:t('Check the revised price, FOB and customs value.','تحقّق من السعر المعدّل وقيمة FOB والقيمة الجمركية.'),
    rates_changed:t('The tariff basis changed. Recheck the assessment.','تغيّر أساس التعرفة. راجع التقييم.'),
    floor:t('Below the buyer’s saving floor.','أقل من الحد الأدنى لوفر المشتري.'),
    margin:t('Below your margin target.','أقل من هامش الربح المستهدف.'),
    joint:t('No positive combined benefit.','لا توجد منفعة مشتركة موجبة.'),
    mandate_margin:t('Below the exporter minimum in the mandate.','أقل من حدّ المصدّر في التفويض.'),
    mandate_joint:t('Below the combined benefit required by the mandate.','أقل من المنفعة المشتركة المطلوبة بالتفويض.'),
    credit:t('Above the letter of credit. An amendment is required.','تجاوز حدّ الاعتماد المستندي. يلزم تعديل الاعتماد.'),
    budget:t('Above the authorised supplier premium.','تجاوز حدّ الزيادة المصرّح بها للمورد.'),
    invoice_update:t('Reissue the invoice before shipment.','أعد إصدار الفاتورة قبل الشحن.'),
    term:t('Supply the Incoterm.','حدّد شرط التسليم.'),
    price:t('Enter the full invoice price for this term.','أدخل سعر الفاتورة الكامل لهذا الشرط.'),
    price_anchor:t('Use the declared FOB or ex-works price and enter the negotiated change separately.','استخدم سعر FOB أو باب المصنع المصرّح به وأدخل التعديل المتفق عليه منفصلًا.'),
    customs:t('Enter an independent destination customs value.','أدخل قيمة جمركية مستقلة لبلد الوجهة.'),
    valuation:t('Specialist valuation required.','يلزم تقييم متخصص.'),
    value_link:t('Choose how the selling price affects customs value and record the evidence or assumption.','حدّد أثر سعر البيع على القيمة الجمركية وسجّل الدليل أو الافتراض.'),
    tax_basis:t('Choose the tax basis and rate, or explicitly exclude tax and clear all tax inputs.','اختر وعاء الضريبة ونسبتها أو استبعد الضريبة صراحةً وامسح مدخلاتها.'),
    unexpected_bridge:t('Review which valuation profile applies to this destination.','راجع طريقة التقييم المناسبة لهذه الوجهة.'),
    lower_ordinary:t('Ordinary duty is lower. Review the entry before claiming a preference.','الرسم العادي أقل. راجع القيد قبل طلب التفضيل.'),
    valuation_scenario:t('The link between price and value, adjustments and tax treatment are your assumptions. Confirm the import basis with a broker.','العلاقة بين السعر والقيمة والتعديلات والمعاملة الضريبية افتراضاتك. تحقّق من أساس الاستيراد مع مخلّص جمركي.'),
    recovery:t('Confirm the recoverable share of import tax.','أكّد النسبة القابلة للاسترداد من الضريبة.'),
    surcharge:t('The surcharge model is limited to India.','نموذج الرسم الإضافي خاص بالهند.'),
    surcharge_hold:t('Check the Indian surcharge exemption. Set the surcharge to zero to compare basic duty alone.',
      'تحقّق من الإعفاء من رسم الرعاية الاجتماعية في الهند. أدخل صفراً للرسم الإضافي لمقارنة الرسم الأساسي وحده.'),
    assessment:t('Resolve the source assessment first.','عالج ملاحظات التقييم الأصلي أولًا.'),
    historical_benchmark:t('Historical comparison only. Confirm both duty rates for the import date before negotiating or preparing a buyer proposal.','مقارنة تاريخية فقط. تأكد من الرسمين في تاريخ الاستيراد قبل التفاوض أو إعداد عرض للمشتري.'),
    no_source:t('No eligible production change is available for this case.','لا يوجد بديل إنتاج مؤهّل لهذه الشحنة.'),
    quote_invalid:t('Resolve the supplier’s terms.','راجع شروط المورد.'),
    quote_expired:t('The quote or declaration has expired.','انتهت صلاحية العرض أو الإقرار.'),
    conditional:t('Origin and the destination tariff still need confirmation.','لا يزال المنشأ وتعرفة الوجهة بحاجة إلى تأكيد.'),
    annual_run_rate:t('Annual figures repeat today’s terms and rates. Verify future tariff stages and demand.','تستخدم القيم السنوية شروط اليوم وتعرفة اليوم. تحقّق من المراحل المقبلة والطلب.'),
    basis_assumed:t('The customs value is an assumption.','القيمة الجمركية مفترضة.'),
    tax_omitted:t('Import tax excluded.','ضريبة الاستيراد مستبعدة.'),
    origin_assumed:t('Replacement origin, specification and price need evidence.','يلزم إثبات منشأ البديل ومواصفاته وسعره.'),
    unconfirmed:t('Confirm the costs and assumptions below.','أكّد التكاليف والافتراضات أدناه.'),
    place:t('Add the named port or place.','أضف الميناء أو المكان المسمّى.'),
    expired:t('Set a current proposal expiry.','حدّد تاريخ انتهاء صالح للعرض.'),
    insurance:t('Confirm seller-arranged insurance and the cost.','أكّد تأمين البائع وتكلفته.'),
    ddp:t('DDP assumes separately identified duties and import taxes. Confirm the seller can clear the goods.','يفترض DDP تمييز الرسوم والضرائب في السعر. تأكّد من قدرة البائع على التخليص.'),
    term_change:t('Reconcile the changed term and invoice with all documents.','طابق شرط التسليم المعدّل والفاتورة مع جميع المستندات.'),
    au_profit:t('A changed cost or price requires a new Australian profit basis for build-up.','يرتبط تعديل التكلفة أو السعر بإعادة تحديد أساس الربح الأسترالي لطريقة البناء التصاعدي.'),
    paused:t('Resolve the outstanding review or paused case.','استكمل المراجعة أو استأنف الشحنة المعلّقة.'),
    quote_window:t('The proposal outlasts the supplier’s quote.','صلاحية المقترح تتجاوز صلاحية عرض المورد.'),
    schedule_only:t('Agreement schedule comparison only. Check applied rates, staging and exemptions.','المقارنة وفق جدول الاتفاقية فقط. تحقّق من النسب المطبقة والمراحل والإعفاءات.'),
    special_levy:t('Check product-specific taxes with a specialist.','تحقّق من الضرائب الخاصة بالمنتج مع مختص.'),
    changed:t('The source shipment changed. Review fresh assumptions and save again.','تغيّرت الشحنة الأصلية. راجع الافتراضات واحفظها مجددًا.'),
    draft:t('Private draft','مسودة خاصة'), approved:t('Approved · Unsent','مُعتمد · غير مرسل'),
    revoked:t('Approval revoked','أُلغي الاعتماد'), stale:t('Approval out of date','الاعتماد لم يعد صالحًا'),
    preview:t('Unsaved comparison','مقارنة غير محفوظة')
  }
}

function draftHtml(ctx,draft) {
  const e=ctx.esc
  return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
    '<title>OriginBridge · Commercial proposal</title><style>body{font:16px/1.65 system-ui;color:#143e34;margin:2em auto;max-width:48em;padding:0 1em}section{white-space:pre-wrap;padding-bottom:2em;overflow-wrap:anywhere}section+section{border-top:1px solid #aaa;padding-top:2em;break-before:page}section::first-line{font-weight:bold;font-size:1.2em}@media print{body{font-size:11pt}}</style>'+
    '<body><section>'+e(draft.en)+'</section><section lang="ar" dir="rtl">'+e(draft.ar)+'</section></body></html>'
}

export function render(ctx){
  const {el,esc:e,t}=ctx
  if(ctx.data.empty){
    el.innerHTML=`<section class="card"><h2>${t('Choose a shipment to compare terms','اختر شحنة لمقارنة الشروط')}</h2>
      <p>${t('Start with the product, destination and proposed sale.','ابدأ بالمنتج والوجهة والبيع المقترح.')}</p>
      <button class="primary">${t('Open shipments','فتح الشحنات')}</button></section>`
    el.querySelector('button').onclick=()=>ctx.go('today')
    return
  }
  const labels=copy(t)
  const {money:m,number:n,pct,select,field,check,disclosure:panel,safeLink,dutyBasis,sourceLinks}=controls(ctx)
  const names={freight:t('International freight','الشحن الدولي'),insurance:t('Insurance','التأمين'),
    export_clearance:t('Export clearance','تخليص الصادرات'),import_clearance:t('Import clearance','تخليص الواردات'),
    delivery:t('After import','التوصيل بعد الاستيراد'),unloading:t('Unloading','التفريغ'),
    duty:t('Duty','الرسوم الجمركية'),import_tax:t('Import tax','ضريبة الاستيراد')}
  const risk={at_disposal:t('At seller’s premises, ready for collection','في مقر البائع عند الإتاحة للاستلام'),
    carrier:t('At handover to the carrier','عند التسليم للناقل'),alongside:t('Alongside the vessel','بمحاذاة السفينة'),
    on_board:t('On board at origin','على متن السفينة في بلد التصدير'),destination_ready:t('At destination, ready to unload','عند الوصول وقبل التفريغ'),
    destination_unloaded:t('After unloading at destination','بعد التفريغ في الوجهة')}
  const payer=key=>key==='seller'?t('Exporter','المصدّر'):key==='buyer'?t('Buyer','المشتري'):'—'
  const issue=key=>key==='volume'?t('Volume below discount threshold.','الكمية أقل من حدّ الخصم.'):labels[key]||key
  const messages=keys=>(keys||[]).map(key=>e(issue(key))).join(' ')
  const value=(label,value)=>`<div><dt>${e(label)}</dt><dd>${value}</dd></div>`
  const moneyBlock=(label,value,tip)=>`<div><span>${e(label)}</span><strong class="${value<0?'danger':''}">${m(value,true)}</strong><small>${e(tip)}</small></div>`
  const button=(id,text,primary=false,extra='')=>`<button type="button" data-do="${id}" ${extra} class="${primary?'primary':'secondary'}">${e(text)}</button>`
  const trigger=(id,text,primary=false)=>`<button type="submit" data-do="${id}" class="${primary?'primary':'secondary'}">${e(text)}</button>`
  function draw(data){
    const previous=el.firstElementChild
    const d=data,q=d.terms,row=d.selected,p=d.proposal,limits=d.limits
    const enabled=d.available
    const temp=d.approval==='preview'
    const ceiled=limits.credit_ceiling_aed!=null
    const summary=d.cautions.includes('historical_benchmark')?t('Historical comparison only','مقارنة تاريخية فقط'):enabled?
      row.exporter_delta_aed<0?t('The proposed terms reduce your margin','الشروط المقترحة تخفّض هامشك'):
      row.importer_delta_aed<0?t('The buyer pays more','تزداد التكلفة على المشتري'):
      row.exporter_delta_aed===0?t('Your margin stays the same','يبقى هامشك كما هو'):
      row.viable?t('Both sides meet the agreed limits','تتحقق حدود الطرفين'):t('A commercial limit needs attention','يلزم مراجعة أحد الحدود التجارية'):
      t('More evidence is needed','نحتاج إلى مزيد من الأدلة')
    const riskText=d.responsibility.risk_point?risk[d.responsibility.risk_point]:'—'
    const selection=panel('pricing',t('Price and allocation','السعر وتوزيع المنفعة'),`
      <p class="muted">${t('One comparable shipment. All monetary values are AED unless another currency is selected. Negative changes reduce the price or margin.','شحنة مماثلة واحدة. القيم بالدرهم ما لم تختر عملة أخرى. يشير التغيّر السالب إلى انخفاض السعر أو الهامش.')}</p>
      <div class="ob-fields">
        ${field('price_aed',t('Original invoice total','سعر الفاتورة الأصلية'),q.price_aed,{min:0.01})}
        ${field('floor_aed',t('Minimum buyer saving','أدنى وفر للمشتري'),q.floor_aed,{required:true})}
        ${field('minimum_margin_aed',t('Minimum margin change','أدنى تغير للهامش'),q.minimum_margin_aed,{min:-1e13,required:true})}
        ${field('share_pct',t('Your share of joint benefit %','نصيبك من المنفعة المشتركة %'),q.share_pct,{max:100,required:true,step:0.0001})}
        ${field('price_change_aed',t('Negotiated price change','تعديل السعر المتفق عليه'),q.price_change_aed,{min:-1e13,required:true})}
        ${field('shipments',t('Shipments per year','الشحنات سنويًا'),q.shipments,{min:1,max:100000,integer:true,required:true})}
        ${field('discount_pct',t('Discount on original price %','خصم على السعر الأصلي %'),q.discount_pct,{max:99.9999,step:0.0001,required:true})}
        ${field('discount_from',t('Discount from shipment count','حد الشحنات السنوي للخصم'),q.discount_from,{integer:true,min:1,max:100000,required:true})}
      </div>
      <small>${t('A volume discount applies to every shipment if annual frequency reaches the threshold. Cost recovery assigns all remaining net benefit to the buyer.','يسري خصم الكمية على كل شحنة عند بلوغ الحد السنوي. استرداد التكلفة يمرّر للمشتري كل صافي المنفعة المتبقي.')}</small>`,true)
    const valuation=panel('valuation',t('Customs value and taxes','القيمة الجمركية والضرائب'),`
      <p class="muted">${t('Enter the destination value inclusive of original dutiable costs. It can differ from FOB. A reviewed reference records your own check.','أدخل قيمة الوجهة شاملة تكاليف الأساس الخاضعة للرسم. قد تختلف عن FOB. مرجع المراجعة يوثّق فحصك أنت.')}</p>
      <div class="ob-fields">
        ${field('customs_aed',t('Original customs value','القيمة الجمركية الأصلية'),q.customs_aed,{min:0.01})}
        ${select('basis',t('Basis','الأساس'),q.basis,[['assumed',t('Explicit assumption','افتراض صريح')],['reviewed',t('Checked against a document','مُراجع مقابل مستند')],['unsupported',t('Specialist review','مراجعة متخصصة')]])}
        ${field('valuation_reference',d.partner_valuation?t('Private basis or evidence reference','الافتراض أو مرجع الإثبات الخاص'):t('Private evidence reference','مرجع الإثبات الخاص'),q.valuation_reference,{type:'text'})}
        ${d.partner_valuation?select('value_link',t('Revised customs value','القيمة الجمركية المعدّلة'),q.value_link,[
          ['',t('Choose…','اختر…')],
          ['net_export',t('Follow net export price plus adjustments','اتّبع صافي سعر التصدير مع التعديلات')],
          ['independent',t('Original value plus adjustments only','القيمة الأصلية مع التعديلات فقط')]
        ]):''}
        ${field('adjustments_aed',d.partner_valuation?t('Change in dutiable additions · AED','التغيّر في الإضافات الخاضعة للرسم · درهم'):t('Change in assists or other additions','تغيّر المساهمات أو الإضافات'),q.adjustments_aed,{min:-1e13,required:true})}
        ${d.partner_valuation?select('tax_basis',t('Assumed import tax base','وعاء ضريبة الاستيراد المفترض'),q.tax_basis,[
          ['',t('Choose…','اختر…')],['excluded',t('Exclude import tax','استبعاد ضريبة الاستيراد')],
          ['value_duty',t('Customs value + duty + additions','القيمة الجمركية والرسم والإضافات')]
        ]):field('surcharge_pct',t('Assumed surcharge on basic duty %','رسم إضافي مفترض على الرسم الأساسي %'),q.surcharge_pct,{max:100,step:0.0001,required:true,
          hint:t('Confirm exemptions and the applicable duty base.','تحقق من الإعفاءات وأساس الرسم المطبق.')})}
        ${d.partner_valuation?field('tax_extra_before_aed',t('Original tax base additions · AED','إضافات وعاء الضريبة الأصلية · درهم'),q.tax_extra_before_aed,{required:true})+
           field('tax_extra_after_aed',t('Revised tax base additions · AED','إضافات وعاء الضريبة المعدّلة · درهم'),q.tax_extra_after_aed,{required:true}):''}
        ${field('import_tax_pct',t('Import tax %','ضريبة الاستيراد %'),q.import_tax_pct,{max:100,step:0.0001,placeholder:t('Excluded if blank','مستبعدة عند تركه فارغًا')})}
        ${field('recoverable_pct',t('Recoverable share of tax %','نسبة الضريبة القابلة للاسترداد %'),q.recoverable_pct,{max:100,step:0.0001})}
      </div>
      <small>${d.partner_valuation?t('Net export price excludes onward seller costs and import charges. Record any change in dutiable freight, insurance or assists once, in adjustments. A tax addition affects only the tax base. Leave tax rates blank and additions at zero when excluded.','يستبعد صافي سعر التصدير تكاليف البائع اللاحقة ورسوم الاستيراد. سجّل أي تغيّر في الشحن أو التأمين أو المساهمات الخاضعة للرسم مرة واحدة ضمن التعديلات. تؤثر الإضافة الضريبية في الوعاء الضريبي فقط. عند الاستبعاد اترك النسب فارغة والإضافات صفرًا.'):t('Price changes flow through to customs value. Seller-billed onward costs are stripped. India adds changes in import transport and insurance. Australia includes these in the GST base. Enter other changes once only.','يؤثر تغيّر السعر في القيمة الجمركية. تُطرح تكاليف النقل اللاحق المسعّرة ضمن الفاتورة. تضيف الهند تغيّر النقل والتأمين، وتدخلهما أستراليا في أساس الضريبة. أدخل أي تغيّر آخر مرة واحدة.')}</small>`,!q.customs_aed||!q.basis||d.partner_valuation&&(!q.value_link||!q.tax_basis||!q.valuation_reference))
    const freight=panel('terms',t('Delivery terms and charges','شروط التسليم والمصاريف'),`
      <div class="ob-fields">
        ${select('incoterm',t('Trade term for both prices','شرط التسليم للسعرين'),q.incoterm,[['',t('Choose…','اختر…')],...d.incoterms.map(x=>[x,x])])}
        ${field('place',t('Named place or port · shown to buyer','المكان أو الميناء · يظهر للمشتري'),q.place,{type:'text',limit:90})}
        ${select('insurance_by',t('Insurance arrangement','ترتيب التأمين'),q.insurance_by,[['default',t('By term and assumed risk','وفق الشرط والمخاطر')],['buyer',payer('buyer')],['seller',payer('seller')]])}
      </div>
      ${check('unloading_by_carrier',t('Seller’s carriage contract includes unloading','يشمل عقد نقل البائع التفريغ'),q.unloading_by_carrier)}
      <p>${t('Risk passes','تنتقل المخاطر')} · ${e(riskText)} ${d.responsibility.marine_only?' · '+t('Water transport only','نقل مائي فقط'):''}</p>
      <small>${t('List each cost once even when embedded in the quoted price. Optional insurance follows the assumed risk holder unless changed. Set zero only where absent or deliberately excluded.','اذكر كل تكلفة مرة واحدة حتى لو شملها السعر. يتحمل التأمين الاختياري من يتحمل المخاطر ما لم تغيّر ذلك. الصفر يعني غياب التكلفة أو استبعادها عمدًا.')}</small>
      <div class="ob-charge"><div></div><b>${t('Original','الأصلي')}</b><b>${t('Proposed','المقترح')}</b></div>
      ${Object.keys(q.before).map(name=>`<div class="ob-charge"><span>${names[name]}<small>${payer(d.responsibility[name])}</small></span>${['before','after'].map(k=>field(k+'.'+name,'',q[k][name],{required:true,extra:'aria-label="'+e(names[name]+' · '+(k==='before'?t('Original','الأصلي'):t('Proposed','المقترح')))+'"'})).join('')}</div>`).join('')}
      <p>${t('Import duty and tax','الرسوم والضرائب عند الاستيراد')} · <strong>${payer(d.responsibility.duty)}</strong></p>
      ${button('match',t('Copy original charges to proposal','نسخ المصاريف الأصلية إلى المقترح'))}
      <small>${t('Recalculate to update the responsibility profile. Confirm transport mode, local clearance and contract variations.','أعد الاحتساب لتحديث المسؤوليات. تحقّق من وسيلة النقل والتخليص المحلي والتعديلات التعاقدية.')}</small>`)
    const source=panel('source',d.current_materials?t('Current materials and other costs','المواد الحالية والتكاليف الأخرى'):t('Supplier and production costs','تكاليف المورد والإنتاج'),`
      ${d.current_materials?`<p class="muted">${t('The bill stays the same. Enter only additional costs of using the preference.','قائمة المواد ثابتة. أدخل التكاليف الإضافية للاستفادة من المعاملة التفضيلية فقط.')}</p>`:d.offer?`<p class="muted">${t('This comparison follows the current supplier round. Review offers and included charges in Negotiations.','تتبع المقارنة جولة الموردين الحالية. راجع العروض والتكاليف المشمولة في المفاوضات.')}</p>`:
        select('source',t('Compare the existing bill against','مقارنة قائمة المواد الحالية مع'),q.source,
         [['auto',t('Reviewed offer first, then the leading scenario','العرض المراجع ثم السيناريو الأول')],...d.choices.map(x=>[x.key,[labels[x.basis],x.line_ids.join(' + '),n(x.extra_aed)+' '+t('AED change','درهم تغير')].filter(Boolean).join(' · ')])])}
      ${p&&!d.current_materials?`<p class="ob-inset">${e(p.descriptions.join(' + ')||labels.current)} · <bdi>${e(p.countries.join(' + '))}</bdi><br>
      ${t('Prior cost','التكلفة السابقة')} ${m(p.old_aed)} · ${t('Delivered total','إجمالي التوريد')} ${m(p.delivered_aed)} · ${t('Included once','مبلغ لمرة واحدة')} ${m(p.one_off_aed)}</p>`:''}
      ${d.offer||d.current_materials?'':`<p class="muted">${t('Override only a single complete line. Leave blank to follow the case. Quote total includes all delivery and supplier setup charges. Identify any non-recurring amount in AED.','غيّر سعر بند كامل واحد فقط. اتركه فارغًا لاعتماد بيانات الشحنة. يشمل العرض التسليم وتجهيز المورد. حدّد المبلغ غير المتكرر بالدرهم.')}</p>
      <div class="ob-fields">
        ${field('replacement_total',t('New total in quote currency','الإجمالي الجديد بعملة العرض'),q.replacement_total,{min:0.01})}
        ${select('currency',t('Quote currency','عملة العرض'),q.currency,d.currencies.map(x=>[x,x]))}
        ${field('fx_to_aed',t('AED per currency unit','درهم لكل وحدة من العملة'),q.fx_to_aed,{min:'0.000000001',max:100000,step:'any',required:true})}
        ${field('supplier_once_aed',t('One-off included above · AED','غير متكرر ضمن العرض · درهم'),q.supplier_once_aed,{required:true})}
      </div>`}
      ${d.current_materials?'':`<h3>${t('Additional costs outside that quote','تكاليف إضافية خارج عرض المورد')}</h3>`}
      <div class="ob-fields">
        ${field('manufacturing_aed',t('Manufacturing per shipment','تصنيع لكل شحنة'),q.manufacturing_aed,{required:true})}
        ${field('certification_aed',t('Documents and certificates','مستندات وشهادات'),q.certification_aed,{required:true})}
        ${field('seller_risk_aed',t('Exporter contingency','احتياطي مخاطر المصدّر'),q.seller_risk_aed,{required:true})}
        ${field('buyer_extra_aed',t('Other buyer costs','تكاليف المشتري الأخرى'),q.buyer_extra_aed,{required:true})}
        ${field('tooling_aed',t('Tooling · once','أدوات · مرة واحدة'),q.tooling_aed,{required:true})}
        ${field('setup_aed',t('Setup · once','تجهيز · مرة واحدة'),q.setup_aed,{required:true})}
      </div>
      <small>${t('Other new costs recur per shipment. They do not automatically count towards originating value. If a buyer provides tooling, check the valuation adjustment.','تتكرر بقية التكاليف لكل شحنة ولا تُحتسب تلقائيًا ضمن قيمة المنشأ. إن وفّر المشتري أدوات، تحقّق من تعديل التقييم.')}</small>`)
    const finance=panel('finance',t('Payment and financing','السداد والتمويل'),`
      <div class="ob-fields">
        ${field('seller_apr_pct',t('Exporter annual financing %','تمويل المصدّر السنوي %'),q.seller_apr_pct,{max:100,step:0.0001,required:true})}
        ${field('days_before',t('Original days to payment','مدة السداد الأصلية بالأيام'),q.days_before,{max:365,integer:true,required:true})}
        ${field('days_after',t('Proposed days to payment','مدة السداد المقترحة بالأيام'),q.days_after,{max:365,integer:true,required:true})}
      </div>
      <small>${t('The exporter finances the full invoice at a simple annual rate over the stated days, using a 365-day year.','يموّل المصدّر كامل الفاتورة بفائدة سنوية بسيطة للمدة المحدّدة على أساس 365 يومًا.')}</small>`)
    const strategies=Object.keys(d.strategies).length?Object.keys(d.strategies):['hold','recover','share','protect','volume','negotiated']
    const choices=strategies.map(key=>{
      const test=d.strategies[key]
      const info=test?.available?messages(test.issues):test?messages(test.issues):''
      return `<label class="ob-strategy"><span><input type="radio" name="strategy" value="${key}" ${q.strategy===key?'checked':''}>
        <span>${e(labels[key])}${info?`<small>${info}</small>`:''}</span></span>
        ${[['price_aed',t('Price','السعر')],['exporter_delta_aed',t('You','لك')],['importer_delta_aed',t('Buyer','المشتري')]].map(([k,title])=>`<span class="${test?.[k]<0?'danger':''}"><small>${title}</small>${m(test?.[k],k!=='price_aed')}</span>`).join('')}</label>`
    }).join('')
    const bridge=enabled?panel('bridge',t('Reconcile both sides','مطابقة حساب الطرفين'),`
      <p class="muted">${t('Complete shipment in AED. Exporter figures are changes in contribution after the listed costs, before unlisted overheads and profit taxes.','الشحنة كاملة بالدرهم. تشير أرقام المصدّر إلى تغير المساهمة بعد التكاليف المدرجة وقبل التكاليف العامة غير المدرجة وضريبة الأرباح.')}</p>
      <div class="scrolltable"><table><thead><tr><th>${t('Basis','الأساس')}</th><th>${t('Original','الأصلي')}</th><th>${t('Proposed','المقترح')}</th></tr></thead><tbody>
      ${[
        ['price_aed',t('Invoice','الفاتورة')],['customs_aed',t('Customs value','القيمة الجمركية')],
        ['basic_pct',t('Basic rate','النسبة الأساسية')],['basic_aed',t('Basic duty','الرسم الأساسي')],
        ['surcharge_aed',t('Assumed surcharge','رسم إضافي مفترض')],['duty_aed',t('Modelled duty','الرسم التقديري')],
        ['tax_base_aed',t('Import tax base','وعاء ضريبة الاستيراد')],['tax_aed',t('Import tax','ضريبة الاستيراد')],
        ['recoverable_aed',t('Recoverable tax','الضريبة القابلة للاسترداد')],['net_tax_aed',t('Net tax cost','تكلفة الضريبة الصافية')],
        ['finance_aed',t('Receivables cost','تكلفة الذمم المدينة')],['seller_route_aed',t('Seller logistics','نقل البائع')],
        ['seller_extra_aed',t('New exporter costs','تكاليف المصدّر الجديدة')],['buyer_route_aed',t('Buyer logistics','نقل المشتري')],
        ['buyer_extra_aed',t('Other buyer costs','تكاليف المشتري الأخرى')],['buyer_cash_aed',t('Buyer outlay before credit','دفعة المشتري قبل الاسترداد')],
        ['buyer_landed_aed',t('Buyer landed cost','تكلفة المشتري عند الوصول')]
      ].map(([key,label])=>`<tr><th scope="row">${e(label)}</th>${['before','after'].map(side=>`<td>${key==='basic_pct'?pct(row[side][key],4):m(row[side][key])}</td>`).join('')}</tr>`).join('')}
      </tbody></table></div>
      <dl class="ob-pairs">
        ${value(t('Duty difference on revised value alone','فرق الرسم على القيمة المعدلة وحدها'),m(row.same_value_relief_aed))}
        ${value(t('Duty difference after repricing','فرق الرسم بعد إعادة التسعير'),m(row.gross_aed))}
        ${value(t('Change in exporter spending','تغيّر إنفاق المصدّر'),m(row.seller_cost_change_aed,true))}
        ${value(t('Change in buyer costs outside invoice','تغيّر تكاليف المشتري خارج الفاتورة'),m(row.buyer_cost_change_aed,true))}
        ${value(t('First shipment only','الشحنة الأولى فقط'),m(row.one_off_aed))}
        ${value(t('Your annual margin change','تغيّر هامشك السنوي'),m(row.annual_exporter_aed,true))}
        ${value(t('Annual buyer saving','وفر المشتري السنوي'),m(row.annual_importer_aed,true))}
        ${value(t('Annual joint benefit','المنفعة المشتركة سنويًا'),m(row.annual_combined_aed,true))}
      </dl>
      <p class="muted">${t('The price change transfers value between the parties. It cancels in their combined benefit. Only the resulting duty, tax and cost changes remain.','ينقل تعديل السعر القيمة بين الطرفين ويتلاشى أثر التحويل عند جمع المنفعتين. يتبقى تغير الرسوم والضرائب والتكاليف.')}</p>
      <p class="muted">${e(labels.annual_run_rate)}</p>`):''
    const sensitivity=Object.keys(d.sensitivity).length?panel('sensitivity',t('Test adverse changes','اختبار تغيرات سلبية'),`
      <p class="muted">${t('One change at a time, keeping the chosen price unless the discount lapses.','تغيير واحد في كل مرة مع تثبيت السعر ما لم يسقط الخصم.')}</p>
      <div class="scrolltable"><table><thead><tr><th>${t('Change','التغيّر')}</th><th>${t('You','لك')}</th><th>${t('Buyer','المشتري')}</th><th>${t('Your year','سنويًا لك')}</th></tr></thead><tbody>
      ${Object.entries(d.sensitivity).map(([key,test])=>`<tr><th scope="row">${key==='volume'?labels.fewer:labels[key]}</th>${test.available?
         ['exporter_delta_aed','importer_delta_aed','annual_exporter_aed'].map(k=>`<td>${m(test[k],true)}</td>`).join(''):`<td colspan="3">${messages(test.issues)}</td>`}</tr>`).join('')}
      </tbody></table></div>`):''
    const comparison=enabled?row.origin:row?.origin
    const proof=panel('proof',t('Origin, valuation and evidence','المنشأ والتقييم والأدلة'),`
      <h3><bdi>${e(ruleText(d.screen.rule))}</bdi></h3>
      <dl class="ob-pairs">
       ${value(t('Original FOB','قيمة FOB الأصلية'),m(d.fob_aed))}
       ${value(t('Repriced FOB','قيمة FOB المعدلة'),m(row?.fob_aed))}
       ${value(t('Original ex-works','قيمة باب المصنع الأصلية'),m(d.exw_aed))}
       ${value(t('Repriced ex-works','قيمة باب المصنع المعدلة'),m(row?.exw_aed))}
       ${value(t('Original screen','الفحص الأصلي'),'<bdi>'+e(ruleText(d.screen.method))+'</bdi> '+pct(d.screen.rvc_pct,4))}
       ${value(t('Proposed screen','الفحص المقترح'),comparison?'<bdi>'+e(ruleText(comparison.method))+'</bdi> '+pct(comparison.rvc_pct,4):'—')}
       ${value(t('Required share','النسبة المطلوبة'),pct(comparison?.required_pct??d.screen.required_pct,4))}
       ${value(t('Tariff shift after change','تغيّر البند بعد التعديل'),comparison?comparison.ctc_passed?t('Passes','مستوفى'):t('Unresolved','غير محسوم'):'—')}
      </dl>
      <small>${t('Changes in net goods price move both origin bases equally. Manufacturing expenses are omitted from eligible value unless documented in the passport.','يتغيّر أساسا المنشأ بالمقدار نفسه عند تعديل صافي سعر السلعة. لا تضاف مصاريف التصنيع إلى القيمة المؤهلة دون توثيقها في الجواز.')}</small>
      ${sourceLinks(d.evidence)}
      <div class="ob-links">${[['icc','ICC · Incoterms® 2020'],['icc_delivery',t('Delivery and risk','التسليم والمخاطر')],['valuation',t('WTO valuation','تقييم منظمة التجارة العالمية')],...(d.corridor==='UAE-IN'?[['india',t('India valuation','تقييم الهند')],['india_tax','IGST']]:d.corridor==='UAE-AU'?[['australia',t('Australia valuation','تقييم أستراليا')],['australia_tax','GST']]:[])].map(([k,text])=>safeLink(d.references[k],text)).join('')}</div>
      <ul>${d.cautions.filter(key=>key!=='annual_run_rate').map(code=>`<li>${e(issue(code))}</li>`).join('')}</ul>
      <small><bdi>${e(d.model_id)}</bdi> · ${t('Reference','المرجع')} <code>${e(d.source_digest.slice(0,16))}</code></small>`)
    const holds=d.cautions.filter(k=>['unconfirmed','place','expired','insurance','paused','quote_window','special_levy','changed','historical_benchmark'].includes(k))
    const when=d.evidence.as_of?t('Import date ','تاريخ الاستيراد ')+d.evidence.as_of:d.day
    const facts=[d.hs?'HS '+d.hs:null,d.corridor,when,d.demo?t('Simulation','محاكاة'):t('Conditional','مشروط')].filter(Boolean)
    const fragment=document.createElement('div')
    fragment.className='ob-margin stack'
    fragment.innerHTML=`
      <div data-error class="warning" hidden tabindex="-1" role="alert"></div>
      <section class="card ob-head" tabindex="-1" data-heading>
        <div class="ob-line"><span class="eyebrow">${e(facts.join(' · '))}</span>
          <small data-mode>${temp?labels.preview:d.saved?t('Saved assumptions','افتراضات محفوظة'):t('Initial assumptions','افتراضات أولية')}</small></div>
        <h2>${summary}</h2>
        ${d.current_materials?`<p data-current-bill>${t('Current materials · No supplier change. Compare the same shipment with and without preference.','المواد الحالية · لا تغيير للمورّد. قارن الشحنة نفسها مع المعاملة التفضيلية وبدونها.')}</p>`:''}
        ${d.offer?`<div class="ob-inset" data-offer>
         ${d.offer.eligible?`<strong>${d.offer.selected?t('Selected for review','مختار للمراجعة'):labels.offer} · <bdi>${e(d.offer.names.join(' + '))}</bdi></strong>
         <p>${t('Delivered total','إجمالي التوريد')} ${m(d.offer.total_aed)} · ${n(d.offer.lead_time_days)} ${t('days','يوم')} · <bdi>${e(d.offer.line_id)}</bdi></p>`:''}
         <div class="ob-line"><small>${e(d.offer.reason==='expired'?labels.offer_expired:labels.offer_pending)}</small>${button('offers',t('Review offers','مراجعة العروض'))}</div>
         ${d.cautions.includes('override_ignored')?`<p class="warning">${e(labels.override_ignored)}</p>`:''}
        </div>`:''}
        <p class="muted"><bdi>${e(d.product)}</bdi> · ${e(labels[q.strategy])} · ${t('First shipment · AED','الشحنة الأولى · درهم')}</p>
        ${dutyBasis(d.evidence.national)}
        ${enabled?`<div class="ob-returns">
          ${moneyBlock(t('Your margin change','تغيّر هامشك'),row.exporter_delta_aed,t('Price change less your extra costs','فرق السعر ناقص تكاليفك الإضافية'))}
          ${moneyBlock(t('Buyer saving','وفر المشتري'),row.importer_delta_aed,t('Change in landed cost','التغيّر في تكلفة الوصول'))}
          ${moneyBlock(t('Combined benefit','المنفعة المشتركة'),row.combined_delta_aed,t('Both sides, counted once','مجموع الطرفين دون تكرار'))}
         </div><div class="ob-line ob-caption"><span>${t('Potential duty difference','فرق الرسوم المحتمل')} <b>${m(row.gross_aed)}</b></span>${d.current_materials?'':`<span>${t('Supplier cost change','تغيّر تكلفة المورد')} <b>${m(row.supplier_extra_aed,true)}</b></span>`}</div>
         ${row.issues.length?`<p class="warning">${messages(row.issues)}</p>`:''}`:
          `${d.sourcing_note?`<p class="ob-inset" data-source-trial>${e(t(...d.sourcing_note))}</p>`:''}
           <p class="warning">${d.valuation_hold?e(t(...d.valuation_hold)):messages([...d.issues,...(row?.issues||[])])}</p>
           <p><bdi>${e(d.screen.headline)}</bdi></p>
           <ul>${[...d.screen.issues,...(row?.origin?.issues||[])].map(x=>`<li><bdi>${e(x)}</bdi></li>`).join('')}</ul>
           <div class="actions">${button('case',t('Review shipment','مراجعة الشحنة'))}</div>`}
        <p class="muted ob-caption">${messages(d.cautions.filter(k=>['basis_assumed','valuation_scenario','tax_omitted','origin_assumed','schedule_only','historical_benchmark','ddp','term_change','special_levy','changed','source_replaced'].includes(k)))}</p>
        <p class="warning" data-dirty hidden>${t('Unsaved changes. Recalculate before using the figures.','تغييرات غير محفوظة. أعد الاحتساب قبل استخدام الأرقام.')}</p>
      </section>
      <form data-model class="stack">
       <section class="card">
        <div class="ob-line"><h2>${t('Compare selling prices','مقارنة أسعار البيع')}</h2><small>${t('AED per shipment','درهم للشحنة')}</small></div>
        <fieldset class="ob-price-list"><legend>${t('Choose a strategy','اختر استراتيجية')}</legend>
         <div class="ob-price-cols"><b>${t('Strategy','الاستراتيجية')}</b><b>${t('Invoice','الفاتورة')}</b><b>${t('Your change','تغيّر هامشك')}</b><b>${t('Buyer saving','وفر المشتري')}</b></div>
         ${choices}
        </fieldset>
        <dl class="ob-pairs">
         ${value(t('Price to preserve your margin','سعر الحفاظ على هامشك'),m(limits.break_even_price_aed))}
         ${value(t('Price at the buyer floor','السعر عند حدّ وفر المشتري'),m(limits.buyer_ceiling_price_aed))}
         ${ceiled?value(t('Letter of credit ceiling','سقف الاعتماد المستندي'),m(limits.credit_ceiling_aed))+value(t('Price within both ceilings','السعر ضمن السقفين'),m(limits.under_credit?.available?limits.under_credit.price_aed:null)):''}
         ${limits.max_extra_aed!=null?value(t('Authorised supplier premium','الزيادة المصرّح بها للمورد'),m(limits.max_extra_aed)):''}
         ${limits.min_exporter_delta_aed!=null?value(t('Mandate minimum margin change','أدنى تغيّر للهامش في التفويض'),m(limits.min_exporter_delta_aed)):''}
         ${limits.min_combined_aed>0?value(t('Mandate minimum combined benefit','أدنى منفعة مشتركة في التفويض'),m(limits.min_combined_aed)):''}
         ${p?.line_ids?.length?value(t('Maximum supplier premium within limits','أقصى زيادة للمورد ضمن القيود'),m(limits.maximum_supplier_premium_aed)):''}
         ${ceiled&&p?.line_ids?.length?value(t('Premium if credit is amended','الزيادة عند تعديل الاعتماد'),m(limits.without_credit_premium_aed)):''}
        </dl>
        <small>${t('These limits use the first shipment, including one-off costs. A dash means the amount cannot be substantiated. A proposed price must still pass origin, evidence and financing checks.','تُحتسب الحدود للشحنة الأولى مع المصروفات غير المتكررة. الشرطة تعني تعذّر إثبات القيمة. يبقى السعر رهن فحوص المنشأ والأدلة والتمويل.')}</small>
       </section>
       <section class="card ob-settings">
        <h2>${t('Transaction assumptions','افتراضات الصفقة')}</h2>
        ${selection}${source}${valuation}${freight}${finance}
        ${panel('review',t('Buyer proposal details','تفاصيل مقترح المشتري'),`
          <div class="ob-fields">${field('valid_until',t('Valid through','صالح حتى'),q.valid_until,{type:'date'})}</div>
          ${check('assumptions_confirmed',t('I have checked the amounts, trade term, omissions and one-off charges for this comparison.','راجعت القيم وشرط التسليم والبنود المستبعدة والتكاليف غير المتكررة لهذه المقارنة.'),q.assumptions_confirmed)}
          <p class="muted">${t('This records your review of the scenario only. Approval of the buyer text is separate.','هذا يوثّق مراجعة السيناريو فقط. اعتماد نص المشتري منفصل.')}</p>`)}
        <div class="actions">${trigger('preview',t('Recalculate','إعادة الاحتساب'),true)}${trigger('save',t('Save terms','حفظ الشروط'))}
         <small data-save-note>${t('Saving replaces this comparison and cancels prior buyer approval.','يستبدل الحفظ المقارنة ويلغي أي اعتماد سابق للمشتري.')}</small>
        </div>
       </section>
      </form>
      <section class="card ob-evidence">
       <h2>${t('How the figures reconcile','طريقة مطابقة الأرقام')}</h2>
       ${bridge}${sensitivity}${proof}
      </section>
      ${d.buyer?`<section class="card ob-buyer" data-buyer>
       <div class="ob-line"><h2>${t('Buyer proposal','مقترح المشتري')}</h2><span class="eyebrow">${e(labels[d.approval])}</span></div>
       <p class="muted">${t('Review both versions. These contain only the offer and buyer-side calculation. Any download is a local copy. Nothing is sent.','راجع النسختين. تتضمنان العرض وحساب المشتري فقط. التنزيل نسخة محلية ولا تُرسل أي رسالة.')}</p>
       ${panel('buyer-en','English',`<div class="ob-letter" lang="en" dir="ltr">${e(d.buyer.en)}</div>`)}
       ${panel('buyer-ar','العربية',`<div class="ob-letter" lang="ar" dir="rtl">${e(d.buyer.ar)}</div>`)}
       ${d.approved?`<div class="actions">${button('download',t('Download bilingual proposal','تنزيل المقترح باللغتين'),true)}
        ${button('text',t('Plain text','نص عادي'))}${button('revoke',t('Revoke approval','إلغاء الاعتماد'))}</div>`:
         d.saved&&d.can_approve?`
          ${check('ack',t('I approve this exact bilingual, nonbinding proposal for local download.','أعتمد هذه الصيغة الثنائية غير الملزمة للتنزيل المحلي.'),false)}
          <div class="actions">${button('approve',t('Approve buyer text','اعتماد نص المشتري'),true,'disabled')}</div>`:
         `<p class="warning">${messages([...row.issues,...holds])} ${t('Save reviewed terms before approving a buyer copy.','احفظ الشروط بعد مراجعتها قبل اعتماد نسخة المشتري.')}</p>
          <div class="actions">${button('prepare',t('Review proposal inputs','مراجعة بيانات المقترح'))}</div>`}
       ${d.approval==='stale'?`<div class="actions">${button('revoke',t('Revoke earlier approval','إلغاء الاعتماد السابق'))}</div>`:''}
      </section>`:''}`
    retainPanels(previous,fragment)
    el.replaceChildren(fragment)
    const form=fragment.querySelector('form[data-model]')
    const run=interaction(ctx,fragment)
    const get=id=>fragment.querySelector('[data-do="'+id+'"]')
    const modified=()=>{
      fragment.querySelector('[data-dirty]').hidden=false
      fragment.querySelector('[data-mode]').textContent=t('Inputs edited · Figures unchanged','عُدلت المدخلات · الأرقام لم تتغير')
      const draft=fragment.querySelector('[data-buyer]')
      if(draft)draft.hidden=true
    }
    form.addEventListener('input',event=>{
      modified()
      if(event.target.name!=='assumptions_confirmed')form.elements.assumptions_confirmed.checked=false
    })
    function inputs(){
      const terms=formValues(form)
      if(!terms)return null
      for(const side of ['before','after']){
        terms[side]={}
        for(const name of Object.keys(q.before)){
          terms[side][name]=terms[side+'.'+name]
          delete terms[side+'.'+name]
        }
      }
      if(!terms.incoterm)terms.incoterm=null
      if(d.partner_valuation){
        if(!terms.value_link)terms.value_link=null
        if(!terms.tax_basis)terms.tax_basis=null
      }
      return terms
    }
    form.addEventListener('submit',event=>{
      event.preventDefault()
      const target=event.submitter||get('preview')
      const action=target.dataset.do
      const payload={token:d.token,terms:inputs()}
      if(!payload.terms)return
      run(target,async()=>{
        const next=await ctx.act(action,payload)
        if(next.replayed) return
        if(action==='save'){
          await ctx.refresh()
          ctx.notice(next.invoice_withdrawn?t('Terms saved. The invoice price or term changed. Reconcile the updated evidence before signing.',
            'حُفظت الشروط. تغيّر سعر الفاتورة أو شرط التسليم. طابق الأدلة المحدّثة قبل التوقيع.'):
            t('Terms saved. Buyer approval is separate.','حُفظت الشروط. اعتماد المشتري منفصل.'))
        } else draw(next)
        document.querySelector('[data-section="margin"] [data-heading]')?.focus()
      })
    })
    form.addEventListener('change',event=>{
      if(event.target.name==='strategy')form.requestSubmit(get('preview'))
      if(event.target.name==='currency'){
        const fx=form.elements.fx_to_aed
        setNumber(fx,event.target.value==='AED'?'1':'')
      }
      if(event.target.name==='incoterm'){
        const term=event.target.value
        const anchor=term==='FOB'?d.fob_aed:term==='EXW'?d.exw_aed:null
        setNumber(form.elements.price_aed,anchor==null?'':Math.round(anchor*100)/100)
      }
    })
    get('match').onclick=()=>{
      for(const key of Object.keys(q.before)){
        setNumber(form.elements['after.'+key],form.elements['before.'+key].value)
      }
      form.elements.assumptions_confirmed.checked=false
      modified()
    }
    invoiceRegion(ctx,fragment,d,doc=>{
      form.elements.incoterm.value=doc.term
      setNumber(form.elements.price_aed,doc.invoice_aed)
      setNumber(form.elements.price_change_aed,0)
      form.querySelector('[name=strategy][value=hold]').checked=true
      form.elements.assumptions_confirmed.checked=false
      modified()
      fragment.querySelector('[data-panel="pricing"]').open=true
      fragment.querySelector('[data-panel="terms"]').open=true
      form.elements.price_aed.focus()
      ctx.notice(t('Only the draft changed. Recheck the customs value, delivery point and actual charges.',
        'تغيّرت المسودة فقط. راجع القيمة الجمركية ومكان التسليم والمصاريف الفعلية.'))
    })
    if(get('case'))get('case').onclick=()=>ctx.go('desk')
    if(get('offers'))get('offers').onclick=()=>ctx.go('negotiate')
    if(get('prepare'))get('prepare').onclick=()=>{
      for(const panel of fragment.querySelectorAll('[data-panel="terms"],[data-panel="review"]'))panel.open=true
      const focus=!q.place?form.elements.place:form.elements.assumptions_confirmed
      focus.focus()
    }
    if(get('approve')){
      const ack=fragment.querySelector('input[name=ack]')
      ack.onchange=()=>{get('approve').disabled=!ack.checked}
    }
    for(const action of ['approve','revoke','download','text']){
      const target=get(action)
      if(!target)continue
      target.onclick=()=>run(target,async()=>{
        const payload={token:d.token,digest:d.source_digest}
        if(action==='approve')payload.acknowledge=fragment.querySelector('input[name=ack]').checked
        const answer=await ctx.act(action==='text'?'download':action,payload)
        if(answer.replayed)return
        if(answer.buyer){
          const doc=answer.buyer
          if(action==='text')downloadLocal(doc.en+'\n\n————————————\n\n'+doc.ar,'text/plain','OriginBridge-proposal.txt')
          else downloadLocal(draftHtml(ctx,doc),'text/html','OriginBridge-proposal.html')
        }else{
          await ctx.refresh()
          ctx.notice(action==='approve'?labels.approved:labels.revoked)
          document.querySelector('[data-section="margin"] [data-buyer]')?.scrollIntoView({block:'center'})
        }
      })
    }
  }
  draw(ctx.data)
}
