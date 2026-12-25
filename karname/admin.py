from django.contrib import admin
from django.contrib.auth.hashers import make_password
from .models import (Teacher, Term, Class, Student, Grade, Activity, Setting,
                      Announcement, Attendance, DisciplinaryRecord)

@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ['name', 'subject', 'username', 'phone']
    search_fields = ['name', 'username']

    def save_model(self, request, obj, form, change):
        # اگر رمز عبور توی این فرم تغییر کرده (استاد جدید یا ویرایش پسورد)،
        # قبل از ذخیره هش می‌شود — هم‌تراز با TeacherViewSet.perform_create/
        # perform_update. بدون این، پنل /admin/ پسورد را متنی ذخیره می‌کرد.
        if 'password' in form.changed_data:
            obj.password = make_password(obj.password)
        super().save_model(request, obj, form, change)

@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ['name', 'status', 'start', 'end']

@admin.register(Class)
class ClassAdmin(admin.ModelAdmin):
    list_display = ['name', 'level', 'teacher', 'capacity']

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ['name', 'phone', 'class_ref', 'teacher']
    search_fields = ['name', 'phone']

@admin.register(Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display = ['student', 'term', 'teacher', 'final_exam', 'midterm_exam',
                     'class_activity_total', 'total', 'grade_label', 'sms_sent']
    search_fields = ['student__name']
    list_filter = ['term', 'teacher', 'sms_sent']

@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ['icon', 'text', 'created_at']

@admin.register(Setting)
class SettingAdmin(admin.ModelAdmin):
    list_display = ['school_name', 'site_url']

@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ['title', 'send_to_all', 'sent_count', 'failed_count', 'created_at']
    search_fields = ['title', 'body']

@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ['student', 'class_ref', 'date', 'status', 'sms_sent']
    search_fields = ['student__name']
    list_filter = ['class_ref', 'status', 'date']

@admin.register(DisciplinaryRecord)
class DisciplinaryRecordAdmin(admin.ModelAdmin):
    list_display = ['student', 'class_ref', 'date', 'items', 'sms_sent']
    search_fields = ['student__name']
    list_filter = ['class_ref', 'date']
