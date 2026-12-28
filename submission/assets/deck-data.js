// Native PowerPoint export. Slide text and source links for the web reader.
window.OriginBridgeSlides=[
  {
    "title": "Dubai to Mumbai",
    "section": "OriginBridge",
    "copy": [
      "OriginBridge",
      "Can one bottle change the duty on a shipment?",
      "Aaron Bost, Cylentis AI"
    ],
    "links": []
  },
  {
    "title": "A supplier search before the order is locked",
    "section": "What the business does",
    "copy": [
      "A supplier search before\nthe order is locked",
      "OriginBridge helps forwarders test a local supplier against the UAE–India trade agreement, or CEPA.",
      "SAMPLE ORDER    /    SERUM TO MUMBAI",
      "AED 650,000",
      "The formula stays fixed. The bottle can change if it arrives within 12 days."
    ],
    "links": [
      [
        "Open the shipment",
        "/"
      ],
      [
        "Review the editable cost sheet",
        "/static/OriginBridge-shipment.xlsx"
      ]
    ]
  },
  {
    "title": "Who pays for the switch?",
    "section": "The problem",
    "copy": [
      "Who pays for the switch?",
      "The factory has 30.97% local value against a 35% threshold. Bottles with documented UAE origin could close the AED 25,000 gap.",
      "INDIAN IMPORTER",
      "DUBAI FACTORY",
      "AED 143,000",
      "AED 8,850",
      "Possible duty relief on an assumed customs value of AED 650,000.",
      "Extra cost of the bottles that can arrive on time.",
      "If the importer covers that cost, it could keep AED 134,150.",
      "Sample only. Assumes 20% duty falls to zero, a 10% surcharge on duty and unchanged values. Recheck all terms before relying on relief."
    ],
    "links": [
      [
        "India, tariff line 3950",
        "https://www.commerce.gov.in/files/2025-04/Chapter-2-Annex-2A-Copy-of-India-UAE-CEPA-Final-Offer-to-UAE-Schedule-of-Tariff-Concessions-As-shared-on-20.12.21-1045AM.pdf#page=72"
      ],
      [
        "Origin rule",
        "https://www.commerce.gov.in/files/2025-04/Chapter-3-Annex-3B.pdf#page=4"
      ],
      [
        "2026 notification, item 3615",
        "https://egazette.gov.in/WriteReadData/2026/271472.pdf#page=515"
      ]
    ]
  },
  {
    "title": "I’d start with a customs desk in Jebel Ali",
    "section": "Customer and market",
    "copy": [
      "I’d start with a customs desk in Jebel Ali",
      "A documentation lead checks costs and deadlines. The forwarding firm’s director decides whether to pay for a private installation.",
      "TAM · 474 · Distinct UAE names in FIATA’s directory · AED 71.1m ceiling",
      "SAM · 41 · Dubai addresses citing Jebel Ali or JAFZA · AED 6.15m ceiling",
      "SOM · 1 · First-year paid account target · AED 150,000 annual rate",
      "One directory gives an upper bound for prospecting. I still need to check India volumes, access to costs and willingness to pay."
    ],
    "links": [
      [
        "FIATA UAE directory",
        "https://fiata.org/directory/ae/"
      ],
      [
        "Count method and price assumptions",
        "https://github.com/CylentisAI/originbridge/blob/main/docs/evidence.md#market"
      ]
    ]
  },
  {
    "title": "What happens when the first quote fails?",
    "section": "Working demo",
    "copy": [
      "What happens when the first quote fails?",
      "Sample shipment and simulated quotes. Silent demo with English captions. No messages sent.",
      "Cost sheet, origin check, approve A, check the PDF, approve B, review and seal. A missing or expired declaration stops the review."
    ],
    "links": [
      [
        "Download MP4",
        "assets/OriginBridge_Demo.mp4"
      ],
      [
        "Captions",
        "assets/OriginBridge_Demo.vtt"
      ]
    ]
  },
  {
    "title": "Who can make each decision?",
    "section": "Architecture and safety",
    "copy": [
      "Who can make each decision?",
      "The agent chooses the next supplier. A person authorises each simulated request and the final review.",
      "01",
      "Read",
      "Cost sheet or note",
      "XLSX, CSV or text",
      "02",
      "Check",
      "Origin and tariff",
      "Dated local rules",
      "03",
      "Choose",
      "Rank cost and days",
      "Approve request",
      "04",
      "Recheck",
      "Parse the reply PDF",
      "Hold or try again",
      "05",
      "Seal",
      "Approve the file",
      "PDF and signed record",
      "A local TF-IDF nearest-neighbour model directs English and Arabic questions to read-only tools. Unclear requests get a question back.",
      "Redacted data only. The server stores cases by session in SQLite for up to 24 hours. Users can delete them. No app-level encryption at rest."
    ],
    "links": [
      [
        "View the planner",
        "https://github.com/CylentisAI/originbridge/blob/main/cepa/agent_runtime.py"
      ],
      [
        "Inspect the language model",
        "https://github.com/CylentisAI/originbridge/blob/main/cepa/intent.py"
      ]
    ]
  },
  {
    "title": "The quote that exposed a mistake",
    "section": "Measured performance",
    "copy": [
      "The quote that exposed a mistake",
      "PRICE VALIDITY",
      "BANK LIMIT",
      "QUOTED DELIVERY",
      "7 days",
      "12 days",
      "18 days",
      "The old parser treated seven days as delivery. The new check separates the dates and rejects this offer.",
      "45 of 45 · Pre-set internal checks · Rules, rates, quotes and decisions",
      "65 of 66 · Development questions · Tool chosen correctly, one clarification",
      "289 ms · Median of 30 local runs · One case, 3 simulated approvals",
      "No broker baseline or paid AI calls. Estimated hosting at scale is AED 2.14 per review."
    ],
    "links": [
      [
        "Rerun the checks",
        "/?view=tests"
      ],
      [
        "Question log",
        "https://github.com/CylentisAI/originbridge/blob/main/results/routing-2026-12-28.json"
      ],
      [
        "Timing log",
        "https://github.com/CylentisAI/originbridge/blob/main/results/journey-2026-12-28.json"
      ]
    ]
  },
  {
    "title": "The maths works. The records disagree.",
    "section": "Problem evidence",
    "copy": [
      "The maths works. The records disagree.",
      "A 2025 show cause notice from Mundra Customs questioned whether the declared yarn matched the fabric tested. The allegation inspired this exercise.",
      "RECONSTRUCTED FILE    /    SAME COSTS AND ORIGIN ASSUMPTIONS",
      "Nylon · Polyester · 52.63% · Hold for review",
      "Nylon · Nylon · 52.63% · Preliminary pass",
      "Try both reports",
      "Who has tested it?",
      "No broker trial or purchase commitment yet. I used two hand-labelled fields from the notice and fictional shipment details."
    ],
    "links": [
      [
        "Replay the discrepancy",
        "/?view=notice"
      ],
      [
        "Mundra notice 42, paragraph 46",
        "https://gujaratcustoms.gov.in/juridictional_commissionerate/public/storage/pdfs/nAFt5nq4MoqJ8wZZrqUG1oX6u9a9ul4mn9FKFKZw.pdf#page=171"
      ],
      [
        "Run both cases",
        "/?view=notice"
      ],
      [
        "Government discussions on origin certificates",
        "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2195127&lang=2&reg=48"
      ]
    ]
  },
  {
    "title": "What if the cheapest supplier is late?",
    "section": "Alternatives",
    "copy": [
      "What if the cheapest supplier is late?",
      "The test is whether a second offer can meet the bank deadline and work for both parties.",
      "Email and a workbook · The broker can handle unusual terms. · Can a colleague replay the last decision?",
      "Trademo · Rechecks origin as sourcing changes. · How would the team handle a late quote?",
      "MIC · Automates supplier declarations. · How does a new price affect both parties?",
      "OriginBridge · Ranks alternatives against a deadline. · Will the desk accept the proposed trade?",
      "I’d build on the open code with reviewed local rules and each desk’s approved suppliers and past decisions."
    ],
    "links": [
      [
        "Trademo qualification",
        "https://www.trademo.com/global-trade-management/fta-qualification"
      ],
      [
        "MIC declarations",
        "https://www.mic-cust.com/products-services/trade-compliance-software/free-trade-agreement-management/solicitation-of-supplier-declarations/"
      ]
    ]
  },
  {
    "title": "How I’d price a private installation",
    "section": "Commercial model",
    "copy": [
      "How I’d price a private installation",
      "PROPOSED SUPPORT FEE",
      "AED 12,500",
      "Per firm each month for rule updates and support. Private setup would cost AED 60,000 to 120,000 separately.",
      "AT 100 REVIEWS A MONTH",
      "AED 125",
      "Support fee per review, before setup or staff time. The desk must cover that fee through time saved or extra billings.",
      "Seven firms × 12 months = AED 1.05m in support. At 8,400 reviews, an annual budget of AED 581,000 is about AED 69 per review, including AED 2.14 for hosting. Excludes founder pay, tax and overruns."
    ],
    "links": [
      [
        "Assumptions and sensitivity",
        "https://github.com/CylentisAI/originbridge/blob/main/docs/evidence.md#economics"
      ]
    ]
  },
  {
    "title": "How I’d win the first desk",
    "section": "First customers",
    "copy": [
      "How I’d win the first desk",
      "I’d approach the operations director directly. We would test one closed file without seeing the desk’s original decision.",
      "01",
      "Qualify the account",
      "Find the person who approves origin reviews. Confirm India volume and access to costs.",
      "02",
      "Run ten closed files",
      "Time both methods against the reviewer’s original decision. Log every correction.",
      "03",
      "Ask for a paid trial",
      "Agree on price. Check who uses it again without my help after 30 days.",
      "Three prospects from FIATA are Al-Futtaim Logistics, Badami Logistics and Bridgeway Shipping. No partnerships assumed."
    ],
    "links": [
      [
        "FIATA",
        "https://fiata.org/directory/ae/"
      ],
      [
        "Al-Futtaim",
        "https://www.aflogistics.com/en/our-services/freight-forwarding-and-customs-clearance"
      ],
      [
        "Badami",
        "https://badamilogistics.com/"
      ],
      [
        "Bridgeway",
        "https://bridgewayshipping.com/contact-us/"
      ]
    ]
  },
  {
    "title": "Before the first live shipment",
    "section": "Delivery plan",
    "copy": [
      "Before the first live shipment",
      "Now",
      "Prototype",
      "Two tariff schedules, simulated requests and a review file.",
      "Months 1–2",
      "Discovery",
      "Interview five desk leads. Agree on a test protocol with one independent trade specialist.",
      "Months 3–5",
      "Validation",
      "Replay ten cases from a willing partner. Stop on any missed critical hold. Repair and retest.",
      "Months 6–12",
      "Private pilot",
      "Target one paid installation after privacy, security and rule review. Measure repeat use and renewal intent.",
      "I’d fund remote discovery with my own time. A customer would fund the first build. At scale I’ve allowed AED 88,000 a year for travel."
    ],
    "links": [
      [
        "Proposed milestones",
        "https://github.com/CylentisAI/originbridge/blob/main/docs/evidence.md#trial"
      ]
    ]
  },
  {
    "title": "Aaron Bost",
    "section": "Founder",
    "copy": [
      "Aaron Bost",
      "Founder, Cylentis AI   /   Sydney, Australia",
      "I worked at GitHub and Docker. Today I build systems that help teams check evidence before they act on a claim or a payment.",
      "I lead engineering, delivery and customer research. I need a UAE trade specialist and an Indian customs reviewer to challenge the rules.",
      "Cylentis AI was a 2026 AFR BOSS Most Innovative Companies finalist."
    ],
    "links": [
      [
        "Founder profile",
        "https://www.cylentis.com/about"
      ],
      [
        "Finalist announcement",
        "https://www.cylentis.com/afr-most-innovative-2026"
      ]
    ]
  },
  {
    "title": "Bring one shipment you’ve already decided.",
    "section": "Invitation",
    "copy": [
      "Bring one shipment you’ve already decided.",
      "Introduce me to a Dubai customs desk willing to compare one redacted file with its own decision.",
      "Try the five-day case",
      "aaron@cylentis.com",
      "Aaron Bost    /    Cylentis AI"
    ],
    "links": [
      [
        "Try the five-day shipment",
        "/?days=5"
      ],
      [
        "Try OriginBridge",
        "/"
      ],
      [
        "Inspect the source",
        "https://github.com/CylentisAI/originbridge"
      ],
      [
        "Email Aaron",
        "mailto:aaron@cylentis.com"
      ]
    ]
  }
]
