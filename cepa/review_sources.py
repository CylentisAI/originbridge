"""Source notes for the UAE-export direction. No status or rate comes from this register.

Names follow the cited instruments, including historical names. Treaty labels
do not establish the current successor, delegation, exporter approval, entry
into force or technical availability of a particular proof channel.
"""
from __future__ import annotations

from cepa.material_locators import review_locators
from cepa.schedules import AUSTRALIA_CHAPTER, INDIA_CHAPTER
from cepa.treaties import TREATIES

CHECKED = "2026-12-29"
_TRADE = "https://www.trade.gov.ae/documents/d/guest/"
_CERT = "https://www.trade.gov.ae/web/guest/w/issue-a-certificate-of-origin-1"
_SERVICE = "https://www.dubaichambers.com/en/issuing-a-certificate-of-origin"
_CUSTOMS = "https://www.dubaicustoms.gov.ae/en/mobile/pages/ServiceDescription.aspx?serviceid=18"
_RESOLUTION = ("https://dlp.dubai.gov.ae/Legislation%20Reference/2024/DC%20Board%20of%20Directors%20Resolution%20No."
               "%20%287%29%20of%202024%20Approving%20%20Issuing%20Certificates%20of%20Origin.html")
_UAE = ("Ministry of Economy as named in the instrument. Confirm the current notified body.",
        "وزارة الاقتصاد بحسب النص. تحقق من الجهة المبلّغ عنها حالياً.")
_STANDARD = ("Check the competent authority’s certificate or the approved exporter route. "
             "Confirm authorisation and implementation before use.",
             "تحقق من شهادة السلطة المختصة أو مسار المصدّر المعتمد. تأكد من سريان التفويض وبدء التطبيق.")
_ONLY = ("Use the authority-issued certificate route in the cited provisions. Confirm the accepted format.",
         "راجع مسار الشهادة الصادرة عن الجهة المختصة في المواد المشار إليها وتحقق من الصيغة المقبولة.")
_BOUNDARY = (
    "Use the agreement and current notifications for the UAE proof. The importer seeks preference with the destination "
    "authority. This private review cannot issue a certificate, lodge a claim or authenticate a supplier.",
    "راجع الاتفاقية والإخطارات السارية لإثبات المنشأ الإماراتي. يطلب المستورد المعاملة التفضيلية من جهة الاستيراد. "
    "لا تصدر هذه المراجعة الخاصة شهادة ولا تقدّم طلباً رسمياً ولا تثبت هوية المورّد.",
)
_COMMON = [
    (("Dubai Chambers", "غرف دبي"),
     ("Member certificate service. Check the invoice, licence or factory invoice and any route documents. "
      "A general certificate does not establish preferential treatment.",
      "خدمة شهادة المنشأ للأعضاء. راجع الفاتورة والرخصة أو فاتورة المصنع ومستندات المسار. "
      "الشهادة العامة لا تثبت استحقاق المعاملة التفضيلية."),
     [("Member service", _SERVICE), ("Resolution 7/2024 · Arts. 2–4", _RESOLUTION)]),
    (("UAE Ministry of Foreign Trade", "وزارة التجارة الخارجية الإماراتية"),
     ("Federal service for preferential and non-preferential certificates on locally made goods. "
      "Check registration, product qualification and invoice requirements separately.",
      "خدمة اتحادية لشهادات المنشأ التفضيلية وغير التفضيلية للسلع المصنّعة محلياً. "
      "تحقق من التسجيل وتأهيل المنتجات ومتطلبات الفواتير."),
     [("Federal certificate service", _CERT)]),
    (("Dubai Customs", "جمارك دبي"),
     ("Export declaration and local clearance, including transit where applicable.",
      "البيان الجمركي للتصدير والتخليص المحلي، والعبور عند انطباقه."),
     [("Declaration and clearance", _CUSTOMS)]),
]


def _row(customs, counterpart, locator, link, *, issuer=_UAE, proof=_STANDARD, extra=()):
    return {"uae_authority": issuer, "destination_customs": customs, "destination_competent": counterpart,
            "proof": proof, "references": [(locator, link), *extra]}


# Evidence page numbers are PDF sheet numbers. Each link identifies the edition
# used, including scans whose chapter numbers differ from other CEPAs.
_ROUTES = {
    "UAE-IN": _row(
        ("Central Board of Indirect Taxes and Customs (CBIC)", "المجلس المركزي للضرائب غير المباشرة والجمارك"),
        ("Department of Commerce or CBIC, subject to notification.", "وزارة التجارة أو المجلس وفق الإخطارات."),
        "CEPA · Arts. 3.1, 3.13–3.16 and 3.21", INDIA_CHAPTER,
        issuer=("Annex 3D names the Ministry of Economy. Recheck the current notified issuer.",
                "يسمي الملحق 3D وزارة الاقتصاد. تحقق من الجهة المخوّلة حالياً."),
        proof=_ONLY, extra=[("UAE issuing authority · Annex 3D · p. 60",
                             _TRADE + "final_agreement_uae_india_cepa#page=60")]),
    "UAE-AU": _row(
        ("Australian Border Force", "قوة الحدود الأسترالية"),
        ("Foreign Affairs and Trade or a notified authorised body.", "وزارة الخارجية والتجارة أو جهة مخوّلة مبلّغ عنها."),
        "CEPA · Arts. 3.1 and 3.21–3.24", AUSTRALIA_CHAPTER,
        proof=("Certificate or approved exporter declaration. Article 3.24(1) requires a separate review for wider self-declaration.",
               "شهادة أو إقرار مصدّر معتمد. توسيع الإقرار الذاتي يخضع لمراجعة منفصلة بموجب المادة 3.24(1)."),
        extra=[("Australian Border Force · CEPA imports",
                "https://www.abf.gov.au/importing-exporting-and-manufacturing/fta/free-trade-agreements/uae")]),
    "UAE-TR": _row(
        ("Republic of Türkiye Ministry of Trade", "وزارة التجارة التركية"),
        ("Ministry of Trade", "وزارة التجارة"),
        "CEPA · Arts. 7.1, 7.22–7.26 and 7.29–7.30 · pp. 44, 55–61",
        _TRADE + "uae_turkey_cepa_eng#page=44",
        proof=("Check TR–UAE proof issued by the competent authority or an approved exporter's origin declaration.",
               "راجع إثبات المنشأ التركي الإماراتي الصادر عن الجهة المختصة أو إقرار المصدّر المعتمد.")),
    "UAE-ID": _row(
        ("Directorate General of Customs and Excise", "المديرية العامة للجمارك والمكوس الإندونيسية"),
        ("Ministry of Trade or successor", "وزارة التجارة أو من يخلفها"),
        "CEPA · Arts. 3.1, 3.16–3.19 and 3.30–3.31 · pp. 28, 39, 45",
        _TRADE + "uae_indonesia_cepa_eng#page=28",
        proof=("Check the IUAE form and domestic acceptance. The treaty also contemplates approved exporter declarations.",
               "تحقق من نموذج IUAE وقبوله محلياً. تتناول الاتفاقية أيضاً إقرارات المصدّرين المعتمدين."),
        extra=[("Finance Ministry · PMK 88/2023 · pp. 12, 29",
                "https://jdih.kemenkeu.go.id/api/download/2e1419b5-2419-4629-a7d8-47900e7c065a/2023pmkeuangan088.pdf#page=12"),
               ("Bea Cukai · FTAs", "https://beacukai.go.id/faq-fasilitas-fta")]),
    "UAE-KR": _row(
        ("Korea Customs Service, within the treaty's Ministry of Economy and Finance definition", "دائرة الجمارك الكورية وفق تعريف وزارة الاقتصاد والمالية في الاتفاقية"),
        ("Ministry of Economy and Finance or Korea Customs Service, including successors.",
         "وزارة الاقتصاد والمالية أو دائرة الجمارك أو من يخلفهما."),
        "CEPA · definitions and Arts. 3.19–3.22 · pp. 3, 547, 559",
        "https://fta.motir.go.kr/webmodule/_PSD_FTA/ucp/full_agreement_Eng.pdf#page=547"),
    "UAE-MY": _row(
        ("Royal Malaysian Customs Department", "دائرة الجمارك الملكية الماليزية"),
        ("Ministry of Investment, Trade and Industry, subject to notification.", "وزارة الاستثمار والتجارة والصناعة وفق الإخطارات."),
        "Malaysian Customs · P.U. (A) 238/2025 · pp. 6, 14–15, 98",
        "https://www.customs.gov.my/images/06-prosedur/perintah-kastam/perjanjian/"
        "PUA238_2025_perintah_duti_kastam_barang_di_bawah_perjanjian_perkongsian_ekonomi_komprehensifmalaysia_emiriah_arab_bersatu.pdf#page=6",
        extra=[("CEPA · definitions · pp. 2, 21", _TRADE + "uae_malaysia_cepa_eng#page=2")]),
    "UAE-VN": _row(
        ("General Department of Viet Nam Customs under the Ministry of Finance in the treaty.",
         "الإدارة العامة للجمارك الفيتنامية بوزارة المالية بحسب نص الاتفاقية."),
        ("Ministry of Industry and Trade or designated agency", "وزارة الصناعة والتجارة أو الجهة المعينة"),
        "CEPA · Arts. 3.1, 3.20–3.23 · pp. 22, 31–33", _TRADE + "uae_vn_cepa#page=22",
        proof=("Certificate or approved exporter declaration. Article 3.20(2)(d) makes a small-value statement optional and conditional.",
               "شهادة أو إقرار مصدّر معتمد. بيان الشحنات محدودة القيمة اختياري ومشروط وفق المادة 3.20(2)(د).")),
    "UAE-CL": _row(
        ("Servicio Nacional de Aduanas", "دائرة الجمارك الوطنية التشيلية"),
        ("Export promotion directorate, Ministry of Foreign Affairs, subject to notification.",
         "المديرية العامة لترويج الصادرات بوزارة الخارجية وفق الإخطارات."),
        "CEPA Arabic text · Arts. 2.2, 3.1 and 3.20–3.25 · pp. 5, 15, 25–27",
        _TRADE + "uae_chile_cepa_ar-1#page=15",
        proof=("Certificate or approved exporter declaration. Article 3.24 makes a wider self-certification system subject to Joint Committee approval.",
               "شهادة أو إقرار مصدّر معتمد. نظام الشهادة الذاتية الأوسع مشروط بموافقة اللجنة المشتركة وفق المادة 3.24.")),
    "UAE-NZ": _row(
        ("New Zealand Customs Service", "دائرة الجمارك النيوزيلندية"),
        ("Designated New Zealand authority or notified successor. Check the current designation.",
         "جهة نيوزيلندية معيّنة أو خلف مبلّغ عنه. تحقق من التعيين الحالي."),
        "CEPA · customs definition and Arts. 3.1, 3.20–3.23 · pp. 7, 241, 252–253",
        "https://www.mfat.govt.nz/assets/Trade-agreements/UAE-CEPA/Full-Text-of-the-Agreement.pdf#page=241"),
    "UAE-JO": _row(
        ("Jordan Customs Department", "دائرة الجمارك الأردنية"),
        ("Ministry of Industry, Trade and Supply, subject to notification.", "وزارة الصناعة والتجارة والتموين وفق الإخطارات."),
        "CEPA Arabic text · Ch. 7 definitions and Arts. 7.16–7.19, 7.25 · pp. 335, 343–346",
        _TRADE + "uae-jordan-cepa#page=335",
        proof=("Check the authority-issued certificate, including the Arabic-language requirement in Article 7.16.",
               "راجع الشهادة الصادرة عن السلطة المختصة وشرط اللغة العربية في المادة 7.16.")),
    "UAE-RS": _row(
        ("Serbia Ministry of Finance, Customs Administration", "إدارة الجمارك بوزارة المالية الصربية"),
        ("Ministry of Finance or Customs Administration, subject to notification.",
         "وزارة المالية أو إدارة الجمارك وفق الإخطارات."),
        "CEPA Arabic text · Arts. 3.1, 3.19–3.22 · pp. 15, 26–27",
        _TRADE + "uae_serbia_cepa__arabic#page=15",
        proof=("Check the certificate. Article 3.22 requires implementation provisions for the approved exporter route.",
               "راجع الشهادة. تحدد المادة 3.22 شرط وضع أحكام تطبيق مسار المصدّر المعتمد.")),
    "UAE-MU": _row(
        ("Customs Department, Mauritius Revenue Authority", "إدارة الجمارك بهيئة الإيرادات في موريشيوس"),
        ("Customs Department, Mauritius Revenue Authority", "إدارة الجمارك بهيئة الإيرادات في موريشيوس"),
        "CEPA · Arts. 2.1, 3.1, 3.18–3.21 · pp. 10, 20, 32–35",
        _TRADE + "uae_mauritius_cepa_eng#page=20"),
    "UAE-CR": _row(
        ("Servicio Nacional de Aduanas", "دائرة الجمارك الوطنية في كوستاريكا"),
        ("Promotora del Comercio Exterior de Costa Rica (PROCOMER) or successor",
         "هيئة ترويج التجارة الخارجية في كوستاريكا أو من يخلفها"),
        "CEPA · Arts. 2.1, 3.1, 3.19–3.22 · pp. 9, 21, 31",
        _TRADE + "uae_costa_rica_cepa_eng#page=21"),
    "UAE-GE": _row(
        ("Georgia Revenue Service, Ministry of Finance", "دائرة الإيرادات بوزارة المالية الجورجية"),
        ("Revenue Service or another notified body", "دائرة الإيرادات أو جهة مبلّغ عنها"),
        "CEPA Georgian text · Arts. 3.1, 3.20–3.23 · pp. 11, 23–24, 37–39",
        "https://www.economy.ge/uploads/files/sagareo_vachroba/2024/geo_uae_cepa_geo_1_.pdf#page=23"),
    "UAE-KH": _row(
        ("General Department of Customs and Excise of Cambodia", "الإدارة العامة للجمارك والمكوس الكمبودية"),
        ("Ministry of Commerce or the customs and excise department, subject to notification.",
         "وزارة التجارة أو الإدارة العامة للجمارك والمكوس وفق الإخطارات."),
        "CEPA · Arts. 3.1, 3.17–3.20 and 3.29–3.30 · pp. 17, 27–29, 35",
        "https://www.khmersme.gov.kh/wp-content/uploads/2025/01/"
        "Comprehensives-Economic-Partnership-Agreement-between-UAE-and-Cambodia_EN_.pdf#page=17"),
    "UAE-AZ": _row(
        ("State Customs Committee of Azerbaijan", "لجنة الجمارك الحكومية الأذربيجانية"),
        ("State Agency for Antimonopoly and Consumer Market Control, subject to notification.",
         "الوكالة الحكومية لمكافحة الاحتكار والرقابة على سوق المستهلك وفق الإخطارات."),
        "CEPA · Arts. 2.1, 3.1 and 3.18–3.20 · pp. 8, 16, 26",
        _TRADE + "uae_azerbaijan_cepa#page=16", proof=_ONLY),
    "UAE-UA": _row(
        ("State Customs Service of Ukraine", "دائرة الجمارك الحكومية الأوكرانية"),
        ("State Customs Service or another notified agency", "دائرة الجمارك الحكومية أو جهة مبلّغ عنها"),
        "CEPA · Arts. 3.1 and 3.21–3.24 · pp. 1242, 1251–1252",
        _TRADE + "uae-ukraine-cepa_eng_fully-executed-1#page=1242",
        proof=("For UAE exports check Annex 3B or approved exporter eligibility. Article 3.22 assigns EUR.1 to the opposite direction.",
               "للصادرات الإماراتية راجع الملحق 3B أو أهلية المصدّر المعتمد. تخصّص المادة 3.22 نموذج EUR.1 للاتجاه المعاكس.")),
    "UAE-IL": _row(
        ("Customs Directorate of the Israel Tax Authority, Ministry of Finance",
         "مديرية الجمارك التابعة لسلطة الضرائب الإسرائيلية بوزارة المالية"),
        ("Customs Directorate of the Israel Tax Authority", "مديرية الجمارك التابعة لسلطة الضرائب الإسرائيلية"),
        "CEPA · Arts. 3.1, 3.18–3.20 · pp. 665, 672–673",
        _TRADE + "israel_uae_cepa_eng#page=665"),
    "UAE-EAEU": _row(
        ("Customs authority in the importing member state. Identify Armenia, Belarus, Kazakhstan, Kyrgyzstan or Russia first.",
         "سلطة جمارك الدولة العضو المستوردة. حدّد أرمينيا أو بيلاروس أو كازاخستان أو قيرغيزستان أو روسيا أولاً."),
        ("Member-state authorised and verification bodies require current designation. The Eurasian Economic Commission exchanges details.",
         "يتطلب تحديد جهات الإصدار والتحقق في الدولة العضو إخطاراً سارياً. تتبادل اللجنة الاقتصادية الأوراسية المعلومات."),
        "EPA · Arts. 3.1, 3.20–3.25, Ch. 3 cooperation and Art. 4.1 · pp. 456, 464–468, 472, 487",
        "https://eec.eaeunion.org/upload/medialibrary/55b/ql3zzje0crbhq1dftfp6kls8w5rv7pnp/EAEU_UAE-EPA-for-website.pdf#page=472",
        issuer=("A designated authorised body issues certificates. The Ministry of Economy or successor exchanges notices. Verify the actual designation.",
                "تصدر الشهادات جهة مخوّلة معيّنة. تتبادل وزارة الاقتصاد أو من يخلفها الإخطارات. تحقق من التعيين الفعلي.")),
    "UAE-CD": _row(
        ("General Directorate of Customs and Excise, DR Congo", "الإدارة العامة للجمارك والمكوس في جمهورية الكونغو الديمقراطية"),
        ("Ministry of Finance or another notified agency", "وزارة المالية أو جهة أخرى مبلّغ عنها"),
        "CEPA · Arts. 2.1, 3.1 and 3.21–3.25 · pp. 8, 276, 285–286",
        _TRADE + "uae-drc_cepa_eng#page=276",
        issuer=("Ministry of Foreign Trade or another notified agency", "وزارة التجارة الخارجية أو جهة أخرى مبلّغ عنها")),
}


def authority(corridor: str):
    if corridor not in _ROUTES:
        raise ValueError("No verified role map for this corridor. Check the agreement and current notifications.")
    return {"corridor": corridor, "destination": TREATIES[corridor].partner_name, "checked": CHECKED,
            "direction": "UAE_EXPORT", "limits": _BOUNDARY, "common": _COMMON, **_ROUTES[corridor]}


def directory():
    return [authority(corridor) for corridor in TREATIES]


def material_notes(corridor, row, *, policy=None, sources=()):
    """Context for a shared input. These references explain the screen, never certify a source."""
    parts = []

    def add(reference, url, en, ar):
        parts.append({"reference": reference, "url": url, "en": en, "ar": ar})

    if policy:
        links = review_locators(corridor, policy, sources)

        def cite(field, en, ar):
            if item := links.get(field):
                if item["locator_basis"] == "review_annotation":
                    en = "Page located during this review in the recorded document. " + en
                    ar = "حُدّدت الصفحة أثناء هذه المراجعة في الوثيقة المسجّلة. " + ar
                parts.append({**item, "en": en, "ar": ar})

        cite("origin", "Check the recorded manufacturing operation and the product rule. A supplier address is insufficient.",
             "راجع عملية التصنيع المسجّلة وقاعدة المنتج. لا يكفي عنوان المورّد لإثبات المنشأ.")
        if row.get("origin_country") == policy.get("country"):
            if policy.get("bilateral"):
                cite("cumulation", "Check the material’s own originating status and the conditions for cumulation.",
                     "راجع منشأ المادة ذاتها وشروط التراكم.")
            else:
                cite("cumulation", "This screen gives no automatic credit for cumulation.",
                     "لا يحتسب الفحص التراكم تلقائياً.")
        packing = row.get("packaging_role")
        if packing in {"retail", "transport"}:
            treatment = policy.get("retail_value" if packing == "retail" else "transport")
            if corridor == "UAE-JO":
                cite(packing, "Simple packing is insufficient. Obtain the treatment of this packaging before relying on any exclusion.",
                     "لا تكفي التعبئة البسيطة. أكّد معاملة هذا الغلاف قبل الاستناد إلى أي استبعاد.")
            elif treatment == "review":
                cite(packing, "Confirm the classification and treatment of the packaging with the authority.",
                     "أكد تصنيف العبوة ومعاملتها مع الجهة المختصة.")
            elif packing == "transport":
                cite(packing, "Check that the packing is used for shipment and is separate from the retail packaging.",
                     "تحقّق من أن التغليف مخصّص للشحن ومنفصل عن عبوة التجزئة.")
            else:
                cite(packing, "Check classification with the finished product. Value and tariff-shift tests can treat retail packs differently.",
                     "تحقّق من تصنيف العبوة مع المنتج النهائي. قد تختلف معاملة عبوة التجزئة بين اختبار القيمة وتغيّر التصنيف.")
        if row.get("is_indirect_material"):
            cite("indirect", "Confirm the classification and treatment of the indirect input.",
                 "تحقق من تصنيف المدخل غير المباشر ومعاملته.")
        return parts
    if corridor == "UAE-IN":
        source = _TRADE + "final_agreement_uae_india_cepa#page="
        add("Arts. 3.1–3.2 · pp. 28–30", source + "28",
            "Check the input’s own origin. Undetermined inputs count against the value test. Verify final production and Annex 3B.",
            "تحقق من منشأ المدخل نفسه. تُحتسب المدخلات مجهولة المنشأ ضد نسبة القيمة. راجع الإنتاج النهائي والملحق 3ب.")
        if row.get("origin_country") == "IN":
            add("Art. 3.7 · p. 32", source + "32",
                "Cumulation requires originating material and production beyond minimal operations.",
                "يتطلب التراكم مادة ذات منشأ وإنتاجاً يتجاوز العمليات البسيطة.")
        if row.get("packaging_role") in {"retail", "transport"}:
            add("Art. 3.8 · pp. 32–33", source + "32",
                "Retail packs classified with the goods enter the value test but can be disregarded for tariff shift. Exclude transport-only packing.",
                "يدخل تغليف التجزئة المصنَّف مع السلعة في حساب القيمة ويمكن استبعاده من اختبار تغيّر البند. يُستبعد تغليف النقل فقط.")
        if row.get("is_indirect_material"):
            add("Art. 3.10 · p. 33", source + "33",
                "Indirect materials are neutral in the value test.",
                "تُعامل المواد غير المباشرة بصورة محايدة في حساب القيمة.")
    elif corridor == "UAE-AU":
        add("Arts. 3.2, 3.4, 3.7 · Annex 3A", AUSTRALIA_CHAPTER,
            "Check production and the applicable rule for the product. A stated country alone cannot prove origin.",
            "راجع الإنتاج وقاعدة المنتج المنطبقة. ذكر البلد وحده لا يثبت المنشأ.")
        if row.get("origin_country") == "AU":
            add("Art. 3.5", AUSTRALIA_CHAPTER, "Accumulation requires an originating input.",
                "يتطلب التراكم مدخلاً ذا منشأ.")
        if row.get("packaging_role") in {"retail", "transport"}:
            add("Arts. 3.10, 3.12", AUSTRALIA_CHAPTER,
                "Check the classification of retail packaging before applying the value and tariff tests. Exclude shipment packing.",
                "تحقق من تصنيف تغليف التجزئة قبل تطبيق اختباري القيمة والبند. يُستبعد تغليف الشحن.")
        if row.get("is_indirect_material"):
            add("Art. 3.8", AUSTRALIA_CHAPTER, "Use the recorded cost of indirect materials treated as originating.",
                "تُستخدم التكلفة المسجّلة للمواد غير المباشرة التي تُعامل كمواد ذات منشأ.")
    return parts
