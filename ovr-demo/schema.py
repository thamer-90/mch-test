def options(source):
    return [item.split("|") for item in source.split(";")]

DEPTS = options("طوارئ الأطفال|Pediatric Emergency;طوارئ النساء والولادة|Obstetric Emergency;غرف الولادة|Labor and Delivery;العناية المركزة لحديثي الولادة|NICU;العناية المركزة للأطفال|PICU;أجنحة التنويم|Inpatient Wards;العيادات الخارجية|Outpatient Clinics;العمليات|Operating Rooms;الصيدلية|Pharmacy;المختبر|Laboratory;الأشعة|Radiology;مكافحة العدوى|Infection Control;تقنية المعلومات|Information Technology;الصيانة|Facility Maintenance;الأمن|Security")
DEPARTMENT_CODES = "per oer ldr nicu picu ward opd or phm lab rad ipc it fm sec".split()
for code, ar, en in (
    ("ped", "طب الأطفال", "Pediatrics"), ("obg", "النساء والولادة", "Obstetrics & Gynecology"),
    ("mat", "جناح تنويم النساء والولادة", "Maternity Inpatient Ward"),
    ("pwd", "جناح تنويم الأطفال", "Pediatric Inpatient Ward"),
    ("nur", "التمريض", "Nursing"), ("nb", "قسم حديثي الولادة", "Newborn Nursery"),
    ("anes", "التخدير والإفاقة", "Anesthesia & Recovery"),
    ("ps", "جراحة الأطفال", "Pediatric Surgery"), ("blood", "بنك الدم", "Blood Bank"),
    ("rt", "العلاج التنفسي", "Respiratory Therapy"), ("rehab", "التأهيل والعلاج الطبيعي", "Rehabilitation & Physiotherapy"),
    ("nut", "التغذية العلاجية", "Clinical Nutrition"), ("sw", "الخدمة الاجتماعية", "Social Work"),
    ("cssd", "التعقيم المركزي", "Central Sterile Services"), ("bio", "الهندسة الطبية", "Biomedical Engineering"),
    ("his", "المعلوماتية الصحية والأنظمة", "Health Informatics & Systems"),
    ("mr", "السجلات الطبية", "Medical Records"), ("adm", "القبول والتنويم", "Admissions"),
    ("exp", "تجربة المريض", "Patient Experience"), ("qual", "الجودة وسلامة المرضى", "Quality & Patient Safety"),
    ("occ", "الصحة المهنية", "Occupational Health"), ("sup", "الإمداد والتموين", "Supply Chain"),
    ("food", "خدمات الإعاشة", "Food Services"), ("hk", "النظافة", "Housekeeping"),
    ("lau", "المغسلة", "Laundry"), ("safe", "السلامة وإدارة الطوارئ", "Safety & Emergency Management"),
    ("hr", "الموارد البشرية", "Human Resources"), ("fin", "الشؤون المالية", "Finance"),
    ("admin", "إدارة المستشفى", "Hospital Administration"), ("edu", "التدريب والتعليم", "Training & Education"),
    ("trans", "النقل", "Transport"), ("bed", "إدارة الأسرّة", "Bed Management"),
    ("lact", "دعم الرضاعة الطبيعية", "Lactation Support"),
):
    DEPARTMENT_CODES.append(code)
    DEPTS.append([ar, en])

# Keep existing department indices stable for stored reports and account routing.
APPROVED_DEPARTMENTS = []
for code, ar, en in (
    ("his", "المعلوماتية الصحية والأنظمة", "HIS"),
    ("it", "الدعم الفني والشبكات", "IT"),
    ("fm", "الصيانة العامة", "General Maintenance"),
    ("safe", "قسم السلامة", "Safety Department"),
    ("sec", "قسم الأمن", "Security Department"),
    ("public", "الخدمات العامة", "Public Services"),
    ("trans", "الحركة", "Movement"),
    ("housing", "الإسكان", "Housing"),
    ("central", "السنترال", "Central"),
    ("lau", "المغسلة", "Laundry"),
    ("revenue", "تنمية الإيرادات", "Revenue Development"),
    ("religious", "الإرشاد الديني", "Religious Guidance"),
    ("phm", "الرعاية الصيدلية", "Pharmacy Care"),
    ("food", "خدمات التغذية", "Nutrition Services"),
    ("psych", "الخدمة النفسية", "Psychological Service"),
    ("nut", "التغذية السريرية", "Clinical Nutrition"),
    ("rad", "قسم الأشعة", "Radiology Department"),
    ("lab", "قسم المختبر وبنك الدم", "Laboratory and Blood Bank Department"),
    ("hr", "خدمات الموارد البشرية", "HR Services"),
    ("attendance", "انتظام دوام الموظفين", "Staff Regularity"),
    ("contract", "التعاقد والتشغيل الذاتي", "Contracting and Self-employment"),
    ("edu", "الشؤون الأكاديمية والتدريب", "Academic Affairs and Training"),
    ("obg", "قسم النساء والولادة", "Obstetrics and Gynecology Department"),
    ("icu", "قسم العناية المركزة كبار", "Intensive Care Department"),
    ("nicu", "قسم عناية حديثي الولادة", "Newborn Intensive Care Department"),
    ("anes", "قسم التخدير", "Department of Anesthesiology"),
    ("ambulance", "قسم الإسعاف والطوارئ", "Ambulance and Emergency Department"),
    ("reports", "التقارير", "Reports"),
    ("stats", "الإحصاء", "Statistics"),
    ("medicalcoord", "التنسيق الطبي وأهلية العلاج", "Medical Coordination and Treatment Eligibility"),
    ("patientservices", "خدمات المرضى", "Patient Services"),
    ("pregnursing", "تمريض قسم الحوامل", "Pregnancy Department Nursing"),
    ("ldr", "تمريض قسم كشك الولادة", "Delivery Room Nursing"),
    ("or", "تمريض قسم العمليات", "Operations Nursing"),
    ("postopnursing", "تمريض قسم ما بعد العمليات", "Post-operative Department Nursing"),
    ("ernursing", "تمريض قسم الطوارئ", "Emergency Department Nursing"),
    ("director", "مكتب المدير", "Director Office"),
    ("clinicalreview", "المراجعة الإكلينيكية", "Clinical Review"),
    ("legal", "الشؤون القانونية والالتزام", "Legal Compliance"),
    ("ipc", "مكافحة العدوى", "Infection Control"),
    ("communications", "التواصل المؤسسي", "Corporate Communication"),
    ("kpls", "قسم تطوير ومتابعة الأنظمة (برنامج أداء KPLS)", "Development and Follow-up Department (KPLS Performance Program)"),
    ("qual", "قسم الجودة", "Quality Department"),
    ("medwarehouse", "المستودعات الطبية", "Medical Warehouses"),
    ("pedward", "قسم تنويم جراحة الأطفال", "PEDIA SURGERY WARD"),
    ("picu", "عناية الأطفال", "PICU"),
    ("per", "طوارئ الأطفال", "PEDIA EMERGENCY"),
    ("pediaoutpatient", "العيادات الخارجية للأطفال", "Pedia Outpatient Department"),
    ("nb", "قسم الحضانة", "Neonatal Department"),
    ("lact", "قسم الرضاعة الطبيعية", "Breastfeeding"),
    ("virtual", "العيادات الافتراضية", "VIRTUAL CLINIC"),
    ("daysurgery", "جراحة اليوم الواحد", "DAY SURGERY WARD"),
    ("dental", "قسم الأسنان", "Dental Department"),
    ("ps", "قسم جراحة الأطفال - doctor", "Pediatric Surgery Department - Doctor"),
    ("oer", "قسم طوارئ النساء - doctor", "Obstetric Emergency Department - Doctor"),
    ("pederdoctor", "قسم طوارئ الأطفال - doctor", "Pediatric Emergency Department - Doctor"),
    ("ped", "برنامج طب الأطفال", "Pediatrics Program"),
    ("medical", "قسم باطنية", "MEDICAL"),
    ("pedopd", "عيادات الأطفال (OPD)", "Pediatric Clinics (OPD)"),
    ("ent", "قسم الأنف والأذن والحنجرة", "ENT"),
):
    if code not in DEPARTMENT_CODES:
        DEPARTMENT_CODES.append(code)
        DEPTS.append([ar, en])
    index = DEPARTMENT_CODES.index(code)
    DEPTS[index] = [ar, en]
    APPROVED_DEPARTMENTS.append(index)

MCH_DIRECTORY = (
    ("pediaoutpatient", "قسم العيادات الخارجية للأطفال", "Pediatric Outpatient Department"),
    (None, "تمريض قسم العيادات الخارجية للنساء", "Obs&Gyn OP Nursing Department"),
    (None, "تمريض وحدة العناية المركزة لحديثي الولادة", "Neonatal Intensive Care Unit (NICU) Nursing"),
    (None, "تمريض قسم طوارئ النساء", "Obs&Gyn Emergency Department Nursing"),
    (None, "تمريض جناح باطنة الأطفال", "Pediatric Medical Ward Nursing"),
    (None, "تمريض قسم طوارئ الأطفال", "Pediatric Emergency Department Nursing"),
    ("lab", "قسم المختبر وبنك الدم", "Laboratory and Blood Bank Department"),
    (None, "تمريض وحدة العناية المركزة للأطفال", "Pediatric Intensive Care Unit (PICU) Nursing"),
    ("rad", "قسم الأشعة", "Radiology Department"),
    (None, "مكتب خدمات التمريض", "Nursing Services Office"),
    (None, "الإدارة الطبية لأقسام أطباء النساء", "Medical Administration – Obs&Gyn Departments"),
    (None, "الإدارة الطبية لأقسام أطباء الأطفال", "Medical Administration – Pediatrics Departments"),
    ("ldr", "تمريض جناح غرفة الولادة (الكشك)", "Labor and Delivery Ward Nursing"),
    (None, "تمريض جناح ما بعد الولادة الطبيعية", "Post-(SVD) Ward Nursing"),
    (None, "تمريض جناح جراحة الأطفال", "Pediatric Surgical Ward Nursing"),
    (None, "تمريض جناح أمراض النساء", "Gynecology Ward Nursing"),
    (None, "تمريض جناح ما بعد الولادة القيصرية", "Post-(CS) Ward Nursing"),
    (None, "تمريض العناية المركزة للكبار", "Adult Intensive Care Unit (ICU) Nursing"),
    (None, "تمريض قسم الكلى للأطفال", "Pediatric Nephrology Department Nursing"),
    ("pederdoctor", "أطباء قسم طوارئ الأطفال", "Pediatric Emergency Department Doctors"),
    ("pregnursing", "تمريض جناح ما قبل الولادة", "Antenatal Ward Nursing"),
    ("or", "تمريض جناح غرفة العمليات", "Operating Room Nursing"),
    ("phm", "قسم الصيدلية", "Pharmacy Department"),
    ("bed", "قسم إدارة الأسرة", "Bed Management Department"),
    (None, "تمريض قسم العيادات الخارجية للأطفال", "Pediatric OP Department Nursing"),
    (None, "تمريض وحدة الرعاية النهارية", "Day Care Unit Nursing"),
    ("rehab", "قسم التأهيل والعلاج الطبيعي", "Rehabilitation and Physiotherapy Department"),
    (None, "أطباء قسم التخدير", "Anesthesia Department Doctors"),
    (None, "تمريض جناح حضانة حديثي الولادة", "Newborn Nursery Ward Nursing"),
    ("exp", "قسم تجربة المريض", "Patient Experience Department"),
    (None, "أطباء وحدة العناية المركزة لحديثي الولادة", "Neonatal Intensive Care Unit (NICU) Doctors"),
    ("virtual", "قسم العيادات الافتراضية", "Virtual Clinics Department"),
    ("revenue", "قسم الموارد الذاتية وتنمية الإيرادات", "Self Resources and Revenue Development Department"),
    ("ipc", "قسم مكافحة العدوى", "Infection Control Department"),
    (None, "أطباء قسم أسنان الأطفال", "Pediatric Dentistry Department Doctors"),
    ("cssd", "قسم التعقيم المركزي", "Central Sterile Services Department (CSSD)"),
    ("hr", "قسم الموارد البشرية", "Human Resources Department"),
    (None, "تمريض جناح جراحة اليوم الواحد", "Day Surgery Ward Nursing"),
    (None, "أطباء قسم باطنية النساء", "Internal Medicine Department Doctors"),
    ("nut", "قسم التغذية العلاجية", "Clinical Nutrition Department"),
    ("ps", "أطباء قسم جراحة الأطفال", "Pediatric Surgery Department Doctors"),
    (None, "إدارة التقنية والتحول الرقمي", "Information Technology and Digital Transformation Management"),
    ("his", "قسم المعلوماتية الصحية والأنظمة", "Health Informatics and Systems Department"),
    (None, "قسم المطبخ", "Kitchen Department"),
    (None, "أطباء وحدة العناية المركزة للأطفال", "Pediatric Intensive Care Unit (PICU) Doctors"),
    (None, "قسم التثقيف الصحي", "Health Education Department"),
    ("qual", "إدارة الجودة", "Quality Management"),
    ("it", "الدعم الفني والشبكات", "Technical Support and Networking"),
    (None, "وحدة الاستعداد والتخطيط للطوارئ بالمستشفى", "Hospital Emergency Preparedness and Planning Unit (HEPPU)"),
    ("mr", "قسم السجلات الطبية", "Medical Records Department"),
    (None, "قسم الإحالات والتنسيق", "Referral and Coordination Department"),
    ("sw", "قسم الخدمة الاجتماعية", "Social Services Department"),
    (None, "أطباء قسم السكر والغدد الصماء للأطفال", "Pediatric Endocrinology and Diabetes Department Doctors"),
    ("rt", "قسم العلاج التنفسي", "Respiratory Therapy Department"),
    (None, "قسم مراقبة المخزون", "Inventory Control Department"),
    ("religious", "قسم التوجيه الديني", "Religious Guidance Department"),
    (None, "قسم العيادات الخارجية للنساء", "Obs&Gyn Outpatient Department"),
    ("edu", "قسم الشؤون الأكاديمية والتدريب", "Academic Affairs and Training Department"),
    (None, "قسم شؤون المرضى والتقارير الطبية", "Patient Affairs and Medical Reports Department"),
    (None, "قسم الصحة العامة", "Public Health Department"),
    ("stats", "قسم الإحصاء الطبي", "Medical Statistics Department"),
    (None, "قسم الصيانة الطبية", "Biomedical Maintenance Department"),
    (None, "قسم التوثيق الإكلينيكي", "Clinical Documentation (CDI) Department"),
    (None, "قسم الإمداد والتموين الطبي", "Medical Supply and Procurement Department"),
    (None, "قسم تنسيق العمليات", "Operating Room Coordination Department"),
    (None, "قسم التواصل الداخلي", "Internal Communications Department"),
    ("fm", "قسم التشغيل والصيانة", "Operations and Maintenance Department"),
    (None, "الإدارة الطبية في المستشفى", "Hospital Medical Administration"),
    (None, "أطباء وحدة العناية المركزة للكبار", "Adult Intensive Care Unit (ICU) Physicians"),
    ("director", "مكتب مدير المستشفى", "Hospital Director's Office"),
    (None, "قسم الأمن والسلامة", "Security and Saftey Department"),
    (None, "قسم الطب النفسي", "Psychiatry Department"),
    (None, "قسم الشؤون الهندسية", "Engineering Affairs Departmetn"),
    ("medicalcoord", "قسم التنسيق الطبي", "Medical Coordination Department"),
    (None, "الإدارة المناوبة", "Duty Management"),
    (None, "قسم الرعاية المنزلية", "Home Health Care Department"),
)

CATEGORIES = options("مكافحة العدوى|Infection Control;الصحة المهنية|Occupational Health;النظافة|Housekeeping;العلاج الوريدي|Intravenous;إصابات الضغط|Pressure Injury;سلامة الجلد|Skin Integrity;الأدوية|Medication;التواصل|Communication;السقوط|Falls;العلاج الإشعاعي|Radiation Treatment;المخاض والولادة|Labor and Delivery;الإمداد|Supply Chain;المغسلة|Laundry;الأحداث الجسيمة|Sentinel Events;الأمن|Security;السلوك|Behavior;الموظفون|Staff Issues;إدارة رعاية المريض|Patient Care Management;المختبر|Laboratory;الإجراءات|Procedural;الأجهزة الطبية|Medical Equipment;صيانة المرافق|Facility Maintenance;البيئة والسلامة|Environment and Safety;الإقامة|Accommodation;تقنية المعلومات|Information Technology;التصوير الطبي والتشخيص|Medical Imaging and Diagnostics;خدمات الطعام|Food Service;التغذية السريرية|Clinical Nutrition;الهوية والتوثيق والموافقة|ID / Documentation / Consent")
TYPES = options("حادثة|Incident;حدث جسيم|Sentinel Event;حدث واجب الإبلاغ|Reportable Event;حادثة وشيكة|Near Miss;ظرف غير آمن|Unsafe Condition")
FACTORS = options("عوامل المريض|Patient;المهام والتقنية|Task and Technology;الفرد والموظف|Individual Staff;الفريق|Team;بيئة العمل|Work Environment;الإدارة والتنظيم|Organization and Management;السياق المؤسسي|Institutional Context")
YN = options("نعم|Yes;لا|No")
YNA = YN + [["لا ينطبق","N/A"]]
IMPACT = options("ضئيل|Negligible;طفيف|Minor;متوسط|Moderate;جسيم|Major;كارثي|Catastrophic")
LIKELIHOOD = options("نادر|Rare;غير محتمل|Unlikely;ممكن|Possible;محتمل|Likely;شبه مؤكد|Almost Certain")
AUDIENCE = options("الأطفال|Pediatrics;حديثو الولادة|Neonates")

def field(key, ar, en, kind="text", choices=None, required=True):
    return dict(key=key, label=[ar,en], kind=kind, choices=choices, required=required)

def section(ar, en, *fields):
    return dict(label=[ar,en], fields=fields)

def sign():
    return [field("name","الاسم","Name"),field("title","المسمى الوظيفي","Professional title"),field("badge","الرقم الوظيفي","Badge number","digits"),field("signature","التوقيع الكتابي","Typed signature"),field("date","التاريخ","Date","date")]

def feedback(ar,en, signed=True):
    return section(ar,en,field("shared","تمت مشاركة الرد","Feedback shared","select",YN),field("satisfied","الرد مرضٍ","Feedback satisfactory","select",YN),field("comments","الملاحظات","Comments","area",required=False),*(sign() if signed else []))

SECTIONS = {
 1: section("وقت الحدث وموقعه","Event time and location",field("date","تاريخ ووقت الحدث","Event date and time","datetime-local"),field("discovery","وقت اكتشاف الحدث","Discovery date and time","datetime-local"),field("location","موقع الحدث","Event location"),field("reporting","القسم المُبلّغ","Reporting department","select",DEPTS),field("responding","القسم المعني بالرد","Responding department","select",DEPTS),field("involved","الأقسام الأخرى المعنية","Other involved departments","multi",DEPTS,False)),
 2: section("بيانات الشخص المعني","Involved person details",field("setting","الصفة","Person type","select",options("منوّم|Inpatient;مراجع|Outpatient;موظف|Employee;زائر|Visitor;أخرى|Other"),False),field("name","اسم الشخص المعني","Involved person’s name",required=False),field("mrn","رقم الملف الطبي","Medical record number","digits",required=False),field("employee_department","قسم الموظف","Employee department",required=False),field("employee_number","الرقم الوظيفي","Employee number","digits",required=False),field("dob","تاريخ الميلاد","Date of birth","date",required=False),field("gender","الجنس","Gender","select",options("ذكر|Male;أنثى|Female"),False)),
 3: section("نوع البلاغ","Report type",field("type","نوع الحدث","Event type","select",TYPES)),
 4: section("الوصف الموضوعي للحدث","Factual description",field("description","وصف ما حدث","What happened","area"),field("additional","معلومات إضافية","Additional information","area",required=False)),
 5: section("معلومات المُبلّغ","Reporter details",field("anonymous","إبلاغ دون كشف الهوية","Report anonymously","check",required=False),field("name","اسم المُبلّغ","Reporter name"),field("mobile","رقم الجوال","Mobile","digits"),field("email","البريد الإلكتروني","Email","email"),field("title","المسمى الوظيفي","Professional title",required=False)),
 6: section("العلاج المُقدّم","Treatment given",field("treatment","العلاج أو الإجراء الفوري إن وجد","Treatment or immediate action if any","area",required=False)),
 7: section("الإصابة والضرر","Injury and harm",field("injury","هل حدثت إصابة؟","Did injury occur?","select",YN),field("injury_types","نوع الإصابة","Injury type","multi",options("جسدية|Physical;نفسية|Psychological"),False),field("harm","مستوى الضرر","Level of harm","select",IMPACT,False),field("medication","متعلق بالأدوية","Medication-related","check",required=False),field("med_code","تصنيف الخطأ الدوائي","Medication error category","select",[[x,x] for x in "ABCDEFGHI"])),
 8: section("إشعارات المسؤول المباشر","Notifications by person in charge",*[field(k,a,e,"select",YNA) for k,a,e in [("external","إبلاغ الأقسام أو الجهات","Departments or external bodies informed"),("kin","إبلاغ الأقارب","Next of kin informed"),("patient","إبلاغ المريض","Patient informed"),("assessment","مراجعة تقييم المخاطر","Risk assessment undertaken or reviewed")]],*sign()),
 9: section("العوامل المساهمة","Contributing factors",field("factors","اختر ثلاثة على الأكثر","Choose up to three","multi",FACTORS,False)),
 10: section("تصنيف الحدث","Event category",field("category","التصنيفات","Categories","multi",CATEGORIES),field("brief","ملخص للقسم المجيب دون معرّفات شخصية","De-identified brief for responding department","area"),field("med_code","تصنيف الخطأ الدوائي المعتمد","Approved medication error category","select",[[x,x] for x in "ABCDEFGHI"])),
 11: section("وحدة إدارة المخاطر","Risk Management Unit",field("received_24h","استُلم البلاغ خلال 24 ساعة من رفعه","Received within 24 hours of submission","select",YNA,False),field("received_10d","ورد الرد خلال 10 أيام للمستويين الأخضر والأصفر","Response received within 10 days for green and yellow incidents","select",YNA,False),field("sent_2d","أُرسل الرد للقسم المُبلِّغ خلال يومي عمل من استلام رد القسم المعني","Feedback sent to reporting department within two working days of receiving the response","select",YNA,False),field("register","أُضيفت الحادثة إلى سجل المخاطر","Incident Added to the Risk Register","select",YN),field("closed","أُغلق بلاغ OVR","OVR closed","select",YN,False),field("reply","رد إدارة المخاطر للمُبلّغ","Risk Management reply to reporter","area",required=False),field("notes","مراجعة تقييم المخاطر أو ملاحظات الإغلاق","Risk review or closure notes","area",required=False)),
 12: section("مصفوفة المخاطر","Risk matrix",field("impact","الأثر","Impact","select",IMPACT),field("likelihood","الاحتمالية","Likelihood","select",LIKELIHOOD)),
 13: section("خطة منع التكرار","Recurrence prevention plan",field("immediate","الإجراءات الفورية","Immediate actions","area"),field("planned","المتابعة المخططة","Planned follow-up","area"),*sign()),
 14: feedback("مراجعة الرد من المُبلّغ","Reporter feedback",False),
 17: section("رفض البلاغ","Report rejection",field("reason","سبب رفض البلاغ","Reason for rejection","area")),
 16: section("إرجاع البلاغ","Return report",field("reason","سبب الإرجاع للمُبلّغ","Reason shown to the reporter","area")),
 15: feedback("مراجعة الرد من المدير المباشر","Direct manager feedback"),
}
