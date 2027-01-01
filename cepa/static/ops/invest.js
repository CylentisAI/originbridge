import {controls,formValues,interaction,retainPanels,setNumber} from './commerceUI.js'
import {destination} from '../destinations.js'
import {ruleText} from '../rule-text.js'

function translations(t) {
  return {
    existing_local:t('Existing local supplier','مورد محلي حالي'),new_local:t('New local supplier','مورد محلي جديد'),
    in_house:t('In-house manufacturing','تصنيع داخلي'),contract:t('Contract manufacturing','تصنيع تعاقدي'),
    shared:t('Shared investment','استثمار مشترك'),redesign:t('Product redesign','إعادة تصميم المنتج'),
    substitution:t('Material substitution','استبدال مادة'),international:t('International sourcing','توريد دولي'),
    budget:t('Capital budget','الميزانية الرأسمالية'),frequency:t('Shipments −25%','الشحنات −25%'),
    materials:t('New unit prices +10%','أسعار الوحدة الجديدة +10%'),capacity:t('Capacity −25%','الطاقة −25%'),
    discount:t('Cost of capital +3 points','تكلفة رأس المال +3 نقاط'),payback:t('Payback limit','مهلة الاسترداد'),
    risk:t('Risk limit','حدّ المخاطر'),no_capture:t('Pass relief to buyers','تمرير الإعفاء للمشترين'),
    no_preference:t('No preferential advantage','دون ميزة تفضيلية'),
    demo_cell:t('Dubai bottle cell','خط عبوات دبي'),demo_contract:t('Contract moulding','التصنيع التعاقدي'),
    demo_pool:t('Shared PET line','خط العبوات المشترك'),demo_local:t('New bottle supplier','مورد عبوات محلي'),
    demo_carton:t('Carton cutting press','مكبس الكرتون'),demo_print:t('Local carton contract','عقد كرتون محلي'),
    capex_aed:t('Upfront investment','الاستثمار الأولي'),fixed_aed:t('Annual fixed costs','التكاليف الثابتة سنويًا'),
    unit_cost_aed:t('Delivered cost per unit','تكلفة الوحدة المُسلّمة'),lead_months:t('Months to commission','أشهر قبل التشغيل'),
    hours_per_unit:t('Site hours per unit','ساعات الموقع للوحدة'),country:t('Origin · ISO-2','بلد المنشأ · ISO-2'),
    supplier:t('Supplier or operator','المورد أو المشغّل'),origin:t('Origin evidence','دليل المنشأ'),
    quantity:t('Units per shipment','وحدات لكل شحنة'),link:t('Matching component','مكوّن مطابق'),
    budget_aed:t('Budget · AED','الميزانية · درهم'),horizon_years:t('Years to model','عدد السنوات'),
    rate_pct:t('Annual cost of capital %','تكلفة رأس المال السنوية %'),max_risk:t('Maximum risk · 1–5','أقصى مخاطر · 1–5'),
    each:t('Each','قطعة'),kg:t('Kilograms','كيلوغرام'),m:t('Metres','متر'),litre:t('Litres','لتر'),
    tonne:t('Tonnes','طن'),m2:t('Square metres','متر مربع'),set:t('Sets','مجموعة'),lot:t('Lots','دفعة'),
    substantial_manufacturing:t('Substantial manufacturing','تصنيع جوهري'),
    chemical_formulation_blending:t('Chemical formulation','تركيب كيميائي'),
    machining_assembly_testing:t('Machining, assembly and testing','تشغيل وتجميع واختبار'),
    extrusion_fabrication:t('Extrusion and fabrication','بثق وتصنيع'),
    roasting_conching_processing:t('Roasting and processing','تحميص ومعالجة'),
    unconfirmed:t('Unconfirmed','غير مؤكّد'),
    simple_repackaging_labeling:t('Repacking or labelling','إعادة تعبئة أو وسم'),
    simple_dilution_mixing:t('Simple dilution or mixing','تخفيف أو خلط بسيط'),
    simple_sorting_washing:t('Sorting or washing','فرز أو غسل'),
    simple_preservation_freezing_drying:t('Preserving or drying','حفظ أو تجفيف'),
    simple_assembly_disassembly:t('Simple assembly','تجميع بسيط'),
    simple_cutting_slicing_peeling:t('Simple cutting','تقطيع بسيط'),
    simple_painting_polishing_ironing:t('Simple finishing','تشطيب بسيط'),
    simple_slaughter_of_animals:t('Slaughter only','ذبح فقط'),
    simple_combining_sets:t('Combining sets','تجميع أطقم')
  }
}

function constraints(t) {
  return {
    budget:t('Over capital budget','تجاوز الميزانية الرأسمالية'),risk:t('Risk exceeds limit','تجاوز حدّ المخاطر'),
    opex:t('Fixed costs exceed limit','تجاوز سقف التكاليف الثابتة'),capacity:t('Insufficient capacity','طاقة غير كافية'),
    hours:t('Insufficient site hours','ساعات العمل لا تكفي'),timeline:t('Starts outside horizon','بداية خارج المدة'),
    terms:t('New commercial terms required','يلزم تعديل الشروط التجارية'),valuation:t('Reconcile the invoice and customs value','طابق الفاتورة والقيمة الجمركية'),
    surcharge:t('Surcharge needs review','الرسم الإضافي قيد المراجعة'),price:t('Price outside supported range','السعر خارج النطاق'),
    surcharge_hold:t('Check the surcharge exemption. Enter zero to compare basic duty alone.',
      'تحقّق من الإعفاء من الرسم الإضافي. أدخل صفراً لمقارنة الرسم الأساسي وحده.'),
    process:t('Incompatible process choices','عمليات تصنيع غير متوافقة'),assessment:t('Evidence or rule unresolved','نقص الأدلة أو القواعد'),
    renewals:t('Renewal plan required','يلزم تخطيط التجديد'),loss_of_origin:t('Loses current eligibility','فقد الأهلية الحالية'),
    origin:t('Origin screen fails','عدم اجتياز فحص المنشأ'),
    schedule:t('An import period lacks a supported pair. Check a shorter horizon or compare production costs alone.','لا تتوفر مقارنة رسوم موثقة لفترة الاستيراد. جرّب مدة أقصر أو قارن تكاليف الإنتاج وحدها.'),
    factory_scope:t('Production only requires the current market, unchanged price and no buyer savings target.','تتطلب مقارنة الإنتاج وحده السوق الحالي والسعر نفسه ومن دون هدف لوفر المشتري.'),
    value_link:t('Specify the customs valuation assumption and its source for this destination.','حدد افتراض التقييم الجمركي ومصدره لهذه الوجهة.'),
    market_match:t('Confirm the national product description and material assumptions for this market.',
      'أكّد وصف البند الوطني وافتراضات المواد لهذا السوق.'),
    origin_reprice:t('Repriced origin hold','تعليق المنشأ بعد تعديل السعر'),buyer_floor:t('Buyer floor missed','عدم تحقيق وفر المشتري'),
    concentration:t('Concentration limit or unknown supplier','تجاوز حد التركز أو مورد غير معروف'),
    payback:t('Payback target missed','تجاوز مهلة الاسترداد'),nonpositive:t('No positive NPV','صافي قيمة حالية غير موجب')
  }
}

function profile(ctx,project,m){
  const {t}=ctx
  const series=[{x:0,y:-project.capital_aed},...project.cashflows.map(f=>({x:f.through,y:f.closing_aed}))]
  const top=Math.max(...series.map(v=>v.y),0),low=Math.min(0,...series.map(v=>v.y))
  const last=series.at(-1),span=top-low||1
  const x=v=>8+v/last.x*684
  const y=v=>9+(top-v)/span*126
  const prices=series.map(p=>x(p.x)+','+y(p.y)).join(' ')
  return `<figure class="ob-profile" dir="ltr">
      <figcaption dir="${t('ltr','rtl')}">${t('Cumulative cash flow before discounting','التدفق النقدي التراكمي قبل الخصم')} · ${t('AED','درهم')}</figcaption>
      <svg viewBox="0 0 700 145" role="img" aria-label="${t('Cumulative cash flow by month. Exact amounts are listed below.','التدفق النقدي التراكمي بالأشهر. القيم التفصيلية أدناه.')}">
       <line x1="8" x2="692" y1="${y(0)}" y2="${y(0)}" stroke="#719489" stroke-width="1.5" stroke-dasharray="5 6"/>
       <polyline points="${prices}" stroke="#066150" stroke-width="3.6" fill="none" stroke-linejoin="round"/>
       ${series.map(p=>`<circle cx="${x(p.x)}" cy="${y(p.y)}" r="4" fill="#066150"/>`).join('')}
      </svg>
      <div class="ob-line"><small>${t('Month 0','الشهر 0')} · ${m(-project.capital_aed)}</small><small>${t('Month','الشهر')} ${last.x} · ${m(last.y,true)}</small></div>
    </figure>`
}

export function render(ctx){
  const {esc:e,t,el}=ctx
  const {number:n,money:m,pct,field,select,check,disclosure:panel,dutyBasis,sourceLinks,safeLink}=controls(ctx)
  const words=translations(t), reasons=constraints(t)
  const empty=t('Current sourcing','التوريد الحالي')
  const button=(action,title,primary=false,more='')=>`<button data-inv="${action}" type="button" class="${primary?'primary':'secondary'}" ${more}>${e(title)}</button>`
  const choose=(id,title,primary=false)=>`<button class="${primary?'primary':'secondary'}" data-inv="${id}" type="submit">${e(title)}</button>`
  const detail=(label,content)=>`<div><dt>${e(label)}</dt><dd>${content}</dd></div>`
  const note=(title,amount,caption)=>`<div><span>${e(title)}</span><strong>${amount}</strong><small>${e(caption)}</small></div>`
  const idTitle=(i,title)=>t(title+' '+(i+1),title+' '+(i+1))
  const marketCard=(card,prefix,index)=>{
    if(!card)return ''
    const fields=card.materials||[]
    const fresh=card.classification_token
    return `<section class="ob-inset" data-market-card="${index}" tabindex="-1">
     <h3>${card.ready?t('Conditional market comparison','مقارنة مشروطة للأسواق'):t('Check this destination first','تحقّق من هذه الوجهة أولًا')}</h3>
     <p><bdi>${e(card.product)} · ${e(card.original)}</bdi><br>
      ${destination(card.market)} · <bdi>${e(card.code)}</bdi> · <bdi>${e(card.as_of)}</bdi>
      ${card.description?`<br><strong><bdi>${e(card.description)}</bdi></strong>`:''}</p>
     ${card.url?`<div class="ob-links">${safeLink(card.url,card.title||t('Read national description','اقرأ الوصف الوطني'))}</div>`:''}
     ${fresh?`<p>${t('Check the full item, use and exclusions in the source. Correct the code if it describes another product. A shared HS prefix is insufficient.',
        'راجع البند كاملًا والاستخدام والاستثناءات في المصدر. صحّح الرمز إذا كان يصف منتجًا آخر. تطابق بداية الرمز لا يكفي.')}</p>
       ${check(prefix+'market_classification',t('I checked that the new national line covers this product and use.',
         'تحقّقت من أن البند الوطني الجديد يشمل هذا المنتج واستخدامه.'),card.classification_checked)}
       ${fields.length?`<ul>${fields.map(row=>`<li><bdi>${e([row.line,row.sub,row.country,row.description].filter(Boolean).join(' · '))}</bdi></li>`).join('')}</ul>
        ${check(prefix+'market_origins',t('I checked these material origin assumptions against the new agreement for this comparison.',
        'راجعت افتراضات منشأ هذه المواد بموجب الاتفاقية الجديدة لهذه المقارنة.'),card.origins_checked)}`:''}
       <small>${t('Plan for direct shipment and obtain fresh buyer, origin and transport documents. The original proof covers the original market only.',
         'خطّط للشحن المباشر واحصل على مستندات جديدة للمشتري والمنشأ والنقل. يقتصر الإثبات الأصلي على السوق الأصلي.')}</small>
       <div class="actions">${choose('preview',t('Recalculate','إعادة الحساب'))}</div>`:
        `<p class="warning">${t('Check the national code and source. I cannot confirm a unique tariff line.',
          'راجع الرمز الوطني والمصدر. لا يمكن تحديد بند تعرفة واحد على وجه الدقة.')}</p>`}
    </section>`
  }
  if(ctx.data.empty){
    el.innerHTML=`<section class="card"><h2>${t('Start from your product passports','ابدأ بجوازات منتجاتك')}</h2>
      <p>${t('Save the products you want to compare, their materials and proposed shipments. Match comparable inputs before pricing a shared line.','احفظ المنتجات التي تريد مقارنتها وموادها وشحناتها المقترحة. طابق المدخلات المتكافئة قبل تسعير خط مشترك.')}</p>
      <div class="actions">${button('products',t('Open passports','فتح الجوازات'),true)}${button('intelligence',t('Explore shared demand','استكشاف الطلب المشترك'))}</div></section>`
    el.querySelectorAll('[data-inv]').forEach(b=>b.onclick=()=>ctx.go(b.dataset.inv))
    return
  }
  function draw(d){
    const previous=el.firstElementChild
    const {inventory:inv,plan,result:r}=d
    const p=r.recommended,ctrl=plan.controls
    const products=new Map(inv.products.map(x=>[x.id,x]))
    const projects=new Map(plan.projects.map(x=>[x.id,x]))
    const sku=id=>products.get(id)?.sku||id
    const sLabel=ids=>ids.map(id=>'<bdi>'+e(sku(id))+'</bdi>').join(' · ')
    const title=id=>{
      const item=projects.get(id)
      const original={demo_cell:'Dubai bottle cell',demo_contract:'Contract moulding',demo_pool:'Shared PET line',demo_local:'New bottle supplier',demo_carton:'Carton cutting press',demo_print:'Local carton contract'}
      return d.demo&&original[id]===item?.name?words[id]:(item?.name||id)
    }
    const routeNames=ids=>ids.map(id=>'<bdi>'+e(title(id))+'</bdi>').join(' + ')
    const directory=new Map(inv.materials.map(x=>[x.binding,x]))
    const failed=Object.entries(r.failure_counts||{})
    const most=failed[0]?.[0]
    const waiting=t('Review unpriced routes','راجع البدائل غير المسعّرة')
    const unresolved=(r.pricing_holds||[]).map(key=>reasons[key]).filter(Boolean).join(' · ')
    const unpriced=r.pricing_holds?.includes('schedule')?inv.products.flatMap(item=>item.windows.filter(w=>!w.pair)
      .map(w=>`<bdi>${e(item.sku||item.id)} · ${e(w.basis.country)}</bdi> · ${t('Months','الأشهر')} <bdi>${w.from}–${w.through}</bdi>`)):[]
    const panelTitle=p?routeNames(p.projects.map(project=>project.id)):e({
      needs_inputs:t('Complete the investment assumptions','أكمل افتراضات الاستثمار'),
      keep_current:r.unpriced?waiting:t('Keep current sourcing for now','استمر في التوريد الحالي مؤقتًا'),
      too_many:t('Narrow the comparison','قلّل نطاق المقارنة'),
      changed:t('Recheck the updated products','راجع المنتجات المحدّثة')
    }[r.status]||empty)
    const response={needs_inputs:t('Add a priced route and link it to a swappable material. Unknown costs or quantities prevent a ranking.','أضف بديلًا مسعّرًا واربطه بمادة قابلة للاستبدال. يتعذّر الترتيب عند غياب التكلفة أو الكمية.'),
      keep_current:r.unpriced?t('The alternatives cannot be priced with the current evidence.','يتعذر تسعير البدائل بالأدلة الحالية.'):t('No tested change has a positive net present value within these limits.','لا يوجد تغيير مختبر بصافي قيمة حالية موجبة ضمن هذه الحدود.'),
      too_many:t('The full search is above 4,096 assignments. Disable a route or set a product frequency to zero.','يتجاوز البحث الكامل 4,096 توليفة. عطّل بديلًا أو اجعل تكرار أحد المنتجات صفرًا.'),
      changed:t('A passport version has changed. Reconcile the affected materials and costs before saving a new comparison.','تغيّرت نسخة جواز منتج. طابق المواد والتكاليف المتأثرة قبل حفظ مقارنة جديدة.')}[r.status]
    const scenarioNotes=p?[...new Set(p.products.flatMap(item=>[...item.obligations,...(item.renewals.length?['renewals']:[])]))]:[]
    const pending={credit:t('Letter of credit amendment','تعديل الاعتماد المستندي'),buyer_terms:t('Buyer acceptance','موافقة المشتري'),renewals:t('Declaration renewals','تجديد الإقرارات'),
      new_proof:t('New origin and transport documents','مستندات منشأ ونقل جديدة')}
    const heldMarkets=plan.lots.map((lot,i)=>({lot,i,card:products.get(lot.product).market_check}))
      .filter(({lot,card})=>lot.shipments&&card&&!card.ready)
    const intro=`<section class="card ob-head" tabindex="-1" data-inv-heading>
      <div class="ob-line"><span class="eyebrow">${t('Portfolio','المحفظة')} · ${inv.products.length===1?t('1 product','منتج واحد'):e(n(inv.products.length))+' '+t('products','منتجات')} · ${e(d.as_of)}</span>
      <small>${d.preview?t('Unsaved comparison','مقارنة غير محفوظة'):d.saved?t('Saved assumptions','افتراضات محفوظة'):t('Initial assumptions','افتراضات أولية')}</small></div>
      <h2>${panelTitle}</h2>
      ${ctrl.manufacturing_only?`<p class="warning">${t('Production costs only. Current market and invoice, no duty or buyer benefit in the return. Origin checked on the planning date.','تكاليف الإنتاج فقط. السوق والفاتورة الحاليان. لا يشمل العائد الرسوم أو منفعة المشتري. فُحص المنشأ في تاريخ التخطيط.')}</p>`:p?dutyBasis(...p.products.flatMap(item=>item.intervals.map(period=>period.basis))):
          r.unpriced?'':dutyBasis(...inv.products.flatMap(item=>item.windows.map(period=>period.basis)))}
      ${unpriced.length?`<p class="warning">${t('Missing rate evidence','نقص أدلة الرسوم')} · ${unpriced.slice(0,5).join(' / ')}${unpriced.length>5?' …':''}</p>`:''}
      ${unresolved&&p?`<p class="warning">${t('Only priced routes are ranked.','شمل الترتيب البدائل المسعّرة فقط.')} ${e(unresolved)}</p>`:''}
      ${heldMarkets.length?`<div class="warning"><strong>${t('New market on hold','السوق الجديد معلّق')}</strong>
        <div class="actions">${heldMarkets.map(({lot,i,card})=>button('market',t('Review','راجع')+' · '+sku(lot.product)+' · '+card.code,false,'data-lot="'+i+'"')).join('')}</div>
       </div>`:''}
      ${p?`
        <p class="muted">${t('Highest modelled exporter NPV for','أعلى صافي قيمة حالية تقديري للمصدّر لمنتجات')} ${sLabel(p.products.map(x=>x.product))} · <bdi>${e(p.markets.join(' · '))}</bdi></p>
        <div class="ob-returns">
         ${note(t('Upfront · AED','مقدمًا · درهم'),m(p.capital_aed),t('Budget','الميزانية')+' '+n(ctrl.budget_aed))}
         ${note(t('Annual margin gain · AED','منفعة الهامش السنوية · درهم'),m(p.annual_exporter_aed),t('At full output from','عند اكتمال الإنتاج بدءًا من')+' '+p.full_date)}
         ${note(t('Net present value · AED','صافي القيمة الحالية · درهم'),m(p.npv_aed),n(ctrl.horizon_years)+' '+t('years','سنوات')+' · '+n(ctrl.rate_pct)+'%')}
        </div>
        <div class="ob-line ob-caption"><span>${t('Payback','الاسترداد')} <b>${p.payback_months==null?t('Beyond horizon','خارج المدة'):n(p.payback_months)+' '+t('months','شهرًا')}</b></span>
         <span>${t('Full operation','التشغيل الكامل')} <b>${t('Month','الشهر')} ${n(p.full_month)}</b></span>
         <span>${t('Risk','المخاطر')} <bdi>${n(p.risk)} / 5</bdi></span></div>
        <p class="warning">${t('Check demand, origin evidence, costs and actual capacity before investing.','تحقّق من الطلب وإثبات المنشأ والتكاليف والطاقة الفعلية قبل الاستثمار.')}
          ${scenarioNotes.length?t('This option also needs','يلزم لهذا الخيار أيضًا')+' '+scenarioNotes.map(k=>pending[k]).join(' · '):''}</p>`:
        `<p>${e(response)} ${unresolved?e(unresolved):most?e(reasons[most]):''}</p>
         ${r.missing?.length?`<p class="warning">${r.missing.map(key=>e(words[key])).join(' · ')}</p>`:''}`}
      <p class="muted ob-caption">${d.demo?t('Fictional exercise. Editable assumptions, with no verified supplier offers or market demand.','تجربة افتراضية بافتراضات قابلة للتعديل. لا عروض موثقة أو طلب سوقي مثبت.'):t('Conditional planning using the selected assumptions. Prices and capacity need documentary review.','تخطيط مشروط بالافتراضات المختارة. تحتاج الأسعار والقدرات لمراجعة مستندية.')}</p>
      ${d.excluded_count?`<p class="muted">${e(n(d.excluded_count))} ${t('future or sample records excluded.','سجلات مستقبلية أو افتراضية مستبعدة.')}</p>`:''}
      ${inv.excluded.length?`<p class="warning">${n(inv.excluded.length)} ${t('enabled options lack required facts and were excluded. Review the project list.','بدائل مفعّلة ينقصها دليل مطلوب فاستُبعدت. راجع قائمة المشاريع.')}</p>`:''}
      <p class="warning" hidden data-dirty>${t('Inputs edited. Recalculate to update the comparison.','عُدلت المدخلات. أعد الاحتساب لتحديث المقارنة.')}</p>
      <div class="actions">
       ${p?button('show-why',t('Review the economics','راجع الجدوى')):''}${button('show-alternatives',t('Edit production routes','تعديل بدائل الإنتاج'))}
       ${button('show-components',t('Match components','مطابقة المكوّنات'))}
      </div>
     </section>`
    const breakdown=p?`<section class="card" data-block="why">
      <h2>${t('Where the return comes from','مصادر العائد')}</h2>
      <p class="muted">${t('The model buys or makes each material for a whole product stream. Shared equipment is paid for once. A product receives a single duty comparison after all its changes.','يشتري النموذج كل مادة أو يصنعها لكامل احتياج المنتج. تُحتسب المعدات المشتركة مرة واحدة ويُقارن الرسم مرة واحدة للمنتج بعد كل تعديلاته.')}</p>
      ${p.projects.map(a=>`<article class="ob-project">
        <div><h3>${e(title(a.id))}</h3><small><bdi>${e(a.key)}</bdi> · ${words[a.route]} · ${sLabel(a.products)}</small></div>
        <div><b>${n(a.demand)} / ${n(a.capacity)}</b><small>${t('Units per year','وحدة سنويًا')} · ${pct(a.utilisation_pct)}</small>
         <meter min="0" max="100" value="${Math.min(100,a.utilisation_pct)}" aria-label="${e(t('Capacity in use','الطاقة المستغلة')+' · '+title(a.id))}"></meter></div>
        <div><b>${m(a.capex_aed)}</b><small>${t('Upfront · AED','مقدمًا · درهم')}</small></div>
        <div><b>${m(a.break_even_units)}</b><small>${t('Break-even units per year','وحدات التعادل سنويًا')}</small></div>
      </article>`).join('')}
      <dl class="ob-pairs">
       ${detail(t('Annual duty reduction','انخفاض الرسوم السنوي'),m(p.annual_duty_aed))}
       ${detail(t('Revenue from repricing','الإيرادات من تعديل السعر'),m(p.annual_revenue_aed,true))}
       ${detail(t('Variable production or purchasing','تكلفة التصنيع أو الشراء المتغيرة'),m(p.annual_variable_aed))}
       ${detail(t('Change in sourcing cost','تغيّر تكلفة التوريد'),m(p.annual_source_change_aed,true))}
       ${detail(t('Fixed operating cost','تكلفة التشغيل الثابتة'),m(p.fixed_aed))}
       ${detail(t('Extra local spending','الإنفاق المحلي الإضافي'),m(p.annual_local_change_aed,true))}
       ${detail(t('Buyer saving','وفر المشتري'),m(p.annual_buyer_aed,true))}
       ${detail(t('Combined net benefit','صافي المنفعة المشتركة'),m(p.annual_combined_aed,true))}
       ${detail(t('NPV break-even share of demand','حصة الطلب للتعادل بالقيمة الحالية'),pct(p.break_even_pct))}
       ${detail(t('Equivalent annual shipments','الشحنات السنوية المكافئة'),n(p.break_even_shipments))}
       ${detail(t('Site hours per year','ساعات تشغيل الموقع سنويًا'),n(p.hours))}
       ${detail(t('Annual shipments at full output','شحنات سنوية عند اكتمال الإنتاج'),n(p.annual_runs))}
      </dl>
      <small>${t('Annual AED amounts use the first month at full production. Break-even assumes the same sales mix. The duty difference is separate from exporter margin. Import tax, financing, terminal value and sales growth are excluded.','تستند القيم السنوية بالدرهم إلى أول شهر تشغيل كامل. يفترض التعادل ثبات مزيج المبيعات. فرق الرسوم منفصل عن هامش المصدّر. لا يشمل النموذج ضريبة الاستيراد أو التمويل أو القيمة النهائية أو نمو المبيعات.')}</small>
      ${panel('impacts',t('Products and tariff stages','المنتجات ومراحل التعرفة'),p.products.map(item=>`
       <article class="ob-impact">
        <div class="ob-line"><h3><bdi>${e(sku(item.product))} · ${e(item.market)} · ${e(item.hs)}</bdi></h3>
        <span>${item.unlocked?t('Conditional new eligibility','أهلية جديدة مشروطة'):item.status==='QUALIFIES'?t('Origin screen passes','اجتاز فحص المنشأ'):t('No new preference','لا تفضيل جديد')}</span></div>
        <p><bdi>${e(ruleText(item.rule))}</bdi> · ${e(words[item.operation]||item.operation)} · ${t('Changed materials','المواد المتغيرة')} <bdi>${e(item.lines.join(' + '))}</bdi></p>
        <small>${ctrl.manufacturing_only?t('Production costs only. Duty and customs values excluded.','تكاليف الإنتاج فقط. استُبعدت الرسوم والقيم الجمركية.'):t('Months and AED per shipment. Rates exclude any separately assumed surcharge.','الأشهر والمبالغ بالدرهم لكل شحنة. النسب تستبعد الرسم الإضافي المفترض.')}</small>
        <div class="scrolltable"><table><thead><tr><th>${t('Months','الأشهر')}</th><th>${t('Basic to revised','الأساسي والمعدّل')}</th><th>${t('Origin test','فحص المنشأ')}</th><th>${t('Customs','قيمة الجمارك')}</th><th>${t('Duty saved','وفر الرسوم')}</th><th>${t('Price change','تغيّر السعر')}</th></tr></thead>
        <tbody>${item.intervals.map(period=>`<tr><th scope="row"><bdi>${period.from}–${period.through}</bdi></th>
        <td>${pct(period.before_pct,4)} → ${pct(period.after_pct,4)}<br>${dutyBasis(period.basis)}</td><td><bdi>${e(ruleText(period.method))}</bdi> ${pct(period.rvc_pct,4)} / ${pct(period.required_pct)}</td>
        <td>${m(period.customs_aed)}</td><td>${m(period.duty_aed)}</td><td>${m(period.revenue_aed,true)}</td></tr>`).join('')}</tbody></table></div>
        ${item.renewals.length?`<p class="muted">${t('Renewals assumed','تجديد مفترض')} · <bdi>${e(item.renewals.join(' · '))}</bdi></p>`:''}
       </article>`).join(''))}
      ${panel('cash',t('Cash flows and payback','التدفقات النقدية والاسترداد'),`
       ${profile(ctx,p,m)}
       <div class="scrolltable"><table><thead><tr><th>${t('Months','الأشهر')}</th><th>${t('Undiscounted','قبل الخصم')}</th><th>${t('Present value','القيمة الحالية')}</th><th>${t('Cash balance','الرصيد النقدي')}</th></tr></thead>
       <tbody><tr><th scope="row">0</th><td>${m(-p.capital_aed)}</td><td>${m(-p.capital_aed)}</td><td>${m(-p.capital_aed)}</td></tr>
       ${p.cashflows.map(entry=>`<tr><th scope="row"><bdi>${entry.from}–${entry.through}</bdi></th><td>${m(entry.cash_aed)}</td><td>${m(entry.discounted_aed)}</td><td>${m(entry.closing_aed)}</td></tr>`).join('')}
       </tbody></table></div>
       <small>${t('Capital is paid today. Each route incurs fixed costs once commissioned. A changed product starts after its last required route is ready. Demand is spread evenly over monthly cash flows discounted at the effective annual rate.','يُدفع رأس المال اليوم وتبدأ التكاليف الثابتة لكل مسار عند تشغيله. يبدأ المنتج المعدّل بعد جهوزية آخر مسار مطلوب. يُوزّع الطلب بالتساوي على تدفقات شهرية مخصومة بالمعدل السنوي الفعلي.')}</small>`)}
      ${panel('supplier-risk',t('Supplier concentration','تركّز الموردين'),`
       <div class="scrolltable"><table><thead><tr><th>${t('External procurement','الشراء الخارجي')}</th><th>${t('Current','الحالي')}</th><th>${t('Proposed','المقترح')}</th></tr></thead>
        <tbody>${[['supplier_count',t('Known suppliers','موردون معروفون')],['total_aed',t('Total annual purchases','إجمالي المشتريات السنوية')],['unknown_aed',t('Unknown supplier spend','إنفاق لموردين غير معروفين')],['largest',t('Largest supplier','أكبر مورد')],['largest_pct',t('Largest share','الحصة الأكبر')],['hhi',t('HHI index','مؤشر هيرفندال')]].map(([key,label])=>`
        <tr><th scope="row">${e(label)}</th>${[r.concentration_before,p.concentration].map(side=>`<td>${key==='largest'?e(side[key]||'—'):key==='largest_pct'?pct(side[key]):m(side[key])}</td>`).join('')}</tr>`).join('')}
        </tbody></table></div>
        <small>${t('HHI adds the squared percentage shares by normalised supplier name. Internal production is excluded. Unknown identities prevent a concentration claim.','يجمع المؤشر مربعات حصص الموردين المئوية وفق الاسم الموحّد. لا يدخل الإنتاج الداخلي في الحساب. يتعذّر تأكيد التركز عند غياب أسماء الموردين.')}</small>`)}
     </section>`:''
    const sensitivity=r.sensitivities?.length?`<section class="card">
      <div class="ob-line"><h2>${t('What changes the decision?','ما الذي يغيّر القرار؟')}</h2><small>${t('Each row reruns the full search','كل صف يعيد البحث كاملًا')}</small></div>
      <div class="ob-scenarios">
       ${r.sensitivities.map(test=>{
         const changes=Object.entries(test.parameters)
         const label=test.key==='budget'?t('Budget −25%','الميزانية −25%'):words[test.key]
         const description=changes.length?' · '+n(changes[0][1])+(test.key==='payback'?' '+t('months','أشهر'):test.key==='discount'?'%':''):''
         return `<div><span>${e(label+description)}</span>
          <b>${test.best?routeNames(test.best.projects):test.unpriced?waiting:empty}</b>
          <span>${m(test.npv_aed)}<small>${t('NPV · AED','صافي القيمة · درهم')}</small></span></div>`
       }).join('')}
      </div>
      ${panel('search',t('Other combinations and constraints','بدائل وقيود أخرى'),`
        <p>${t('Exact comparison including current sourcing','مقارنة دقيقة تشمل التوريد الحالي')} · ${e(n(r.evaluated))} ${t('assignments tested','توليفة مختبرة')} · ${e(n(r.feasible_excluding_baseline))} ${t('feasible changes','تغييرات ممكنة')}</p>
        ${r.alternatives.length?`<div class="ob-scenarios">${r.alternatives.map(a=>`<div><span>${sLabel(a.products)}</span><b>${routeNames(a.projects)}</b><span>${m(a.npv_aed)}<small>${t('NPV · AED','صافي القيمة · درهم')}</small></span></div>`).join('')}</div>`:''}
        <dl class="ob-pairs">${failed.map(([key,count])=>detail(reasons[key]||key,n(count))).join('')}</dl>
        <small>${t('Each rejected assignment is counted at its first failed check. Non-positive NPV is shown separately. The reference is unchanged sourcing with zero incremental NPV.','تُحسب التوليفة المرفوضة عند أول قيد غير مستوفى. تُعرض القيمة الحالية غير الموجبة منفصلة. المرجع هو التوريد الحالي بصافي قيمة إضافية صفر.')}</small>`)}
    </section>`:''
    const budgets=`<section class="card" data-block="controls">
      <div class="ob-line"><h2>${t('Your limits','حدودك')}</h2><small>${t('Private · All products','خاص · جميع المنتجات')}</small></div>
      <div class="ob-fields">
       ${field('controls.budget_aed',words.budget_aed,ctrl.budget_aed)}
       ${field('controls.horizon_years',words.horizon_years,ctrl.horizon_years,{integer:true,min:1,max:10})}
       ${field('controls.rate_pct',words.rate_pct,ctrl.rate_pct,{max:100,step:0.0001})}
       ${field('controls.max_risk',words.max_risk,ctrl.max_risk,{integer:true,min:1,max:5})}
       ${field('controls.max_payback_months',t('Payback limit · months','حدّ الاسترداد · أشهر'),ctrl.max_payback_months,{integer:true,min:1,max:120})}
      </div>
      ${panel('constraints',t('Capacity, concentration and evidence','الطاقة والتركّز والأدلة'),`
       <div class="ob-fields">
        ${field('controls.hours',t('Annual site hours','ساعات الموقع سنويًا'),ctrl.hours,{step:'any'})}
        ${field('controls.max_supplier_pct',t('Maximum supplier share %','أقصى حصة لمورد %'),ctrl.max_supplier_pct,{max:100,step:0.0001})}
        ${field('controls.opex_limit_aed',t('Annual fixed cost ceiling','حدّ التكلفة الثابتة السنوية'),ctrl.opex_limit_aed)}
       </div>
       <small>${t('Leave optional limits blank to exclude them. Risk 1 is lowest and 5 is highest. Enter annual site hours only with hours per unit for each option.','اترك القيود الاختيارية فارغة لاستبعادها. المخاطر من 1 للأدنى إلى 5 للأعلى. يلزم إدخال ساعات كل وحدة عند تحديد ساعات الموقع.')}</small>
       ${check('controls.require_origin',t('Require a passing origin screen for every affected product','اشتراط اجتياز فحص المنشأ لكل منتج متأثر'),ctrl.require_origin)}
       ${check('controls.renewals',t('Assume required declarations will be renewed','افتراض تجديد الإقرارات اللازمة'),ctrl.renewals)}
       ${check('controls.permit_new_terms',t('Test new buyer terms and credit amendments as assumptions','اختبار شروط مشترٍ جديدة وتعديلات الاعتماد كافتراضات'),ctrl.permit_new_terms)}
       <small>${t('This grants no purchasing or negotiation authority. A loss of existing modelled eligibility always blocks an option.','لا يمنح ذلك إذنًا بالشراء أو التفاوض. يُستبعد أي خيار يفقد المنتج أهليته الحالية في النموذج.')}</small>`)}
      ${check('controls.manufacturing_only',t('Compare production costs alone at the existing price and market','قارن تكاليف الإنتاج وحدها بالسعر والسوق الحاليين'),ctrl.manufacturing_only)}
      <small>${t('This excludes all duty cash flows and invoice changes. Use a zero buyer target. The current origin test, volume, costs, timing and capacity still apply.','يستبعد هذا الخيار تدفقات الرسوم وتغييرات الفاتورة. أدخل صفرًا لهدف المشتري. تبقى شروط المنشأ والحجم والتكاليف والتوقيت والطاقة سارية.')}</small>
      <div class="actions">${choose('preview',t('Compare again','إعادة المقارنة'),true)}
        ${choose('save',t('Save assumptions','حفظ الافتراضات'))}${button('defaults',t('Preview initial values','معاينة القيم الأولية'))}</div>
      <small data-unsaved hidden>${t('Results above reflect the last calculation.','تعكس النتائج آخر احتساب.')}</small>
    </section>`
    const bindingList=plan.links.map((link,i)=>{
      const material=directory.get(link.line)
      const spec=material.specification
      return `<article class="ob-link-row">
       <div><strong><bdi>${e(sku(material.product))} · ${e(material.line)}</bdi></strong>
        <small><bdi>${e(material.description)}</bdi> · ${e(material.country||'—')} · ${m(material.cost_aed)} ${t('AED','درهم')}</small>
        ${spec?.key?`<small>${t('Passport','الجواز')} · <bdi>${e(spec.key)} · ${e(spec.label||'')} · ${n(spec.quantity,6)} ${e(words[spec.unit]||spec.unit)}</bdi></small>`:''}</div>
       ${field('links.'+i+'.key',t('Matching key','رمز المطابقة'),link.key,{type:'text',limit:52,placeholder:'PET-50ML'})}
       ${field('links.'+i+'.quantity',words.quantity,link.quantity,{min:0.000001,step:'any',max:10000000000})}
       ${select('links.'+i+'.unit',t('Unit','الوحدة'),link.unit,['each','kg','m','litre','tonne','m2','set','lot'].map(key=>[key,words[key]]))}
       </article>`
    }).join('')
    const components=`<section class="card" data-block="components">
      <div class="ob-line"><h2>${t('Components across products','المكوّنات المشتركة بين المنتجات')}</h2><small>${t('Your passports only','جوازاتك فقط')}</small></div>
      ${inv.unmatched?`<p class="warning">${n(inv.unmatched)} · ${t('Check unmatched specifications and missing quantities. Only confirmed matches enter the search.','راجع المواصفات غير المتطابقة والكميات الناقصة. لا يشمل البحث إلا المطابقات المؤكدة.')}</p>`:''}
      ${inv.components.map(g=>`<article class="ob-project">
       <div><h3><bdi>${e(g.key)}</bdi></h3><small>${sLabel(g.products)}</small></div>
       <div><b>${n(g.units_year)}</b><small>${words[g.unit]} · ${t('per year','سنويًا')}</small></div>
       <div><b>${m(g.annual_spend_aed)}</b><small>${t('Planned spend · AED','الإنفاق المخطط · درهم')}</small></div>
       ${button('new',t('Add route','إضافة بديل'),false,'data-key="'+e(g.key)+'"')}
       </article>`).join('')}
      ${panel('components',t('Check specifications and quantities','التحقّق من المواصفات والكميات'),`
       <p class="muted">${t('Use the same key only for matching specifications and units. Match each component to a complete shipment. Quantities change the proposed route cost while the recorded invoice total stays fixed.','استخدم الرمز نفسه للمواصفات والوحدات المتطابقة فقط. اربط كل مكوّن بشحنة كاملة. تغيّر الكميات تكلفة البديل بينما تبقى الفاتورة المسجّلة ثابتة.')}</p>
       ${inv.shared_imports.length?`<p class="ob-inset">${t('Possible shared imports','واردات مشتركة محتملة')}<br>${inv.shared_imports.map(x=>`<bdi>${e(x.hs6)} · ${e(x.description)}</bdi> · ${sLabel(x.matches.map(y=>y.product))}`).join('<br>')}</p>`:''}
       ${inv.common_suppliers.length?`<p>${t('Common suppliers','الموردون المشتركون')} · ${inv.common_suppliers.map(v=>`<bdi>${e(v.name)}</bdi> (${sLabel(v.products)})`).join(' · ')}</p>`:''}
       ${bindingList||`<p>${t('No swappable materials are authorised. Review the source passport first.','لا توجد مواد مصرّح باستبدالها. راجع جواز المنتج أولًا.')}</p>`}
       <div class="actions">${choose('preview',t('Update quantities','تحديث الكميات'))}</div>`,!inv.components.length)}
      <div class="actions">${button('products',t('Open passports','فتح الجوازات'))}${button('intelligence',t('Explore shared demand','استكشاف الطلب المشترك'))}</div>
      <small>${t('Aggregate demand is a lead only. This return includes no volume or revenue from other exporters.','الطلب المجمع مؤشر فقط. لا يشمل العائد كميات أو إيرادات من مصدّرين آخرين.')}</small>
     </section>`
    const lotDetails=plan.lots.map((lot,i)=>{
      const a=products.get(lot.product),v=a.screen,h=a.history
      const held=a.market_check&&!a.market_check.ready
      const f='lots.'+i+'.'
      const dest=[...new Set([a.market,...inv.destinations])]
      const hints=a.indicative_swaps.map(choice=>`<li><bdi>${e(choice.line)} · ${e(choice.target)}</bdi>
       ${m(choice.premium_aed,true)} ${t('AED indicative','درهم تقديري')} · ${choice.leads.map(x=>`<bdi>${e(x.name)}</bdi>`).join(' · ')}</li>`).join('')
      return panel('lot-'+i,(a.sku||a.name)+' · v'+a.version+' · '+lot.destination,`
       ${marketCard(a.market_check,f,i)}
       <p class="warning" data-market-dirty="${i}" hidden>${t('Enter the new national line, invoice and customs value. Update product assumptions to read the item before confirming.',
         'أدخل البند الوطني الجديد والفاتورة والقيمة الجمركية. حدّث افتراضات المنتجات لقراءة البند قبل التأكيد.')}</p>
       <p><bdi>${e(a.name)}</bdi> · ${e(words[a.operation]||a.operation)} · <bdi>${e(a.incoterm)}</bdi></p>
       ${held?'':`<p><bdi>${e(ruleText(v.rule))}</bdi> · <bdi>${e(ruleText(v.method))}</bdi> ${pct(v.rvc_pct,4)} / ${pct(v.required_pct,4)}</p>
       <small>${t('Value gap','فجوة القيمة')} · ${m(v.shortfall_aed)} ${t('AED','درهم')} · ${t('Tariff shift','تغيّر البند')} ${v.ctc_passed?t('passes','مستوفى'):t('unresolved','غير محسوم')}</small>
       ${v.issues.length?`<ul class="warning">${v.issues.map(s=>`<li><bdi>${e(s)}</bdi></li>`).join('')}</ul>`:''}`}
       <div class="ob-fields">
        ${field(f+'shipments',t('Shipments per year','الشحنات سنويًا'),lot.shipments,{max:100000,integer:true,required:true})}
        ${field(f+'capture_pct',t('Exporter price share %','حصة المصدّر بالسعر %'),lot.capture_pct,{max:100,step:0.0001,required:true})}
        ${field(f+'buyer_floor_aed',t('Minimum buyer saving','أدنى وفر للمشتري'),lot.buyer_floor_aed,{required:true})}
        ${field(f+'recurring_aed',t('Other extra costs per shipment','تكاليف أخرى إضافية للشحنة'),lot.recurring_aed,{required:true})}
        ${select(f+'destination',t('Test market','سوق الاختبار'),lot.destination,dest.map(k=>[k,destination(k)+' · '+k]),'data-destination="'+i+'"')}
        ${field(f+'hs',t('Destination HS','بند الوجهة'),lot.hs,{type:'text',limit:40,extra:lot.destination===a.market?'readonly':''})}
        ${select(f+'import_country',t('Importing member','الدولة المستوردة'),lot.import_country,[['',t('Confirm country','أكد الدولة')],['KZ',t('Kazakhstan','كازاخستان')]])}
        ${select(f+'parts_heading',t('Tariff heading of parts','البند الجمركي للأجزاء'),lot.parts_heading,[['',t('Unconfirmed or inapplicable','غير مؤكد أو غير منطبق')],['same_heading',t('Same heading','البند نفسه')],['otherwise',t('Other heading','بند آخر')]])}
        ${field(f+'price_aed',t('Full invoice · AED','الفاتورة الكاملة · درهم'),lot.price_aed,{min:0.01})}
        ${field(f+'market_fob_aed',t('Separate FOB value · AED','قيمة فوب المستقلة · درهم'),lot.market_fob_aed,{min:0.01})}
        ${field(f+'customs_aed',t('Customs value · AED','القيمة الجمركية · درهم'),lot.customs_aed,{min:0.01})}
        ${select(f+'value_link',t('Customs value on repricing','القيمة الجمركية عند تعديل السعر'),lot.value_link,[
          ['',t('Choose an assumption','اختر افتراضًا')],
          ['independent',t('Separate value, adjusted below','قيمة مستقلة مع التعديل أدناه')],
          ['net_export',t('Moves with net export price','تتغير مع صافي سعر التصدير')]])}
        ${field(f+'adjustments_aed',t('Other change to customs value · AED','تغير آخر للقيمة الجمركية · درهم'),lot.adjustments_aed,{min:-1e13,required:true})}
        ${field(f+'valuation_reference',t('Valuation document or assumption','مستند أو افتراض التقييم'),lot.valuation_reference,{type:'text',limit:140})}
        ${field(f+'surcharge_pct',t('Assumed surcharge on basic duty %','رسم إضافي مفترض على الرسم الأساسي %'),lot.surcharge_pct,{max:100,step:0.0001,required:true,
          hint:t('Confirm exemptions and the applicable duty base.','تحقق من الإعفاءات وأساس الرسم المطبق.')})}
       </div>
       <small>${t('A different market replaces this volume. Supply the exact tariff line for the same HS6 product and a comparable valuation. The price share is the requested fraction of the initial duty benefit. The proposed duty is recalculated.','يحل السوق الجديد محل هذه الكمية. أدخل بند التعرفة المحدّد لنفس المنتج برمز HS من ستة أرقام والتقييم المقارن. حصة السعر هي النسبة المطلوبة من المنفعة الجمركية الأولية. يُعاد حساب الرسم المقترح.')}</small>
       ${a.windows.length?`<h3>${held?t('Unconfirmed line · rates for reference only','بند غير مؤكّد · النسب للمراجعة فقط'):t('Planned import periods','فترات الاستيراد المخططة')}</h3>
         <ul>${a.windows.map(w=>{
           const note=w.basis.import_duty
           const hold=note.issue==='historical_only'?t('Historical basis only','مقارنة تاريخية فقط'):t('No usable rate pair','لا تتوفر نسبتان قابلتان للتطبيق')
           const refs=(note.sources||[]).filter(ref=>ref.url&&!['rule','proof'].includes(ref.kind))
           return `<li>${t('Months','الأشهر')} <bdi>${w.from}–${w.through}</bdi> ·
            ${w.pair?`${pct(w.pair[0],4)} → ${pct(w.pair[1],4)} · ${dutyBasis(w.basis)}`:`<strong>${hold}</strong>`}
            ${refs.length?`<div class="ob-links">${refs.map(ref=>safeLink(ref.url,ref.label||ref.title||t('Evidence','الدليل'))).join('')}</div>`:''}</li>`
         }).join('')}</ul>`:''}
       <h3>${t('Purchasing evidence','أدلة المشتريات')}</h3>
       <dl class="ob-pairs">
        ${detail(t('Reconciled cases','الشحنات المُطابقة'),n(h.reconciled))}
        ${detail(t('Documented UAE procurement change','التغيّر الموثق في الشراء الإماراتي'),m(h.documented_uae_change_aed,true))}
        ${detail(t('Documented supplier invoices','فواتير المورد الموثقة'),m(h.invoiced_aed))}
        ${detail(t('Documented invoice count','عدد الفواتير الموثقة'),n(h.invoice_count))}
        ${h.material_bills?detail(t('Whole-bill material purchases','مشتريات المواد للقائمة كاملة'),m(h.material_spend_aed))+
           detail(t('Separate shipments with unchanged materials','شحنات منفصلة بالمواد الحالية'),n(h.material_bills)):''}
       </dl>
       <div class="ob-fields">
        ${field(f+'historic_spend_aed',t('Other historic spend · AED','إنفاق تاريخي آخر · درهم'),lot.historic_spend_aed)}
        ${field(f+'spend_reference',t('Period and source','الفترة والمصدر'),lot.spend_reference,{type:'text'})}
       </div>
       <small>${t('Entered historic spend is separate from reconciled invoices. Neither is added to projected savings.','الإنفاق التاريخي المدخل منفصل عن الفواتير المطابقة. لا يضاف أيّ منهما إلى الوفر المتوقع.')}</small>
       ${hints?`<h3>${t('Existing substitution leads','خيارات الاستبدال المتاحة')}</h3><ul>${hints}</ul><small>${t('Directory estimates only. Obtain a comparable delivered quotation.','تقديرات الدليل فقط. اطلب عرضًا يشمل التوريد الكامل.')}</small>`:''}
       ${sourceLinks(a.evidence)}
       ${a.other_market?`<p>${t('Alternative market','سوق بديل')} · <bdi>${e(a.other_market.code)}</bdi> · ${safeLink(a.other_market.url,ruleText(a.other_market.rule))}</p>`:''}
       <small>${t('National classification and a separate demand check required.','يلزم تصنيف وطني وتحقّق مستقل من الطلب.')}</small>`)
    }).join('')
    const projectFields=(project,i,fresh=false)=>{
      const prefix='projects.'+i+'.'
      const missing=inv.excluded.find(x=>x.project===project.id)?.fields
      const num=(key,title,opt={})=>field(prefix+key,title,project[key],opt)
      return `<article class="ob-route" data-index="${i}" data-project-id="${e(project.id)}">
        <div class="ob-route-top">
        ${check(prefix+'enabled',fresh?project.name:title(project.id),project.enabled)}
        <small><bdi>${e(project.key||'—')}</bdi> · ${words[project.route]}</small>
        <small>${m(project.capex_aed)} ${t('AED upfront','درهم مقدمًا')}</small>
        </div>
        ${missing?.length?`<p class="warning">${t('Needed','مطلوب')} · ${missing.map(k=>e(k==='risk'?t('Risk','المخاطر'):k==='capacity'?t('Capacity','الطاقة'):words[k])).join(' · ')}</p>`:''}
        ${panel('project-'+i,t('Route assumptions','افتراضات البديل')+' · '+(fresh?project.name:title(project.id)),`
         <div class="ob-fields">
          ${field(prefix+'name',t('Route name','اسم البديل'),project.name,{type:'text',limit:72,required:true})}
          ${select(prefix+'route',t('Route','البديل'),project.route,d.routes.map(key=>[key,words[key]]),'data-route="'+i+'"')}
          ${field(prefix+'key',t('Matching key','رمز المطابقة'),project.key,{type:'text',limit:52,required:true,placeholder:'PET-50ML'})}
          ${field(prefix+'supplier',words.supplier,project.supplier,{type:'text',limit:100})}
          ${num('capex_aed',words.capex_aed)}
          ${num('fixed_aed',words.fixed_aed)}
          ${num('unit_cost_aed',words.unit_cost_aed,{min:0.000001,step:'any',max:1e10})}
          ${num('capacity',t('Annual production capacity','طاقة الإنتاج سنويًا'),{min:0.000001,step:'any',max:1e10})}
          ${num('hours_per_unit',words.hours_per_unit,{step:'any',max:1e10})}
          ${num('lead_months',words.lead_months,{integer:true,max:120})}
          ${num('risk',t('Risk rating · 1–5','درجة المخاطر · 1–5'),{integer:true,min:1,max:5})}
          ${field(prefix+'country',words.country,project.country,{type:'text',limit:2,placeholder:'AE'})}
          ${select(prefix+'origin',words.origin,project.origin,[['unknown',t('Unknown','غير معروف')],['assumption',t('Explicit assumption','افتراض صريح')],['documented',t('My document reference','مرجع مستندي')]])}
          ${field(prefix+'reference',t('Evidence or pricing basis','دليل أو أساس السعر'),project.reference,{type:'text',limit:140})}
          ${field(prefix+'material_hs',t('Replacement HS if changed','البند البديل عند تغيّره'),project.material_hs,{type:'text',limit:16})}
          <div data-process="${i}" ${project.route!=='redesign'?'hidden':''}>${select(prefix+'operation',t('New final process','عملية الإنتاج الجديدة'),project.operation,
            [['',t('Retain existing operation','الإبقاء على العملية الحالية')],...d.operations.map(k=>[k,words[k]||k])])}</div>
         </div>
         <small>${t('Enter annual available units and all-in delivered variable cost per matching unit, excluding fixed costs and capital. Local supply alone does not establish origin. Leave a missing fact blank.','أدخل عدد الوحدات المتاحة سنويًا وتكلفة توريد الوحدة دون التكاليف الثابتة ورأس المال. التوريد المحلي وحده لا يثبت المنشأ. اترك البيانات المجهولة فارغة.')}</small>
         <div class="actions">${button('remove',t('Remove from comparison','إزالة من المقارنة'))}</div>`,fresh)}
       </article>`
    }
    const routes=`<section class="card" data-block="alternatives">
       <div class="ob-line"><h2>${t('Production and sourcing routes','بدائل الإنتاج والتوريد')}</h2>${button('new',t('Add route','إضافة بديل'))}</div>
       <p class="muted">${t('Choose routes to compare. The optimiser can assign different compatible products to different routes. Capital and fixed costs apply once per selected route.','اختر مسارات للمقارنة. يمكن للمحسّن توزيع المنتجات المتوافقة على بدائل مختلفة. تُحتسب التكاليف الثابتة والرأسمالية مرة واحدة لكل بديل مختار.')}</p>
       <div data-projects>${plan.projects.map((item,i)=>projectFields(item,i)).join('')}</div>
       <div class="actions">${choose('preview',t('Compare routes','مقارنة البدائل'),true)}${choose('save',t('Save assumptions','حفظ الافتراضات'))}</div>
     </section>`
    const fragment=document.createElement('div')
    fragment.className='ob-invest stack'
    fragment.innerHTML=`
     <div data-error class="warning" hidden tabindex="-1" role="alert"></div>
     ${intro}
     <form class="stack">
       ${budgets}${breakdown}${sensitivity}${components}
       <section class="card" data-block="products">
        <h2>${t('Product volumes, markets and evidence','حجم المنتجات والأسواق والأدلة')}</h2>
        <p class="muted">${t('Edit each product separately. Set its annual frequency to zero to exclude that demand.','عدّل كل منتج على حدة. اجعل تكراره السنوي صفرًا لاستبعاد طلبه.')}</p>
        ${lotDetails}
        <div class="actions">${choose('preview',t('Update product assumptions','تحديث افتراضات المنتجات'))}</div>
       </section>
       ${routes}
      </form>
      <small>${e(d.model_id)} · ${t('Private model. No order, financing application or introduction is initiated.','نموذج خاص. لا نبدأ طلب شراء أو تمويل أو تعارف.')}</small>`
    retainPanels(previous,fragment)
    el.replaceChildren(fragment)
    const form=fragment.querySelector('form')
    const article=fragment.querySelector('[data-projects]')
    const guarded=interaction(ctx,fragment)
    const mark=()=>{
      fragment.querySelector('[data-dirty]').hidden=false
      form.querySelector('[data-unsaved]').hidden=false
    }
    const viewInput=key=>form.elements.namedItem(key)
    const fetchPlan=()=>{
      const values=formValues(form)
      if(!values)return null
      const output={controls:{},lots:[],links:[],projects:[]}
      for(const [path,value] of Object.entries(values)){
        const [part,index,key]=path.split('.')
        if(part==='controls')output.controls[index]=value
        else{
          const row=output[part][index]||{}
          let val=value
          if(key==='key'||key==='country')val=String(value||'').toUpperCase()
          if(['country','operation','key','parts_heading','import_country','value_link'].includes(key)&&!val)val=null
          row[key]=val
          output[part][index]=row
        }
      }
      output.lots.forEach((lot,i)=>{
        lot.product=plan.lots[i].product
        const card=products.get(lot.product).market_check
        lot.market_classification=lot.market_classification?card?.classification_token:null
        lot.market_origins=lot.market_origins?card?.origins_token:null
      })
      output.links.forEach((link,i)=>{link.line=plan.links[i].line})
      output.projects=[...article.querySelectorAll('[data-index]')].map(node=>{
        const row=output.projects[Number(node.dataset.index)]
        return {...row,id:node.dataset.projectId,operation:row.route==='redesign'?row.operation:null}
      })
      return output
    }
    let nextId=plan.projects.length
    function newRoute(key){
      if(article.children.length>=d.max_projects){
        ctx.notice(t('Remove a route before adding another.','احذف بديلًا قبل إضافة آخر.'),true)
        return
      }
      article.insertAdjacentHTML('beforeend',projectFields({
        id:crypto.randomUUID(),name:idTitle(nextId,t('Route','بديل')),route:'in_house',key:key||'',
        country:'AE',origin:'unknown',enabled:true
      },nextId++,true))
      const focus=article.lastElementChild.querySelector('input[name$=".name"]')
      focus.focus()
      focus.select()
      mark()
    }
    function submit(target,action){
      const payload={token:d.token}
      if(action!=='defaults'){
        payload.plan=fetchPlan()
        if(!payload.plan)return
      }
      guarded(target,async()=>{
        const answer=await ctx.act(action,payload)
        if(answer.replayed)return
        if(action==='save'){
          await ctx.refresh()
          ctx.notice(t('Investment assumptions saved.','حُفظت افتراضات الاستثمار.'))
        }else draw(answer)
        document.querySelector('[data-section="invest"] [data-inv-heading]')?.focus()
      })
    }
    function marketFields(i){
      const prefix='lots.'+i+'.'
      const selected=viewInput(prefix+'destination').value
      const base=products.get(plan.lots[i].product)
      const changed=selected!==base.market
      const partner=!['UAE-IN','UAE-AU'].includes(selected)
      const factory=viewInput('controls.manufacturing_only').checked
      const show=(key,enabled)=>{
        const input=viewInput(prefix+key)
        input.closest('label').hidden=!enabled
        input.disabled=!enabled
      }
      show('import_country',changed&&selected==='UAE-EAEU')
      show('parts_heading',changed&&['UAE-AZ','UAE-KR','UAE-MU','UAE-VN'].includes(selected))
      show('market_fob_aed',changed&&!['FOB','EXW'].includes(base.incoterm))
      show('surcharge_pct',selected==='UAE-IN')
      show('capture_pct',!factory)
      for(const k of ['value_link','adjustments_aed','valuation_reference'])show(k,partner&&!factory)
    }
    plan.lots.forEach((_,i)=>marketFields(i))
    form.addEventListener('input',mark)
    function invalidateMarket(target){
      const index=target.name?.match(/^lots\.(\d+)\.(destination|hs|import_country|parts_heading)$/)?.[1]
      if(index==null)return
      const card=form.querySelector('[data-market-card="'+index+'"]')
      if(card){
        card.hidden=true
        for(const input of card.querySelectorAll('input')){
          input.checked=false
          input.disabled=true
        }
      }
      const item=products.get(plan.lots[Number(index)].product)
      form.querySelector('[data-market-dirty="'+index+'"]').hidden=viewInput('lots.'+index+'.destination').value===item.market
    }
    form.addEventListener('input',event=>invalidateMarket(event.target))
    form.addEventListener('submit',event=>{
      event.preventDefault()
      const target=event.submitter||fragment.querySelector('[data-inv=preview]')
      submit(target,target.dataset.inv)
    })
    form.addEventListener('change',event=>{
      const target=event.target
      invalidateMarket(target)
      if(target.name==='controls.manufacturing_only')plan.lots.forEach((_,i)=>marketFields(i))
      if(target.hasAttribute('data-route')){
        const i=target.dataset.route
        form.querySelector('[data-process="'+i+'"]').hidden=target.value!=='redesign'
      }
      if(target.hasAttribute('data-destination')){
        const i=target.dataset.destination
        const base=plan.lots[Number(i)]
        const item=products.get(base.product)
        const current=target.value===item.market
        const prefix='lots.'+i+'.'
        viewInput(prefix+'hs').readOnly=current
        viewInput(prefix+'hs').value=current?item.hs:''
        for(const k of ['customs_aed','price_aed'])setNumber(viewInput(prefix+k),target.value===base.destination?base[k]??'':'')
        setNumber(viewInput(prefix+'surcharge_pct'),target.value===base.destination?base.surcharge_pct:0)
        setNumber(viewInput(prefix+'adjustments_aed'),target.value===base.destination?base.adjustments_aed:0)
        setNumber(viewInput(prefix+'market_fob_aed'),target.value===base.destination?base.market_fob_aed??'':'')
        for(const k of ['value_link','import_country','parts_heading','valuation_reference']){
          viewInput(prefix+k).value=target.value===base.destination?base[k]??'':''
        }
        marketFields(Number(i))
      }
    })
    fragment.addEventListener('click',event=>{
      const target=event.target.closest('[data-inv]')
      if(!target||target.type==='submit')return
      const action=target.dataset.inv
      if(action==='market'){
        const details=form.querySelector('[data-panel="lot-'+target.dataset.lot+'"]')
        details.open=true
        const card=details.querySelector('[data-market-card]')
        const focus=card&&!card.hidden?card:details.querySelector('summary')
        focus.focus()
        focus.scrollIntoView({block:'center'})
      }
      if(action==='defaults')submit(target,'defaults')
      if(action==='products'||action==='intelligence')ctx.go(action)
      if(action==='new')newRoute(target.dataset.key)
      if(action==='remove'){
        target.closest('article').remove()
        fragment.querySelector('[data-block=alternatives] [data-inv=new]').focus()
        mark()
      }
      if(action.startsWith('show-')){
        const id=action.slice(5), section=fragment.querySelector('[data-block="'+id+'"]')
        if(id==='components')section.querySelector('details').open=true
        section.tabIndex=-1;section.focus({preventScroll:true})
        section.scrollIntoView({block:'start'})
      }
    })
  }
  draw(ctx.data)
}
