# راهنمای دیپلوی روی cPanel (دامنه example.com)

این فایل خلاصه‌ی مراحل نصب پروژه روی cPanel است. توضیحات کامل‌تر در پیام چت داده شده.

## خلاصه مراحل
1. آپلود و از حالت فشرده خارج کردن پروژه در یک پوشه خارج از `public_html` (مثلاً `~/karnameh`).
2. ساخت Python App از بخش **Setup Python App** در cPanel، با اشاره به همان پوشه و دامنه.
3. نصب پکیج‌ها با pip داخل محیط مجازی که خود cPanel می‌سازد:
   `pip install -r requirements.txt`
4. تنظیم متغیرهای محیطی (Environment Variables) در همان صفحه‌ی Python App:
   - `DJANGO_SECRET_KEY` = یک رشته‌ی تصادفی طولانی و امن
   - `DJANGO_DEBUG` = `False`
   - `DJANGO_ALLOWED_HOSTS` = `example.com,www.example.com`
   - `DJANGO_CSRF_ORIGINS` = `https://example.com,https://www.example.com`
5. اجرای این دستورات از داخل ترمینال cPanel (بعد از فعال‌سازی virtualenv که خود cPanel دستورش رو نشون میده):
   ```
   python manage.py migrate
   python manage.py collectstatic --noinput
   python manage.py createsuperuser
   ```
6. ویرایش فایل `.htaccess` و جایگزینی `YOUR_CPANEL_USERNAME` با نام کاربری واقعی cPanel.
7. ری‌استارت اپ از دکمه‌ی Restart در صفحه‌ی Setup Python App.

## نکته‌ی مهم درباره‌ی PDF
تولید PDF کارنامه دیگر به مرورگر ویندوز نیاز ندارد و با کتابخانه‌ی خالص پایتون
`xhtml2pdf` انجام می‌شود که در `requirements.txt` اضافه شده — نیازی به کار اضافه
نیست، فقط باید `pip install -r requirements.txt` را کامل اجرا کنید.
