# Generated manually (no internet access available to run makemigrations)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('karname', '0005_setting_cloudinary_cloud_name_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='setting',
            name='pdf_host_provider',
            field=models.CharField(
                choices=[('cloudinary', 'Cloudinary (بین‌المللی، رایگان)'),
                         ('ftp', 'هاست ایرانی من (FTP)')],
                default='cloudinary', max_length=20, verbose_name='ارائه‌دهنده میزبانی PDF',
            ),
        ),
        migrations.AddField(
            model_name='setting',
            name='ftp_host',
            field=models.CharField(blank=True, max_length=200, verbose_name='آدرس سرور FTP'),
        ),
        migrations.AddField(
            model_name='setting',
            name='ftp_username',
            field=models.CharField(blank=True, max_length=100, verbose_name='نام کاربری FTP'),
        ),
        migrations.AddField(
            model_name='setting',
            name='ftp_password',
            field=models.CharField(blank=True, max_length=200, verbose_name='رمز عبور FTP'),
        ),
        migrations.AddField(
            model_name='setting',
            name='ftp_upload_dir',
            field=models.CharField(blank=True, max_length=200, verbose_name='پوشه آپلود روی هاست'),
        ),
        migrations.AddField(
            model_name='setting',
            name='ftp_public_base_url',
            field=models.CharField(blank=True, max_length=200, verbose_name='آدرس عمومی همان پوشه'),
        ),
    ]
