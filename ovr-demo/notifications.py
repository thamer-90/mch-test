"""Workflow labels and bilingual, minimum-data email notices."""
STAGES = {
    "intake": ("التقييم الأولي وقبول البلاغ - إدارة المخاطر", "Initial assessment and acceptance - Risk Management"),
    "assessment": ("مراجعة وتقييم رئيس قسم المبلّغ", "Review and assessment by the reporter’s direct manager"),
    "review": ("المراجعة والتدقيق - إدارة المخاطر", "Review and verification - Risk Management"),
    "response": ("إفادة القسم المستجيب وخطة منع التكرار", "Responding department and prevention plan"),
    "feedback": ("مراجعة التعليقات", "Feedback Review"),
    "closed": ("الإغلاق", "Close"),
    "rejected": ("مرفوض", "Rejected"),
    "returned": ("مسترجع", "Returned"),
}
PROCEED = ("الرجاء استكمال إجراءات البلاغ وتعبئة البيانات المطلوبة.",
           "Please proceed with the required actions and complete the necessary information.")
INTRO = {
    "receipt": ("تم إرسال بلاغ جديد من قبلكم إلى قسم إدارة المخاطر.", "A new report has been submitted by you to the Risk Management Department."),
    "intake": ("تم إرسال بلاغ جديد إليكم.", "A new report has been submitted to your department."),
    "assessment": ("تم قبول البلاغ من قسم إدارة المخاطر.", "The report has been accepted by the Risk Management Department."),
    "response": ("تم إرسال بلاغ إلى إدارتكم من قبل إدارة المخاطر.", "A report has been forwarded to your department by the Risk Management Department."),
    "ready": ("تم تعبئة جميع نقاط البلاغ. الرجاء استكمال الإجراءات وإغلاق البلاغ.", "All report items have been completed. Please complete the required procedures and close the report."),
    "closed": ("تم الانتهاء من الإجراءات وإغلاق البلاغ.", "All procedures have been completed, and the report has been closed."),
    "rejected": ("تم رفض البلاغ. يمكنك الاطلاع على السبب داخل المنصة.","Your report has been rejected. Sign in to view the reason."),
    "returned": ("تم إرجاع البلاغ إليكم للمراجعة.", "The report has been returned to you for review."),
}

def content(event, report, department, timestamp, url):
    stage = {"receipt":"intake","ready":"feedback"}.get(event,event)
    status = {"receipt":"مفتوح | Open","closed":"مغلق | Closed","returned":"مسترجع | Returned","rejected":"مرفوض | Rejected"}.get(event,"في تقدم | In Progress")
    lines = [INTRO[event]] if event in INTRO else []
    if event in ("intake","assessment","review","response","feedback"):
        lines.append(PROCEED)
    text = "\n".join(line[0] for line in lines)+"\n"+"\n".join(line[1] for line in lines)
    return (text+"\n\nرقم البلاغ | Report No.:\n"+report+
            "\n\nحالة البلاغ | Report Status:\n"+status+
            "\n\nمرحلة البلاغ في المسار | Workflow Stage:\n"+"\n".join(STAGES[stage])+
            "\n\nالقسم المُبلّغ | Reporting Department:\n"+" | ".join(department)+
            "\n\nالتاريخ والوقت | Date and Time:\n"+timestamp.strftime("%d-%m-%Y %I:%M %p")+" (UTC+03:00)\n\n"+url)
