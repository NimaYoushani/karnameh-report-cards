from django.db import migrations


def backfill_current_enrollments(apps, schema_editor):
    """
    برای هر دانش‌آموزی که همین الان یک کلاس دارد، یک رکورد Enrollment
    می‌سازد — این اولین/پایه‌ای‌ترین سابقه است (وضعیت فعلی). سابقه‌ی
    کلاس‌های *قبلی* (قبل از این migration) از طریق اکشن جداگانه‌ی
    «بازسازی سابقه از بکاپ قدیمی» در تنظیمات قابل‌بازیابی است، چون آن
    اطلاعات فقط در فایل‌های پشتیبانِ قدیمی موجود است، نه در دیتابیس فعلی.
    """
    Student = apps.get_model('karname', 'Student')
    Enrollment = apps.get_model('karname', 'Enrollment')

    to_create = []
    for s in Student.objects.filter(class_ref__isnull=False).select_related('class_ref'):
        to_create.append(Enrollment(
            student_id=s.id,
            class_ref_id=s.class_ref_id,
            term_id=s.class_ref.term_id,
            class_name_snapshot=s.class_ref.name,
        ))
    Enrollment.objects.bulk_create(to_create, ignore_conflicts=True)


def noop_reverse(apps, schema_editor):
    # برگرداندنِ این migration چیزی حذف نمی‌کند — رکوردهای Enrollment
    # بی‌خطرند و نیازی به پاک‌سازی هنگام rollback ندارند.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('karname', '0015_enrollment'),
    ]

    operations = [
        migrations.RunPython(backfill_current_enrollments, noop_reverse),
    ]
