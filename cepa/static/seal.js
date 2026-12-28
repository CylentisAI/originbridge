// Read a user-selected file in memory. The page also blocks all network requests
// from scripts. Never accept a digest via a URL parameter or file name.
const picker = document.querySelector('#local-file')
const result = document.querySelector('#file-result')
const expected = document.querySelector('section')?.dataset.digest
let generation = 0

function show(kind, english, arabic) {
  result.className = kind
  const en = document.createElement('span')
  const ar = document.createElement('span')
  ar.lang='ar'
  ar.dir='rtl'
  en.textContent=english
  ar.textContent=arabic
  result.replaceChildren(en,ar)
}

if (picker && (!window.crypto?.subtle || !/^[a-f0-9]{64}$/.test(expected))) {
  picker.disabled = true
  show('warning','Use HTTPS or the offline verifier to compare this PDF.',
    'استخدم اتصالاً آمناً أو أداة التحقق دون اتصال لمقارنة الملف.')
}

picker?.addEventListener('change', async ()=>{
  const current=++generation
  result.replaceChildren()
  result.className=''
  const file = picker.files[0]
  if (!file) return
  if (file.size<1 || file.size>16*1024*1024) {
    show('warning','Select a review PDF up to 16 MB.','اختر ملف مراجعة بحجم لا يتجاوز 16 ميغابايت.')
    return
  }
  show('','Comparing the whole file…','جارٍ فحص الملف بالكامل…')
  try {
    const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()))
    const local = Array.from(bytes, b => b.toString(16).padStart(2,'0')).join('')
    if (current!==generation) return
    if (local===expected) show('match','This PDF matches the signed copy.','هذا الملف يطابق النسخة الموقّعة.')
    else show('warning','This file differs. Ask for the original PDF.','الملف مختلف. اطلب النسخة الأصلية.')
  } catch {
    if (current===generation) show('warning','Unable to read that file. Try the offline check.','تعذّرت قراءة الملف. استخدم أداة التحقق دون اتصال.')
  }
})
