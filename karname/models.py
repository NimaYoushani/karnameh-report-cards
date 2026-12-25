from django.db import models
import os
import uuid


def gen_token():
    return uuid.uuid4().hex[:13]


def default_admin_password():
    # import محلی تا از وابستگی چرخشی در زمان بارگذاری اپ جلوگیری شود
    from django.contrib.auth.hashers import make_password
    # Set KARNAMEH_ADMIN_PASSWORD on any real server; '1234' is for local demos only.
    return make_password(os.environ.get('KARNAMEH_ADMIN_PASSWORD', '1234'))


class Teacher(models.Model):
    name = models.CharField(max_length=100, verbose_name='نام')
    subject = models.CharField(max_length=100, blank=True, verbose_name='درس')
    phone = models.CharField(max_length=20, blank=True, verbose_name='تلفن')
    username = models.CharField(max_length=50, unique=True, verbose_name='نام کاربری')
    password = models.CharField(max_length=128, verbose_name='رمز عبور')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'استاد'
        verbose_name_plural = 'اساتید'

    def __str__(self):
        return self.name


class Term(models.Model):
    STATUS_CHOICES = [('active','فعال'),('upcoming','آینده'),('closed','بسته')]
    name = models.CharField(max_length=100, verbose_name='نام ترم')
    start = models.CharField(max_length=20, blank=True)
    end = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Class(models.Model):
    LEVELS = ['Beginner','Elementary','Pre-Intermediate','Intermediate','Upper-Intermediate','Advanced']
    LEVEL_CHOICES = [(l,l) for l in LEVELS]
    name = models.CharField(max_length=100)
    level = models.CharField(max_length=30, choices=LEVEL_CHOICES, default='Elementary')
    teacher = models.ForeignKey('Teacher', null=True, blank=True, on_delete=models.SET_NULL)
    term = models.ForeignKey('Term', null=True, blank=True, on_delete=models.SET_NULL, verbose_name='ترم')
    capacity = models.IntegerField(default=20)
    desc = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Student(models.Model):
    GENDER_CHOICES = [('boy', 'پسر'), ('girl', 'دختر')]
    name = models.CharField(max_length=100)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default='boy', verbose_name='جنسیت')
    phone = models.CharField(max_length=20)
    class_ref = models.ForeignKey(Class, null=True, blank=True, on_delete=models.SET_NULL)
    teacher = models.ForeignKey(Teacher, null=True, blank=True, on_delete=models.SET_NULL)
    date = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Enrollment(models.Model):
    """
    سابقه‌ی عضویت یک دانش‌آموز در یک کلاس — جدا از Student.class_ref (که فقط
    کلاسِ *فعلی* را نگه می‌دارد). هر بار دانش‌آموزی به کلاسی اختصاص داده
    می‌شود (چه هنگام ساخت، چه جابه‌جایی)، یک رکورد اینجا ثبت می‌شود و برای
    همیشه می‌ماند — حتی اگر دانش‌آموز بعداً به کلاس/ترم دیگری منتقل شود یا
    خودِ کلاس حذف/بازنام‌گذاری شود. با همین رکوردها می‌شود فهمید «چه کسی در
    کدام ترم در کدام کلاس بوده»، نه فقط «الان کجاست».

    class_name_snapshot عمداً نامِ کلاس را در همان لحظه‌ی ثبت‌نام کپی نگه
    می‌دارد: اگر بعداً همان ردیفِ کلاس برای ترم جدید بازنام‌گذاری شود (مثلاً
    «Big1b» به «Big1c» تبدیل شود)، این رکوردِ تاریخی همچنان نام درستِ زمان
    خودش را نشان می‌دهد، نه نامِ فعلی/تغییریافته را.
    """
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='enrollments')
    class_ref = models.ForeignKey(Class, on_delete=models.CASCADE, related_name='enrollments')
    term = models.ForeignKey(Term, null=True, blank=True, on_delete=models.SET_NULL)
    class_name_snapshot = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'class_ref')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.student.name} @ {self.class_name_snapshot or self.class_ref.name}'


class Grade(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    term = models.ForeignKey(Term, on_delete=models.CASCADE)
    teacher = models.ForeignKey(Teacher, null=True, blank=True, on_delete=models.SET_NULL)
    phone = models.CharField(max_length=20, blank=True)

    # Final Exam — max 40
    final_exam = models.FloatField(default=0, verbose_name='نمره نهایی (از ۴۰)')
    # Midterm Exam — max 30
    midterm_exam = models.FloatField(default=0, verbose_name='میان‌ترم (از ۳۰)')
    # Class Activity — max 20, split into 6 items of 5 each
    reading = models.FloatField(default=0, verbose_name='Reading (از ۵)')
    writing = models.FloatField(default=0, verbose_name='Writing (از ۵)')
    listening = models.FloatField(default=0, verbose_name='Listening (از ۵)')
    speaking = models.FloatField(default=0, verbose_name='Speaking (از ۵)')
    discipline = models.FloatField(default=0, verbose_name='Discipline (از ۵)')
    progress = models.FloatField(default=0, verbose_name='Progress (از ۵)')

    token = models.CharField(max_length=50, unique=True, default=gen_token)
    date = models.CharField(max_length=20, blank=True)
    sms_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'term')

    @property
    def class_activity_total(self):
        """Sum of the 6 class activity components, max 20."""
        return round(self.reading + self.writing + self.listening +
                     self.speaking + self.discipline + self.progress, 2)

    @property
    def total(self):
        """Total score out of 100: final(40) + midterm(30) + class_activity(20)."""
        return round(self.final_exam + self.midterm_exam + self.class_activity_total, 2)

    # Kept as alias so any old code/templates referencing `average` still work
    @property
    def average(self):
        return self.total

    @property
    def grade_label(self):
        t = self.total
        if t >= 90:
            return 'ممتاز'
        if t >= 80:
            return 'عالی'
        if t >= 70:
            return 'خوب'
        if t >= 60:
            return 'مشروط'
        return 'مردود'

    def __str__(self):
        return f'{self.student.name} - {self.term.name}'


class Announcement(models.Model):
    """اطلاعیه گروهی — برای یک یا چند کلاس (یا همه دانش‌آموزان) پیامک متنی دلخواه ارسال می‌کند."""
    title = models.CharField(max_length=200, verbose_name='عنوان')
    body = models.TextField(verbose_name='متن اطلاعیه')
    classes = models.ManyToManyField(Class, blank=True, related_name='announcements', verbose_name='کلاس‌ها')
    send_to_all = models.BooleanField(default=False, verbose_name='ارسال به همه دانش‌آموزان')
    sent_count = models.IntegerField(default=0)
    failed_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'اطلاعیه'
        verbose_name_plural = 'اطلاعیه‌ها'
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class Attendance(models.Model):
    """حضور و غیاب یک دانش‌آموز در یک کلاس برای یک تاریخ مشخص (هر جلسه)."""
    STATUS_CHOICES = [('present', 'حاضر'), ('absent', 'غایب'), ('late', 'تأخیر')]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='attendance_records')
    class_ref = models.ForeignKey(Class, on_delete=models.CASCADE, related_name='attendance_records')
    teacher = models.ForeignKey(Teacher, null=True, blank=True, on_delete=models.SET_NULL)
    date = models.CharField(max_length=20, verbose_name='تاریخ')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='present')
    # وقتی True است یعنی برای غیبتِ همین رکورد قبلاً پیامک ارسال شده — از ارسال
    # پیامک تکراری هنگام ذخیره‌ی دوباره‌ی همان جلسه جلوگیری می‌کند.
    sms_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'class_ref', 'date')
        verbose_name = 'حضور و غیاب'
        verbose_name_plural = 'حضور و غیاب'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.student.name} - {self.date} - {self.get_status_display()}'


class DisciplinaryRecord(models.Model):
    """ثبت موارد انضباطی یک دانش‌آموز (چند مورد هم‌زمان قابل انتخاب)؛ ارسال پیامک یک اکشن جداگانه است (send_sms)."""
    ITEM_CHOICES = [
        ('late', 'تأخیر'),
        ('no_homework', 'انجام ندادن تکلیف'),
        ('no_book', 'به همراه نداشتن کتاب'),
        ('no_supplies', 'به همراه نداشتن لوازم موردنیاز'),
        ('no_virtual', 'انجام ندادن فعالیت‌های مجازی'),
        ('misconduct', 'بی‌انضباطی'),
        ('phone_use', 'استفاده از تلفن همراه'),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='disciplinary_records')
    class_ref = models.ForeignKey(Class, null=True, blank=True, on_delete=models.SET_NULL)
    teacher = models.ForeignKey(Teacher, null=True, blank=True, on_delete=models.SET_NULL)
    # کدهای موارد انتخاب‌شده، جدا شده با کاما (مثال: "late,phone_use") — به‌جای
    # JSONField عمداً از یک فیلد متنی ساده استفاده شده تا روی هر هاست اشتراکی
    # (از جمله SQLite قدیمی روی cPanel) بدون هیچ وابستگی خاصی کار کند.
    items = models.TextField(blank=True, verbose_name='موارد انضباطی')
    note = models.TextField(blank=True, verbose_name='توضیحات')
    date = models.CharField(max_length=20, blank=True, verbose_name='تاریخ')
    sms_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'مورد انضباطی'
        verbose_name_plural = 'موارد انضباطی'
        ordering = ['-created_at']

    def items_list(self):
        return [i for i in self.items.split(',') if i]

    def __str__(self):
        return f'{self.student.name} - {self.date}'


class Activity(models.Model):
    icon = models.CharField(max_length=10, default='📌')
    text = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Setting(models.Model):
    school_name = models.CharField(max_length=200, default='آموزشگاه')
    site_url = models.CharField(max_length=200, default='https://karnameha.ir')
    # مقدار پیش‌فرض باید هش‌شده ذخیره شود، چون login_view با check_password
    # مقایسه می‌کند؛ اگر اینجا متن ساده‌ی '1234' می‌ماند، روی یک نصب تازه
    # (دیتابیس خالی) هیچ‌وقت لاگین مدیر با رمز پیش‌فرض کار نمی‌کرد.
    admin_password = models.CharField(max_length=128, default=default_admin_password)

    # SMS (Kavenegar) settings
    sms_api_key = models.CharField(max_length=100, blank=True, verbose_name='کلید API کاوه‌نگار')
    sms_sender = models.CharField(max_length=20, blank=True, verbose_name='شماره خط ارسال‌کننده')
    sms_enabled = models.BooleanField(default=False, verbose_name='ارسال پیامک فعال است')
    # نام الگوی Lookup قدیمی — دیگر در کد استفاده نمی‌شود (همه‌ی پیامک‌ها از
    # مسیر متن‌آزاد sms/send.json با خط خدماتی خودِ آموزشگاه ارسال می‌شوند)،
    # فقط برای جلوگیری از یک migration حذف ستون نگه داشته شده.
    sms_template = models.CharField(max_length=50, blank=True, default='karnameh',
                                     verbose_name='نام الگوی پیامک (Lookup) — قدیمی، استفاده نمی‌شود')

    # متن قابل‌ویرایشِ هر نوع پیامک — با {نام‌متغیر} داخل خودِ متن جایگزین
    # می‌شود (نگاه کنید به sms.render_sms_template). ادمین از پنل تنظیمات
    # این چهار الگو را ویرایش می‌کند.
    sms_tpl_attendance_absent = models.TextField(
        blank=True, default='{school}\n\nغیبت {student} در کلاس {class} در تاریخ {date} ثبت شد.',
        verbose_name='متن پیامک غیبت',
    )
    sms_tpl_attendance_late = models.TextField(
        blank=True, default='{school}\n\nتأخیر {student} در کلاس {class} در تاریخ {date} ثبت شد.',
        verbose_name='متن پیامک تأخیر',
    )
    sms_tpl_discipline = models.TextField(
        blank=True,
        default='{school}\n\nموارد انضباطی {student} در تاریخ {date}:\n{items}{note_line}',
        verbose_name='متن پیامک مورد انضباطی',
    )
    sms_tpl_report_card = models.TextField(
        blank=True,
        default='{school}\n\nکارنامه {student} برای {term} ثبت شد.\nنمره کل: {total} ({grade_label})\nمشاهده کارنامه: {link}',
        verbose_name='متن پیامک کارنامه',
    )


    # School stamp images — shown at the bottom of the report card,
    # chosen automatically based on the student's gender.
    stamp_boys = models.ImageField(upload_to='stamps/', blank=True, null=True, verbose_name='مهر آموزشگاه (پسران)')
    stamp_girls = models.ImageField(upload_to='stamps/', blank=True, null=True, verbose_name='مهر آموزشگاه (دختران)')

    def __str__(self):
        return self.school_name
