# -*- coding: utf-8 -*-
"""
ساخت فایل PDF کارنامه با کتابخانه‌های خالص پایتون (بدون نیاز به مرورگر نصب‌شده).

چرا این روش؟
روی هاست اشتراکی (مثل cPanel) هیچ مرورگری (Edge/Chrome) نصب نیست و امکان اجرای
subprocess برای باز کردن مرورگر هم معمولاً وجود ندارد. به همین دلیل، تولید PDF
با کتابخانه‌ی خالص پایتون xhtml2pdf (بر پایه‌ی reportlab) انجام می‌شود که فقط با
`pip install` نصب می‌شود و به هیچ نرم‌افزار یا کتابخانه‌ی سیستمی (GTK، Pango،
Cairo و ...) نیاز ندارد — برای همین روی هر هاست اشتراکی لینوکسی (از جمله cPanel)
بدون دردسر کار می‌کند.

نکته‌ی فنی درباره‌ی فارسی/عربی: بر خلاف مرورگر، reportlab به‌طور خودکار حروف
فارسی را به هم نمی‌چسباند و راست‌به‌چپ نمی‌کند. برای همین هر متن فارسی قبل از
قرار گرفتن در قالب PDF، با arabic_reshaper (اتصال حروف) و python-bidi (ترتیب
راست‌به‌چپ) پردازش می‌شود.
"""
import os
import re
from io import BytesIO

from django.conf import settings
from django.template.loader import render_to_string

import arabic_reshaper
from bidi.algorithm import get_display
from xhtml2pdf import pisa


_PERSIAN_RANGE = re.compile(r'[\u0600-\u06FF]')


def fa(text):
    """
    متن فارسی/عربی را برای نمایش صحیح در PDF آماده می‌کند (اتصال حروف +
    ترتیب راست‌به‌چپ). روی متن‌های خالی یا غیرفارسی (اعداد انگلیسی و...)
    بی‌خطر است و تغییری در آن‌ها نمی‌دهد.
    """
    if text is None:
        return ''
    text = str(text)
    if not _PERSIAN_RANGE.search(text):
        return text
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def _font_path(filename):
    return os.path.join(settings.BASE_DIR, 'karname', 'static', 'fonts', filename)


def _link_callback(uri, rel):
    """
    xhtml2pdf مسیرهای نسبی (static/media) را نمی‌شناسد؛ این تابع هر مسیری که
    در تگ‌های <img> یا @font-face استفاده شده را به مسیر واقعی فایل روی دیسک
    تبدیل می‌کند.
    """
    if uri.startswith('file://') or os.path.isabs(uri):
        return uri.replace('file://', '')

    if uri.startswith(settings.STATIC_URL):
        path = os.path.join(settings.BASE_DIR, 'karname', 'static', uri[len(settings.STATIC_URL):])
        return path

    if uri.startswith(settings.MEDIA_URL):
        path = os.path.join(settings.MEDIA_ROOT, uri[len(settings.MEDIA_URL):])
        return path

    return uri


def _grade_color(total):
    """همان منطق رنگ‌بندی صفحه‌ی وب (report_public.html) بر اساس بازه‌ی نمره —
    تا رنگ نشان (badge) در PDF هم واقعی باشد، نه همیشه سبز.

    نکته‌ی فنی: عمداً از رنگ‌های hex ساده (نه rgba) استفاده شده. موتور CSS
    داخل xhtml2pdf مقدار rgba(...) را درست پارس نمی‌کند و در صورت استفاده،
    کل تگ (شامل متنش) بی‌صدا از خروجی PDF حذف می‌شود."""
    if total >= 90:
        return '#3fb950', '#eaf5ec'   # ممتاز
    if total >= 80:
        return '#2ea043', '#eaf5ec'   # عالی
    if total >= 70:
        return '#1f6feb', '#dde9fc'   # خوب
    if total >= 60:
        return '#b8860b', '#f8ecd0'   # مشروط
    return '#f85149', '#fee5e4'       # مردود


def _grade_context(grade):
    """داده‌های لازم برای قالب PDF را از یک شیء Grade می‌سازد (شبیه‌سازی همان
    چیزی که قبلاً صفحه‌ی وب از API دریافت می‌کرد)."""
    from .models import Setting

    setting = Setting.objects.first()
    student = grade.student

    stamp_path = None
    if setting:
        stamp_field = setting.stamp_boys if student.gender == 'boy' else setting.stamp_girls
        if stamp_field and hasattr(stamp_field, 'path') and os.path.exists(stamp_field.path):
            stamp_path = stamp_field.path

    grade_color, grade_bg = _grade_color(grade.total)

    exam_rows = [
        {'label': fa('نمره نهایی'), 'value': grade.final_exam, 'max': 40, 'color': '#2ea043'},
        {'label': fa('میان‌ترم'), 'value': grade.midterm_exam, 'max': 30, 'color': '#1f6feb'},
    ]
    activity_rows = [
        {'label': 'Reading', 'value': grade.reading, 'max': 5, 'color': '#58a6ff'},
        {'label': 'Writing', 'value': grade.writing, 'max': 5, 'color': '#bc8cff'},
        {'label': 'Listening', 'value': grade.listening, 'max': 5, 'color': '#e3b341'},
        {'label': 'Speaking', 'value': grade.speaking, 'max': 5, 'color': '#3fb950'},
        {'label': fa('انضباط'), 'value': grade.discipline, 'max': 5, 'color': '#f0883e'},
        {'label': fa('پیشرفت'), 'value': grade.progress, 'max': 5, 'color': '#bc8cff'},
    ]

    return {
        'school_name': fa(setting.school_name if setting else 'آموزشگاه'),
        'student_name': fa(student.name),
        'class_name': fa(student.class_ref.name) if student.class_ref else '',
        'teacher_name': fa(grade.teacher.name) if grade.teacher else '',
        'term_name': fa(grade.term.name),
        'date': grade.date,
        'exam_rows': exam_rows,
        'activity_rows': activity_rows,
        'class_activity_total': grade.class_activity_total,
        'total': grade.total,
        'grade_label': fa(grade.grade_label),
        'grade_color': grade_color,
        'grade_bg': grade_bg,
        'stamp_path': stamp_path,
        'font_regular': _font_path('Vazirmatn-Regular.ttf'),
        'font_bold': _font_path('Vazirmatn-Bold.ttf'),
        # ── Labels/static Persian text — reportlab (xhtml2pdf) doesn't shape
        # or reorder Arabic-script text automatically like a browser does, so
        # every single piece of Persian text shown in the PDF — including
        # fixed labels, not just database values — must go through fa().
        'lbl_report_title': fa('کارنامه دیجیتال'),
        'lbl_student': fa('دانش‌آموز'),
        'lbl_class': fa('کلاس'),
        'lbl_teacher': fa('استاد'),
        'lbl_date': fa('تاریخ'),
        'lbl_exams_section': fa('آزمون‌ها'),
        'lbl_activity_section': fa('فعالیت کلاسی (از ۲۰)'),
        'lbl_activity_sum': fa('جمع فعالیت کلاسی:'),
        'lbl_final_score': fa('نمره نهایی'),
        'lbl_footer_note': fa('این کارنامه به‌صورت دیجیتال صادر شده است.'),
    }


def generate_report_pdf(grade):
    """
    فایل PDF کارنامه را می‌سازد.

    Returns:
        (pdf_bytes, error_message) — دقیقاً یکی از این دو مقدار None است.
    """
    try:
        context = _grade_context(grade)
        html = render_to_string('karname/report_pdf.html', context)

        buffer = BytesIO()
        result = pisa.CreatePDF(
            src=html,
            dest=buffer,
            encoding='utf-8',
            link_callback=_link_callback,
        )

        if result.err:
            return None, 'خطا در ساخت PDF (xhtml2pdf). لطفاً با پشتیبانی تماس بگیرید.'

        return buffer.getvalue(), None

    except Exception as e:
        return None, f'خطای غیرمنتظره هنگام ساخت PDF: {e}'
