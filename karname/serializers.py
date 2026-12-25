from rest_framework import serializers
from django.utils import timezone as dj_timezone
from .models import (Teacher, Term, Class, Student, Grade, Activity, Setting,
                      Announcement, Attendance, DisciplinaryRecord)


class TeacherSerializer(serializers.ModelSerializer):
    student_count = serializers.SerializerMethodField()

    class Meta:
        model = Teacher
        fields = ['id','name','subject','phone','username','password','student_count']
        extra_kwargs = {
            # رمز عبور هش می‌شود (نگاه کنید به TeacherViewSet) و هرگز نباید در
            # پاسخ API برگردد؛ برای ویرایش هم اختیاری است (خالی = بدون تغییر).
            'password': {'write_only': True, 'required': False, 'allow_blank': True},
        }

    def get_student_count(self, obj):
        return obj.student_set.count()


class TeacherPublicSerializer(serializers.ModelSerializer):
    """
    نسخه‌ی «عمومی» اطلاعات استاد — بدون رمز عبور — که برای کاربران با نقش
    «استاد» برگردانده می‌شود (فقط برای پرکردن لیست‌های کشویی لازم است، نه
    مدیریت اساتید دیگر). قبلاً TeacherSerializer کامل (شامل رمز عبور متنی!)
    برای هر کاربر لاگین‌شده‌ای برمی‌گشت — یعنی هر استادی می‌توانست رمز عبور
    همه‌ی اساتید دیگر را از /api/teachers/ ببیند.
    """
    class Meta:
        model = Teacher
        fields = ['id', 'name', 'subject']


class TermSerializer(serializers.ModelSerializer):
    grade_count = serializers.SerializerMethodField()

    class Meta:
        model = Term
        fields = ['id','name','start','end','status','grade_count']

    def get_grade_count(self, obj):
        return obj.grade_set.count()


class ClassSerializer(serializers.ModelSerializer):
    teacher_name = serializers.SerializerMethodField()
    term_name = serializers.SerializerMethodField()
    student_count = serializers.SerializerMethodField()
    enrolled_count = serializers.SerializerMethodField()
    teacherId = serializers.IntegerField(source='teacher_id', required=False, allow_null=True)
    termId = serializers.IntegerField(source='term_id', required=False, allow_null=True)

    class Meta:
        model = Class
        fields = ['id','name','level','teacherId','teacher_name','termId','term_name','capacity','desc',
                  'student_count','enrolled_count']

    def get_teacher_name(self, obj):
        return obj.teacher.name if obj.teacher else ''

    def get_term_name(self, obj):
        return obj.term.name if obj.term else ''

    def get_student_count(self, obj):
        return obj.student_set.count()

    def get_enrolled_count(self, obj):
        # تعداد کسانی که *در طول تاریخ* در این کلاس بوده‌اند (طبق Enrollment)
        # — برخلاف student_count که فقط دانش‌آموزانِ *فعلی* را می‌شمارد. برای
        # کلاس‌های ترم‌های بسته‌شده (که همه به ترم بعد منتقل شده‌اند)،
        # student_count معمولاً صفر است ولی enrolled_count همچنان تعداد
        # واقعیِ دانش‌آموزانِ آن دوره را نشان می‌دهد.
        return obj.enrollments.count()


class StudentSerializer(serializers.ModelSerializer):
    classId = serializers.IntegerField(source='class_ref_id', required=False, allow_null=True)
    teacherId = serializers.IntegerField(source='teacher_id', required=False, allow_null=True)
    class_name = serializers.SerializerMethodField()
    teacher_name = serializers.SerializerMethodField()
    has_grade = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = ['id','name','gender','phone','classId','teacherId','class_name','teacher_name','date','has_grade']

    def get_class_name(self, obj):
        return obj.class_ref.name if obj.class_ref else ''

    def get_teacher_name(self, obj):
        return obj.teacher.name if obj.teacher else ''

    def get_has_grade(self, obj):
        return obj.grade_set.exists()


class GradeSerializer(serializers.ModelSerializer):
    studentId = serializers.IntegerField(source='student_id')
    termId = serializers.IntegerField(source='term_id')
    teacherId = serializers.IntegerField(source='teacher_id', required=False, allow_null=True)
    student_name = serializers.SerializerMethodField()
    student_gender = serializers.SerializerMethodField()
    term_name = serializers.SerializerMethodField()
    teacher_name = serializers.SerializerMethodField()
    class_name = serializers.SerializerMethodField()
    class_activity_total = serializers.ReadOnlyField()
    total = serializers.ReadOnlyField()
    average = serializers.ReadOnlyField()
    grade_label = serializers.ReadOnlyField()

    class Meta:
        model = Grade
        fields = ['id','studentId','termId','teacherId','student_name','student_gender','term_name',
                  'teacher_name','class_name','phone',
                  'final_exam','midterm_exam',
                  'reading','writing','listening','speaking','discipline','progress',
                  'class_activity_total','total','average','grade_label',
                  'token','date','sms_sent']

    def get_student_name(self, obj):
        return obj.student.name if obj.student else ''

    def get_student_gender(self, obj):
        return obj.student.gender if obj.student else 'boy'

    def get_term_name(self, obj):
        return obj.term.name if obj.term else ''

    def get_teacher_name(self, obj):
        return obj.teacher.name if obj.teacher else ''

    def get_class_name(self, obj):
        return obj.student.class_ref.name if obj.student and obj.student.class_ref else ''


class ActivitySerializer(serializers.ModelSerializer):
    time = serializers.SerializerMethodField()

    class Meta:
        model = Activity
        fields = ['id','icon','text','time','created_at']

    def get_time(self, obj):
        # نکته: چون USE_TZ=True است، obj.created_at به‌صورت UTC ذخیره شده.
        # صدا زدن مستقیم strftime روی آن، ساعت UTC را نشان می‌دهد نه ساعت
        # تهران — دقیقاً همان چیزی که باعث نادرست بودن ساعت در «آخرین
        # فعالیت‌ها» می‌شد. dj_timezone.localtime() اول آن را به وقت محلی
        # (Asia/Tehran طبق TIME_ZONE در settings.py) تبدیل می‌کند.
        return dj_timezone.localtime(obj.created_at).strftime('%H:%M:%S')


class SettingSerializer(serializers.ModelSerializer):
    stamp_boys_url = serializers.SerializerMethodField()
    stamp_girls_url = serializers.SerializerMethodField()

    class Meta:
        model = Setting
        fields = ['id','school_name','site_url','admin_password',
                  'sms_api_key','sms_sender','sms_enabled',
                  'sms_tpl_attendance_absent','sms_tpl_attendance_late',
                  'sms_tpl_discipline','sms_tpl_report_card',
                  'stamp_boys_url','stamp_girls_url']
        extra_kwargs = {
            'sms_api_key': {'write_only': False},
            # admin_password فقط برای نوشتن (تغییر رمز) است، هیچ‌وقت در پاسخ
            # API برگردانده نمی‌شود — کاربر لاگین‌شده (مثلاً یک استاد) نباید
            # بتواند رمز ادمین را از طریق تنظیمات ببیند. رابط کاربری هم هرگز
            # این مقدار را برای پرکردن فرم استفاده نمی‌کند، پس این تغییر چیزی
            # را در فرانت‌اند خراب نمی‌کند.
            'admin_password': {'write_only': True},
        }

    def get_stamp_boys_url(self, obj):
        if obj.stamp_boys:
            request = self.context.get('request')
            url = obj.stamp_boys.url
            return request.build_absolute_uri(url) if request else url
        return None

    def get_stamp_girls_url(self, obj):
        if obj.stamp_girls:
            request = self.context.get('request')
            url = obj.stamp_girls.url
            return request.build_absolute_uri(url) if request else url
        return None


class AnnouncementSerializer(serializers.ModelSerializer):
    classIds = serializers.PrimaryKeyRelatedField(source='classes', many=True, read_only=True)
    class_names = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = ['id','title','body','send_to_all','classIds','class_names',
                  'sent_count','failed_count','created_at']

    def get_class_names(self, obj):
        return [c.name for c in obj.classes.all()]


class AttendanceSerializer(serializers.ModelSerializer):
    studentId = serializers.IntegerField(source='student_id')
    classId = serializers.IntegerField(source='class_ref_id')
    student_name = serializers.SerializerMethodField()
    student_gender = serializers.SerializerMethodField()
    class_name = serializers.SerializerMethodField()

    class Meta:
        model = Attendance
        fields = ['id','studentId','student_name','student_gender','classId','class_name',
                  'date','status','sms_sent','created_at']

    def get_student_name(self, obj):
        return obj.student.name if obj.student else ''

    def get_student_gender(self, obj):
        return obj.student.gender if obj.student else 'boy'

    def get_class_name(self, obj):
        return obj.class_ref.name if obj.class_ref else ''


class DisciplinaryRecordSerializer(serializers.ModelSerializer):
    studentId = serializers.IntegerField(source='student_id')
    student_name = serializers.SerializerMethodField()
    class_name = serializers.SerializerMethodField()
    teacher_name = serializers.SerializerMethodField()
    items_list = serializers.SerializerMethodField()
    items_labels = serializers.SerializerMethodField()

    class Meta:
        model = DisciplinaryRecord
        fields = ['id','studentId','student_name','class_name','teacher_name',
                  'items','items_list','items_labels','note','date','sms_sent','created_at']

    def get_student_name(self, obj):
        return obj.student.name if obj.student else ''

    def get_class_name(self, obj):
        return obj.class_ref.name if obj.class_ref else ''

    def get_teacher_name(self, obj):
        return obj.teacher.name if obj.teacher else ''

    def get_items_list(self, obj):
        return obj.items_list()

    def get_items_labels(self, obj):
        labels = dict(DisciplinaryRecord.ITEM_CHOICES)
        return [labels.get(code, code) for code in obj.items_list()]
