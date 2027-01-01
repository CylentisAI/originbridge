// Shared receipt labels. No supplier-provided words become interface instructions.
export const scopeIssues=Object.freeze({
  wrong_shipment:['Different shipment reference','مرجع شحنة مختلف'],
  wrong_sku:['Different or unconfirmed SKU','رمز منتج مختلف أو غير مؤكد'],
  wrong_lot:['Unmatched production lot','دفعة إنتاج غير مطابقة'],
  future_start:['Start or issue date in the future','تاريخ السريان أو الإصدار مستقبلي'],
  unreadable_start:['Check the start or issue date','تحقق من تاريخ السريان أو الإصدار'],
  multiple_start:['Conflicting start dates','تواريخ سريان متعارضة'],
  wrong_classification:['Different material tariff code','رمز تعرفة مختلف للمادة'],
  unmatched_goods:['Check the covered goods','تحقق من السلع المشمولة'],
  spec:['Material or specification changed','تغيّرت المادة أو المواصفات']
})
