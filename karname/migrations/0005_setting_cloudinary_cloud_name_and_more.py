# Generated manually (no internet access available to run makemigrations)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('karname', '0004_setting_stamp_boys_setting_stamp_girls_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='setting',
            name='cloudinary_cloud_name',
            field=models.CharField(blank=True, max_length=100, verbose_name='Cloudinary Cloud Name'),
        ),
        migrations.AddField(
            model_name='setting',
            name='cloudinary_upload_preset',
            field=models.CharField(blank=True, max_length=100, verbose_name='Cloudinary Upload Preset'),
        ),
    ]
