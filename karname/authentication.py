from rest_framework.authentication import SessionAuthentication


class KarnamehSessionCSRFAuthentication(SessionAuthentication):
    """
    این پروژه به‌جای django.contrib.auth از یک سشن سفارشی (کلیدهای
    request.session['karname_role'] / ['karname_teacher_id']) برای لاگین
    استفاده می‌کند و هیچ‌وقت django.contrib.auth.login() را صدا نمی‌زند.

    مشکل: SessionAuthentication پیش‌فرض DRF فقط وقتی CSRF را بررسی می‌کند
    که request.user یک کاربر واقعیِ لاگین‌شده (از طریق auth) باشد. چون در
    این پروژه request.user همیشه AnonymousUser است (is_active=False)،
    enforce_csrf هیچ‌وقت اجرا نمی‌شد — یعنی هدر X-CSRFToken که فرانت‌اند
    (تابع api() در index.html) با هر درخواست ارسال می‌کند، در سمت سرور
    اصلاً چک نمی‌شد و هر سایت دیگری می‌توانست با سوءاستفاده از سشن مرورگر
    کاربر، درخواست POST/PUT/PATCH/DELETE جعلی به این API بفرستد (CSRF).

    این کلاس صرف‌نظر از django.contrib.auth، برای هر درخواستِ غیرامن،
    توکن CSRF را واقعاً بررسی می‌کند.
    """

    def authenticate(self, request):
        self.enforce_csrf(request)
        return None
