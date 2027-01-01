/* Localize the engine's formula labels only. Return text for escaped output.
   Keep treaty wording, source titles, unknown formulas and signed values intact. */
import {rtl} from './ui.js'

const labels = new Map([
  ['PE · production exclusively from originating materials', 'PE · إنتاج بالكامل من مواد ذات منشأ مؤهل'],
  ['No content test', 'لم تُحسب نسبة حدّ أدنى للمحتوى'],
  ['No minimum content calculation', 'لم تُحسب نسبة حدّ أدنى للمحتوى'],
  ['No value test', 'لا يوجد اختبار للقيمة'],
  ['Wholly obtained evidence required', 'يلزم إثبات الحصول على المنتج بالكامل في بلد المنشأ'],
  ['A specialist must resolve this product rule', 'يلزم مختص لتحديد قاعدة هذا المنتج'],
  ['Product rule needs review', 'تحتاج قاعدة المنتج إلى مراجعة'],
  ['Resolve the national item and product rule', 'تحقّق من البند الوطني وقاعدة المنتج']
])
const bases = new Map([
  ['Ex-Works', 'سعر المصنع'], ['Customs value', 'القيمة الجمركية'], ['FOB', 'فوب']
])
const parts = 'CTSH for same-heading parts or CTH for other parts'
const partsAr = 'CTSH للأجزاء المصنّفة في البند نفسه أو CTH للأجزاء الأخرى'
const method = /^(FOB|Ex-Works|Customs value)( (?:RVC|VA|QVC))? Build-(Up|Down)( \+ (?:CTH|CTSH|CC))?$/
const ceiling = /^(all materials|non-originating materials) ≤ (\d+(?:\.\d+)?)% EXW$/
const sameHeading = / · check the separate (\d+(?:\.\d+)?)% EXW same-heading limit$/
const content = /^(?:QVC|RVC|VA|EXW) \d+(?:\.\d+)?% (?:FOB|EXW)(?: \/ \d+(?:\.\d+)?% (?:FOB|EXW))?$/

function clause(value){
  if(value===parts)return partsAr
  if(/^(?:CC|CTH|CTSH)$/.test(value)||content.test(value))return value
  const max=ceiling.exec(value)
  if(!max)return null
  const name=max[1]==='all materials'?'جميع المواد':'المواد غير ذات المنشأ'
  return name+' بحد أقصى '+max[2]+'% من EXW'
}

export function ruleText(raw){
  if(typeof raw!=='string'||raw.includes('\u0001'))return raw
  if(typeof document==='undefined'||!rtl())return raw==='No content test'?'No minimum content calculation':raw
  if(labels.has(raw))return labels.get(raw)
  const m=method.exec(raw)
  if(m)return bases.get(m[1])+(m[2]||'')+(m[3]==='Up'?' بالجمع':' بالخصم')+(m[4]||'')
  const limit=sameHeading.exec(raw)
  const main=limit?raw.slice(0,limit.index):raw
  // Alternatives of the same-heading rule form a single expression.
  const branches=main.replaceAll(parts,'\u0001').split(' or ')
  const translated=[]
  for(const branch of branches){
    const items=branch.split(' + ').map(v=>clause(v==='\u0001'?parts:v))
    if(items.includes(null))return raw
    translated.push(items.join(' + '))
  }
  const extra=limit?' · تحقّق من الحد المستقل للمواد المصنّفة في البند نفسه، وهو '+limit[1]+'% من EXW':''
  return translated.join(' أو ')+extra
}
