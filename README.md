# استوديو عقود واجهات بايثون OpenAPI | Python OpenAPI Contract Studio

![Python OpenAPI Contract Studio](assets/banner.svg)

[![Live Demo](https://img.shields.io/badge/Live-Demo-38bdf8?style=flat-square)](https://murtaza-omr.github.io/python-openapi-contract-studio/)
[![Stars](https://img.shields.io/github/stars/Murtaza-omr/python-openapi-contract-studio?style=flat-square&color=yellow)](https://github.com/Murtaza-omr/python-openapi-contract-studio)

**▶ جرّبه الآن / Try it now:** https://murtaza-omr.github.io/python-openapi-contract-studio/

**المبرمج مرتضى · Programmer Mortada** · برمجة بايثون | Python Programming · مساعد صابونة AI 🔴 داخل المشروع

---

## العربية

أدوات فحص عقود OpenAPI مثل Spectral وPostman وOpenAPI Generator منتشرة في أمريكا وأوروبا ونادرة بالعربية. هذا الاستوديو يفعلها كاملة في متصفحك، على مواصفتك الحقيقية: مواصفتك وبيانات عقدك تبقى على جهازك (آخر مواصفة تُحفظ في متصفحك وتُحذف بزر «مسح»)، وأسئلة صابونة العامة فقط تُرسل إلى موقع صابونة.

### ماذا يفعل فعلياً؟
- **لوحة تحكم بارزة:** درجة صحة عقد شفافة (تبدأ 100، خطأ −6 / تحذير −2 / ملاحظة −0.5)، مسارات وعمليات ومخططات، نسب التوثيق والأمان وردود الخطأ، ورسوم متحركة حسب الطريقة والوسم — كلها محسوبة من مواصفتك.
- **كشف أخطاء العقد:** `operationId` مفقود/مكرر، معاملات مسار غير معلنة أو زائدة، مراجع `$ref` محلية مكسورة، غياب ردود نجاح 2xx أو خطأ 4xx/5xx، عمليات كتابة بلا أمان، `requestBody` بلا مخطط، مخططات بلا نوع.
- **مستكشف عمليات:** بحث وفلترة بالطريقة، ونقر أي عملية يعرض معاملاتها وخصائص مخطط الطلب والردود.
- **توليد كود بايثون حقيقي:** عميل `requests` بأنواع من مخططك (`client.py`)، هيكل FastAPI بنفس المسارات ورموز الحالة (`app.py`)، واختبارات pytest عقدية (`test_contract.py`). التوكن من متغير بيئة `API_TOKEN` — لا سرّ في الكود أبداً.
- **كشف كسر التوافق:** قارن نسخة قديمة بالجديدة — عمليات/ردود/خصائص محذوفة، معاملات صارت مطلوبة، أنواع تغيّرت.
- **تصدير:** تقرير JSON وقائمة مشاكل CSV وتقرير مقارنة JSON.
- **مساعد صابونة AI 🔴:** كرة حمراء عيونها تتبع مؤشرك، يجيب عن مشروعك وبيانات عقدك الحالية محلياً، والأسئلة العامة عبر موقع صابونة — دون أي مفتاح API منك.
- ثنائي اللغة عربي RTL / إنجليزي LTR، تصميم زجاجي حديث بأنيميشن خفيف، يعمل على الهاتف.

### طريقة الاستخدام خطوة بخطوة
1. احصل على JSON مواصفتك: من FastAPI على `/openapi.json`، أو صدّرها من Swagger Editor/Postman.
2. الصقها أو ارفع ملفها ثم اضغط «حلّل العقد» (أو «جرّب مثالاً» — مثال معلَن فيه أخطاء مقصودة).
3. راجع درجة الصحة ولوحة التحكم والمشاكل، وفلترها بالخطورة.
4. انقر أي عملية في المستكشف لفحص معاملاتها ومخططاتها.
5. من قسم توليد الكود: انسخ أو نزّل `client.py` / `app.py` / `test_contract.py`.
6. قبل إطلاق نسخة جديدة: الصق القديمة في قسم المقارنة واضغط «قارن واكشف الكسر».

### سكربت بايثون الحقيقي (CLI)
نفس التحليل من الطرفية، مناسب لـCI:
```bash
python3 openapi_studio.py analyze spec.json                 # تقرير + درجة صحة
python3 openapi_studio.py analyze spec.json --json --min-score 80   # خروج 1 إن هبطت الدرجة
python3 openapi_studio.py diff old.json new.json            # خروج 1 عند كسر توافق (يدعم --json)
# رمز الخروج 2 = ملف غير مقروء / ليس OpenAPI / إخراج غير قابل للكتابة
python3 openapi_studio.py client spec.json -o client.py     # توليد عميل requests
```

### حدود صادقة
JSON فقط (YAML غير مُحلَّل — حوّله أولاً)، المراجع الخارجية http لا تُجلَب، والأداة لا تتصل بواجهتك ولا ترسل طلبات — تحليل عقد دفاعي لواجهتك أنت فقط.

---

## English

OpenAPI contract tooling like Spectral, Postman and OpenAPI Generator is common in the US and Europe and rare in Arabic. This studio does it all in your browser, on your real spec: your spec and contract data stay on your device (the last spec is saved in your browser and deleted by “Clear”), and only general Sabouna questions go to the Sabouna site.

### What it really does
- **Prominent dashboard:** transparent contract health score (starts at 100, error −6 / warning −2 / info −0.5), paths/operations/schemas, documented/secured/error-response percentages, animated charts by method and tag — all computed from your spec.
- **Contract error detection:** missing/duplicate `operationId`, undeclared or extra path parameters, broken local `$ref`s, missing 2xx or 4xx/5xx responses, unsecured mutating operations, schema-less `requestBody`, typeless schemas.
- **Operations explorer:** search + method filter; click any operation for its parameters and request/response schema properties.
- **Real Python code generation:** a typed `requests` client (`client.py`), a FastAPI stub with the same routes and status codes (`app.py`), and pytest contract tests (`test_contract.py`). Token from the `API_TOKEN` env var — never a secret in code.
- **Breaking-change detection:** diff an old version against the new one — removed operations/responses/properties, parameters that became required, changed types.
- **Export:** JSON report, CSV issue list, JSON diff report.
- **Sabouna AI assistant 🔴:** a red ball whose eyes follow your pointer; answers project and live-contract questions locally, general questions via the Sabouna site — no API key from you, ever.
- Fully bilingual Arabic RTL / English LTR, modern glass design with light animation, phone-friendly.

### How to use, step by step
1. Get your spec JSON: FastAPI serves it at `/openapi.json`, or export from Swagger Editor/Postman.
2. Paste or upload it, then click “Analyze contract” (or “Try a sample” — a declared sample with intentional errors).
3. Review the health score, dashboard and issues; filter by severity.
4. Click any operation in the explorer to inspect parameters and schemas.
5. In the code section, copy or download `client.py` / `app.py` / `test_contract.py`.
6. Before shipping a new version, paste the old one in the diff section and click “Compare & detect breaking”.

### Real Python CLI
The same analysis in a terminal, CI-friendly:
```bash
python3 openapi_studio.py analyze spec.json
python3 openapi_studio.py analyze spec.json --json --min-score 80
python3 openapi_studio.py diff old.json new.json   # --json supported; exit 1 on breaking
python3 openapi_studio.py client spec.json -o client.py
# exit code 2 = unreadable file / not OpenAPI / unwritable output
```

### Honest limits
JSON only (YAML is not parsed — convert first), external http refs are not fetched, and the tool never calls your API or sends requests — defensive contract analysis of your own API only.

---

**Keywords:** openapi, swagger, api contract, breaking changes, python code generator, fastapi, pytest, spectral alternative, arabic rtl, المبرمج مرتضى, Programmer Mortada, Sabouna AI
