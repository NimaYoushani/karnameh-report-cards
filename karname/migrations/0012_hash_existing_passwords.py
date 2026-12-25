from django.contrib.auth.hashers import make_password, identify_hasher
from django.db import migrations


def hash_plaintext_passwords(apps, schema_editor):
    """
    تا قبل از این مایگریشن، رمزهای عبور (هم رمز اساتید و هم رمز مدیر) به‌صورت
    متن ساده در دیتابیس ذخیره می‌شدند. این مایگریشن هر رمزی را که هنوز به
    فرمت هش‌شده‌ی جنگو نیست، یک‌بار برای همیشه هش می‌کند تا با منطق جدید
    login_view (که از check_password استفاده می‌کند) سازگار شود.

    idempotent است: اگر یک رمز از قبل هش شده باشد (مثلاً روی یک دیتابیس که
    این مایگریشن قبلاً روی آن اجرا شده)، دوباره هش نمی‌شود.
    """
    Teacher = apps.get_model('karname', 'Teacher')
    Setting = apps.get_model('karname', 'Setting')

    def needs_hashing(value):
        if not value:
            return False
        try:
            identify_hasher(value)
            return False  # قبلاً هش شده
        except (ValueError, TypeError):
            return True   # متن ساده است

    for teacher in Teacher.objects.all():
        if needs_hashing(teacher.password):
            teacher.password = make_password(teacher.password)
            teacher.save(update_fields=['password'])

    for setting in Setting.objects.all():
        if needs_hashing(setting.admin_password):
            setting.admin_password = make_password(setting.admin_password)
            setting.save(update_fields=['admin_password'])


def reverse_noop(apps, schema_editor):
    # برگرداندن هش به متن ساده ممکن نیست (و نباید ممکن باشد) — این مایگریشن
    # برگشت‌ناپذیر است.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('karname', '0011_disciplinaryrecord_announcement_attendance'),
    ]

    operations = [
        migrations.RunPython(hash_plaintext_passwords, reverse_noop),
    ]
