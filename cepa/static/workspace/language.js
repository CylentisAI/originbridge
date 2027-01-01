/* Local interface language only. The planner's request objects, signed bytes
   and the source documents never pass through these display dictionaries. */
const workspaceLanguage = (() => {
  "use strict"
  const root = document.documentElement
  const isArabic = () => root.lang === "ar"
  const tr = (english, arabic) => isArabic() ? arabic : english
  // Within Arabic prose isolate LTR numbers, ISO dates, references and codes.
  const token = value => isArabic() ? "\u2066" + value + "\u2069" : String(value)
  const localPath = path => {
    const url = new URL(path, location.origin)
    if (isArabic()) url.searchParams.set("lang", "ar")
    else url.searchParams.delete("lang")
    return url.pathname + url.search + url.hash
  }
  const copy = []
  for (const [attribute, target] of [["data-ar", null], ["data-ar-label", "aria-label"], ["data-ar-placeholder", "placeholder"]]) {
    for (const node of document.querySelectorAll("[" + attribute + "]")) {
      const en = target ? node.getAttribute(target) : node.textContent
      const ar = node.getAttribute(attribute)
      copy.push(() => {
        if (!node.isConnected) return
        const value = tr(en, ar)
        if (target) node.setAttribute(target, value)
        else node.textContent = value
      })
    }
  }
  const toggle = document.getElementById("switch-language")
  function setLocale(arabic, changeURL = false) {
    root.lang = arabic ? "ar" : "en"
    root.dir = arabic ? "rtl" : "ltr"
    copy.forEach(update => update())
    toggle.lang = tr("ar", "en")
    toggle.dir = tr("rtl", "ltr")
    toggle.textContent = tr("العربية", "English")
    toggle.setAttribute("aria-label", tr("Switch to Arabic · العربية", "التبديل إلى الإنجليزية · English"))
    for (const link of document.querySelectorAll("#model-bar a")) link.href = localPath(link.href)
    numberEditors(document.getElementById("edit-overlay"))
    if (changeURL) history.replaceState(history.state, "", localPath(location.href))
  }

  const places = {
    "UAE-IN": ["الهند", "مومباي (نهافا شيفا)"],
    "UAE-AU": ["أستراليا", "سيدني (ميناء بوتاني)"],
    "UAE-TR": ["تركيا", "إسطنبول (أمبارلي)"],
    "UAE-ID": ["إندونيسيا", "جاكرتا (تانجونغ بريوك)"],
    "UAE-KR": ["كوريا الجنوبية", "بوسان أو إنتشون"],
    "UAE-MY": ["ماليزيا", "ميناء كلانغ"],
    "UAE-VN": ["فيتنام", "هو تشي منه (كات لاي)"],
    "UAE-CL": ["تشيلي", "فالبارايسو"],
    "UAE-NZ": ["نيوزيلندا", "أوكلاند"],
    "UAE-JO": ["الأردن", "العقبة"],
    "UAE-RS": ["صربيا", "بلغراد"],
    "UAE-MU": ["موريشيوس", "بورت لويس"],
    "UAE-CR": ["كوستاريكا", "بويرتو ليمون"],
    "UAE-GE": ["جورجيا", "بوتي أو تبليسي"],
    "UAE-KH": ["كمبوديا", "سيهانوكفيل"],
    "UAE-AZ": ["أذربيجان", "باكو"],
    "UAE-UA": ["أوكرانيا", "أوديسا"],
    "UAE-IL": ["إسرائيل", "حيفا أو أسدود"],
    "UAE-EAEU": ["الاتحاد الاقتصادي الأوراسي", "ألماتي أو يريفان أو مينسك"],
    "UAE-CD": ["جمهورية الكونغو الديمقراطية", "ماتادي أو كينشاسا"],
    "UAE-KE": ["كينيا", "مومباسا"],
    "UAE-PH": ["الفلبين", "مانيلا"],
    "UAE-NG": ["نيجيريا", "لاغوس (أبابا)"],
    "UAE-GA": ["الغابون", "ليبرفيل (أويندو)"],
    "UAE-SL": ["سيراليون", "فريتاون"],
    "UAE-CF": ["جمهورية أفريقيا الوسطى", "بانغي"],
  }
  const marketLabel = (code, name) => tr(name, places[code]?.[0] || name)
  const cityLabel = (code, port) => tr(port, places[code]?.[1] || port)
  const zones = {
    "Unconfirmed": "الموقع غير مؤكّد",
    "Jebel Ali / JAFZA Corridor, Dubai, UAE": "جبل علي والمنطقة الحرّة، دبي، الإمارات",
    "KEZAD (Khalifa Economic Zones Abu Dhabi), UAE": "مجموعة كيزاد، أبوظبي، الإمارات",
    "Dubai Investments Park (DIP), Dubai, UAE": "مجمع دبي للاستثمار، دبي، الإمارات",
    "JAFZA South, Dubai, UAE": "جنوب المنطقة الحرة بجبل علي، دبي، الإمارات",
    "Al Quoz Industrial Area, Dubai, UAE": "منطقة القوز الصناعية، دبي، الإمارات",
    "Dubai Industrial City (DIC), Dubai, UAE": "مدينة دبي الصناعية، دبي، الإمارات",
    "JAFZA, Dubai, UAE": "المنطقة الحرة بجبل علي، دبي، الإمارات",
    "South Asia": "جنوب آسيا",
    "Oceania": "أوقيانوسيا",
    "Europe / MENA": "أوروبا والشرق الأوسط وشمال أفريقيا",
    "Southeast Asia": "جنوب شرق آسيا",
    "East Asia": "شرق آسيا",
    "Latin America": "أمريكا اللاتينية",
    "Middle East": "الشرق الأوسط",
    "Europe": "أوروبا",
    "Africa": "أفريقيا",
    "Caucasus / Europe": "القوقاز وأوروبا",
    "Eurasia": "أوراسيا",
    "Eurasia (5-Nation Bloc)": "أوراسيا (اتحاد من خمس دول)",
  }
  const sampleWords = {
    "Skincare Serum": "مصل للعناية بالبشرة",
    "HVAC Valves": "صمامات تكييف",
    "Night Serum (Audit)": "مصل ليلي (تدقيق)",
    "Artisan Chocolate": "شوكولاتة حرفية",
    "Aluminium Frames": "إطارات ألمنيوم",
    "Desert Botanical Brightening Serum (50ml)": "مصل نباتي لتفتيح البشرة (50 مل)",
    "Motorized Chilled-Water HVAC Control Valves (DN80)": "صمامات تحكّم آلية للمياه المبرّدة في أنظمة التكييف (DN80)",
    "Luxury Assorted Chocolate Gift Tins (500g)": "علب هدايا من الشوكولاتة الفاخرة المشكّلة (500 غ)",
    "Thermal-Break Architectural Aluminium Curtain Wall Frames": "إطارات ألمنيوم للواجهات الزجاجية بفاصل حراري",
    "Radiant Night Serum (50ml)": "مصل ليلي لإشراقة البشرة (50 مل)",
    "Botanical Active Peptide Complex (proprietary formula)": "مركّب ببتيدات نباتية فعّالة (تركيبة خاصة)",
    "Emulsifier & Stabilizer Base Polymers": "بوليمرات أساسية للاستحلاب والتثبيت",
    "Oud & Neroli Fragrance Oil Compound": "خليط زيوت عطرية من العود وزهر البرتقال",
    "50ml Airless PET Bottles, Lotion Pumps & Outer Closures": "عبوات PET مفرّغة من الهواء بسعة 50 مل ومضخّات وأغطية خارجية",
    "Printed Retail Cartons & Bilingual Labels": "علب كرتون مطبوعة للبيع بالتجزئة وملصقات باللغتين",
    "Pre-machined Valve Body Assembly (Rough Cast)": "مجموعة جسم صمام مشغّلة مسبقاً من مصبوب خام",
    "Electric Rotary Actuators & Control PCBs": "مشغّلات كهربائية دوّارة ولوحات دوائر للتحكّم",
    "Stainless Flange & Manifold Sub-Assembly": "مجموعة فرعية من شفة وموزّع من الفولاذ المقاوم للصدأ",
    "Copper Power Harnesses & Glands": "حزم كابلات طاقة نحاسية ووصلات تثبيت",
    "Bulk Finished Couverture Chocolate Blocks": "قوالب شوكولاتة تغطية جاهزة بالجملة",
    "High-Barrier Foil Pouches & Embossed Gift Boxes": "أكياس رقائق عالية العزل وعلب هدايا منقوشة",
    "Raw 6063-T6 Architectural Aluminium Extrusion Profiles": "مقاطع ألمنيوم معمارية خام مبثوقة من سبيكة 6063-T6",
    "Low-E Tempered Architectural Glazing Units": "وحدات زجاج معماري مقسّى منخفض الانبعاثية",
    "EPDM Thermal Gaskets & Powder Coating (UAE)": "حشوات عزل حراري من EPDM وطلاء بالمسحوق من الإمارات",
    "French Peptide Concentrate": "مركّز ببتيدات فرنسي",
    "German Polymer Stabilizer": "مثبّت بوليمري ألماني",
    "50ml Airless Cosmetic Pump Bottles (Local Distributor)": "عبوات تجميل بمضخّة مفرّغة من الهواء بسعة 50 مل من موزّع محلي",
    "Oud & Rose Fragrance Compound": "خليط عطري من العود والورد",
    "New Component": "مكوّن جديد",
    "Imported Supplier": "مورّد خارجي",
  }
  const lookup = (items, key) => isArabic() && Object.hasOwn(items, key) ? items[key] : key
  const sampleLabel = text => lookup(sampleWords, text)
  const importLabel = text => lookup({
    "Imported Export Shipment": "شحنة تصدير من رسالة",
    "Dubai Exporter (Imported Note)": "مصدّر في دبي (رسالة مستوردة)",
    "Uploaded Export Product": "منتج للتصدير من ملف مرفوع",
    "Dubai Exporter": "مصدّر في دبي",
  }, text)
  const locationLabel = text => lookup(zones, text)

  // Status and explanation are separate. The latter explains what the
  // exporter should confirm without inventing facts about a treaty or tariff.
  const statuses = {
    QUALIFIES: ["اجتاز النموذج", "راجع التعرفة السارية وأدلة المنشأ وشروط الشحن قبل الاعتماد على النتيجة."],
    DOES_NOT_QUALIFY: ["لم يستوفِ الشروط", "راجع شرط القيمة الإقليمية والتحوّل المطلوب في الرمز الجمركي."],
    HOLD_MISSING_ORIGIN_FACTS: ["بيانات منشأ ناقصة", "أكّد بلد تصنيع المكوّن وأرفق ما يثبت المنشأ."],
    BLOCKED_INSUFFICIENT_OPERATION: ["تصنيع غير كافٍ", "العملية المختارة وحدها لا تكفي لاكتساب المنشأ في النموذج، حتى إذا تجاوزت القيمة الحدّ المطلوب."],
    BLOCKED_ORIGIN_CONTRADICTION: ["تعارض في المنشأ", "راجع مصدر التناقض مع المورّد. لا يمحو استبدال المكوّن الدليل الوارد في المستند الأصلي."],
    EXCLUDED_FROM_CEPA: ["مستثنى من الاتفاقية", "يبقى هذا البند خارج المعاملة التفضيلية في النموذج. راجع الوصف والتصنيف قبل التسعير."],
    HOLD_TRQ_AUTH_REQUIRED: ["يلزم تصريح الحصة", "تحقّق من تخصيص الحصة ومن صلاحية التصريح قبل احتساب الرسم التفضيلي."],
    HOLD_TREATY_NOT_IN_FORCE: ["وجهة قيد التحقق", "يصنّف سجل التخطيط هذا المسار على أنه معلّق. تحقّق من دخول الاتفاقية حيّز النفاذ قبل احتساب أي إعفاء."],
    BLOCKED_DIRECT_CONSIGNMENT: ["تعذّر إثبات الشحن المباشر", "تحقّق من مسار الشحن والرقابة الجمركية وأدلة عدم التلاعب أثناء العبور."],
    HOLD_CLASSIFICATION: ["تأكيد بند التعرفة مطلوب", "طابق وصف السلعة مع البند الوطني الكامل للوجهة قبل التسعير."],
    HOLD_EVIDENCE: ["الأدلة غير مكتملة", "استكمل بيانات المواد والتصنيع والقيمة والأدلة المطلوبة ثم أعد الفحص."],
    HOLD_SCOPE: ["يلزم التحقق من نطاق التغطية", "راجع نطاق البيانات المتاحة وتواريخها والنص المطبّق على هذه السلعة والوجهة."],
  }
  function localStatus(v, headline) {
    if (!isArabic()) return headline || v.headline
    return statuses[v.status]?.[0] || "يلزم التحقق"
  }
  function explanation(v) {
    if (!isArabic()) return v.plain_english_summary
    if (v.status === "HOLD_CLASSIFICATION" && v.headline === "Confirm the destination's eight-digit code") {
      return "أكّد بند الوجهة المكوّن من ثمانية أرقام. لا يكفي الرمز السداسي لتسعير هذه الشحنة."
    }
    return statuses[v.status]?.[1] || "راجع تفاصيل الفحص الأصلي قبل اتخاذ القرار."
  }
  const documentNames = {
    packing_list: "قائمة التعبئة",
    commercial_invoice: "الفاتورة التجارية",
    bill_of_lading: "بوليصة الشحن",
    letter_of_credit: "خطاب الاعتماد",
    shipping_bill: "بيان التصدير",
    certificate_of_origin: "شهادة المنشأ",
    supplier_declaration: "إقرار المورّد",
    purchase_order: "أمر الشراء",
    other: "مستند آخر",
  }
  const docs = {
    HS_CODE_MISMATCH: ["اختلاف رمز السلعة", "طابق رمز السلعة في المستندات مع البند الوطني الذي يقرّه المصدّر."],
    WEIGHT_MISMATCH: ["اختلاف الوزن الصافي", "راجع الوزن والوحدة في قائمة التعبئة وبوليصة الشحن."],
    INCOTERM_CONFLICT: ["اختلاف شرط التسليم", "طابق شرط التسليم في خطاب الاعتماد والفاتورة."],
    CONSIGNEE_SPELLING_MISMATCH: ["اختلاف اسم المرسل إليه", "طابق الاسم القانوني للمرسل إليه في جميع المستندات."],
    CAROTAR_ORIGIN_CONFLICT: ["تعارض في أدلة المنشأ", "طابق علامات العبوة مع بلد التصنيع وتحقّق من إقرار المورّد."],
  }
  const docLabel = (code, text) => tr(text, documentNames[code] || "مستند")
  const issueLabel = row => tr(row.category, docs[row.code]?.[0] || "بيانات متعارضة")
  const issueAction = row => tr(row.fix_action, docs[row.code]?.[1] || "راجع الحقول المتعارضة في المستندات الأصلية.")
  const filingNames = {
    portal: "بوابة الجمارك",
    agreement_code: "الاتفاقية أو الإشعار",
    origin_country: "بلد المنشأ",
    proof_document: "مستند الإثبات",
    ics_preference_rule: "قاعدة التفضيل في نظام ICS",
    tariff_preference_code: "رمز التفضيل الجمركي",
    export_origin_country: "بلد منشأ الصادرات",
  }
  const filingLabel = (code, english) => tr(english, filingNames[code] || "مرجع " + token(code))


  const stages = {
    "Materials": "المواد", "Planning model": "نموذج التخطيط", "Schedule screen": "فحص التعرفة",
    "Supplier directory": "دليل المورّدين", "Market radar": "مقارنة الأسواق",
    "Evidence and drift": "الأدلة وتغيّر التكلفة", "Review": "المراجعة",
  }
  const stageLabel = text => lookup(stages, text)

  // Search aliases only. The server still chooses the candidate lines, and
  // no candidate can change a shipment without a separate "Use Code" action.
  const catalog = {
    "3304.99.90": ["أمصال وكريمات ومستحضرات العناية بالبشرة", "ميّز مستحضرات البشرة عن مستحضرات الشفاه الملوّنة.", "skincare", "مصل سيروم أمصال بشرة كريم كريمات لوشن"],
    "3304.10.00": ["مستحضرات تلوين الشفاه وتلميعها", "تحقّق من أي استثناء يخصّ مستحضرات الشفاه في سوق الوجهة.", "lip balm", "شفاه شفايف شفة"],
    "8481.80.30": ["صمامات تحكّم صناعية وآلية للتكييف", "ميّز الصمام عن وحدة التبريد الكاملة.", "valve", "صمام صمامات محبس محابس"],
    "8415.82.10": ["وحدات تكييف مجمّعة ومبرّدات تجارية", "تحقّق من مرحلة التخفيض في سنة الشحن قبل افتراض الإعفاء.", "chiller", "مبرد مبردات مكيف مكيفات تشيلر"],
    "7610.10.00": ["أبواب ونوافذ وإطارات واجهات من الألمنيوم", "ميّز الهياكل الجاهزة عن نفايات الألمنيوم وخردته.", "aluminium", "ألمنيوم ألومنيوم ألمنيوما المنيوم"],
    "1806.90.00": ["شوكولاتة وحلويات مشكّلة غير محشوّة أو سائبة", "راجع الحشوة وعمليات التصنيع. إعادة التغليف وحدها قد لا تكفي.", "chocolate", "شوكولاتة شوكولاته شوكولا شوكليت كاكاو"],
    "8504.40.90": ["محوّلات ثابتة وعواكس شمسية وأنظمة إمداد طاقة", "طابق البند الفرعي ولا تخلط بين الأنظمة الصناعية وشواحن المستهلكين.", "inverter", "عاكس عواكس محول محولات"],
    "3901.10.10": ["بولي إيثيلين خطّي منخفض الكثافة", "تحقّق من الدرجة الصناعية وأي تصريح حصة مطلوب.", "resin", "بلاستيك راتنج راتنجات بوليمر بوليمرات بوليثيلين"],
    "8708.99.99": ["أجزاء ومجموعات تثبيت للمركبات", "راجع مرحلة التخفيض الخاصة بسنة الشحنة.", "car part", "مركبة مركبات سيارات سيارة"],
    "2710.12.21": ["نافثا خفيفة للبتروكيماويات", "راجع أدلة منشأ التكرير وتواريخ شهادة المنشأ.", "naphtha", "نافثا نفتا نفثا"],
    "7108.12.00": ["ذهب غير نقدي بأشكال خام", "تحقّق من تخصيص الحصة ومن الرسوم الإضافية على الذهب.", "gold", "ذهب ذهبية ذهبي"],
    "7110.11.10": ["بلاتين خام أو سبائك بلاتين", "راجع درجة النقاء وتصاريح الاستيراد اللازمة للسبائك.", "platinum", "بلاتين بلاتينية بالاديوم"],
    "7408.11.90": ["أسلاك من النحاس المكرّر", "راجع قياس المقطع وأي حصة أو تصريح في سنة الاستيراد.", "copper", "نحاس نحاسيات نحاسي نحاسية"],
    "2008.19.20": ["جوز الأريكا أو الفوفل المحمّص", "تحقّق من المعالجة الفعلية والبند والاستثناءات في الوجهة.", "areca", "أريكا اريكا فوفل تنبول"],
    "7113.19.10": ["مصوغات ذهبية سادة غير مرصّعة", "ميّز المصوغات السادة عن المرصّعة عند مراجعة شرط القيمة المضافة.", "jewellery", "مصوغات مجوهرات أساور سوار قلادة حلي"],
    "7404.00.12": ["نفايات وخردة نحاس", "ميّز الخردة عن الأسلاك وراجع أي استثناءات في الوجهة.", "metal scrap", "خردة"],
  }
  const risks = {
    ART35_WATCH: "راجع كفاية عمليات التصنيع.",
    EXCLUDED: "يظهر البند مستثنى في نموذج التخطيط.",
    PREFERENTIAL_0: "يفترض النموذج رسماً تفضيلياً صفرياً عند استيفاء الشروط.",
    STAGED_2027: "يطبّق النموذج نسبة مرحلية لعام 2027.",
    TRQ_REQUIRED: "يشترط النموذج التحقق من تصريح الحصة.",
    CHECK_SCHEDULE: "تحقّق من جدول التعرفة والبند الوطني الكامل.",
  }
  const productLabel = row => tr(row.title, catalog[row.hs8]?.[0] || row.title)
  const productCaution = row => tr(row.adjacent_trap_warning, catalog[row.hs8]?.[1] || risks.CHECK_SCHEDULE)
  const productTreatment = row => tr(row.cepa_2027_treatment, risks[row.risk_tag] || risks.CHECK_SCHEDULE)
  const {latinDigits} = OriginBridgeNumbers
  const basic = text => text.normalize("NFC").replace(/[\u064B-\u065Fـ]/g, "").replace(/[إأآ]/g, "ا")
  const aliases = new Map()
  for (const [, , keyword, terms] of Object.values(catalog)) {
    for (const term of terms.split(" ")) aliases.set(basic(term), keyword)
  }
  function catalogueQuery(value) {
    const query = latinDigits(value)
    const found = new Set()
    for (const word of basic(query).split(/[^\p{L}]+/u)) {
      if (!word) continue
      const match = [word, word.replace(/^[وف]/, ""), word.replace(/^[وف]?ال/, ""), word.replace(/^[وف]?[بلك]ال/, "")]
        .find(part => aliases.has(part))
      if (match) found.add(aliases.get(match))
    }
    return [query, ...found].join(" ")
  }

  // Keep submission values independent of the interface language.
  const {text: numberText, enhance: numberEditors} = OriginBridgeNumbers
  OriginBridgeNumbers.install()

  function feedback(reason, fallback) {
    if (!isArabic() || !reason) return reason || fallback
    if (/^[ء-ي]/.test(reason)) return reason
    if (/choose a destination|destination corridor|destination country/i.test(reason)) return "اذكر بلد الوجهة في الرسالة، مثل «شحنة إلى الهند». راجع بلد الوجهة قبل إعادة الفحص."
    if (/cannot exceed FOB/i.test(reason)) return "لا يمكن أن يتجاوز سعر المصنع قيمة التصدير. راجع القيمتين."
    if (/FOB|ex-works|EXW/i.test(reason)) return "اذكر قيمة التصدير (FOB) بالعملة والمبلغ. ضع سعر المصنع (EXW) إن وجد في سطر مستقل."
    if (/HS code|product code/i.test(reason)) return "حدّد رمز المنتج النهائي. اكتب كل مكوّن مع رمزه وتكلفته في سطر مستقل."
    if (/currency|amount|cost|price|material/i.test(reason)) return "اذكر التكلفة الإجمالية لكل مكوّن مع العملة في سطر مستقل. راجع الأرقام وعلامات الفصل."
    if (/disabled|external/i.test(reason)) return "الاستخراج الخارجي غير متاح. عطّل هذا الخيار واستخدم القراءة المحلية."
    if (/format|unsupported|file type/i.test(reason)) return "تعذّر قراءة الملف. تحقّق من صيغته أو الصق النص أدناه."
    return fallback || "تعذّر إتمام الإجراء. راجع البيانات وحاول مجدداً."
  }

  setLocale(new URL(location.href).searchParams.get("lang") === "ar")

  return {
    isArabic, tr, token, localPath, setLocale, marketLabel, cityLabel, locationLabel, sampleLabel,
    localStatus, explanation, docLabel, issueLabel, issueAction, filingLabel,
    stageLabel,
    catalogueQuery, productLabel, productCaution, productTreatment, latinDigits,
    numberText, numberEditors, feedback, importLabel,
  }
})()
