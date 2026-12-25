import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# ── امنیت ────────────────────────────────────────────────
# SECRET_KEY را از متغیر محیطی می‌خواند؛ اگر ست نشده باشد، کلید پیش‌فرض
# فقط برای اجرای لوکال روی کامپیوتر شخصی استفاده می‌شود.
SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-local-only-not-for-production-abc123xyz'
)

# روی cPanel این متغیر را "False" ست کنید (از بخش Python App)
DEBUG = os.environ.get('DJANGO_DEBUG', 'True') == 'True'

# وقتی DEBUG خاموش است (یعنی روی سرور واقعی هستیم)، کوکی‌های سشن و CSRF فقط
# روی HTTPS ارسال می‌شوند — جلوگیری از افشای این کوکی‌ها روی شبکه‌های HTTP.
# اگر سایت شما هنوز SSL ندارد، DJANGO_DEBUG=True بگذارید یا این دو متغیر
# محیطی را صراحتاً "False" ست کنید.
SESSION_COOKIE_SECURE = os.environ.get('DJANGO_SECURE_COOKIES', str(not DEBUG)) == 'True'
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE

# دامنه‌ی خودتون رو اینجا اضافه کنید
_allowed = os.environ.get('DJANGO_ALLOWED_HOSTS', '*')
ALLOWED_HOSTS = [h.strip() for h in _allowed.split(',')]

# CSRF: لیست دامنه‌هایی که درخواست POST از آن‌ها قبول می‌شود
_origins = os.environ.get('DJANGO_CSRF_ORIGINS', '')
CSRF_TRUSTED_ORIGINS = [o.strip() for o in _origins.split(',') if o.strip()]

# روی cPanel، LiteSpeed/Apache خودش SSL را می‌بندد و بعد درخواست را از طریق
# یک اتصال داخلیِ ساده (بدون SSL) به اپ پایتون/Passenger می‌فرستد. بدون این
# خط، جنگو نمی‌فهمد بازدیدکننده واقعاً HTTPS استفاده کرده و request.is_secure()
# را غلط False برمی‌گرداند — با اینکه CSRF_COOKIE_SECURE کوکی را با Secure
# ست می‌کند (که مرورگر HTTPS واقعی هم درست ارسالش می‌کند)، بررسیِ Origin در
# CsrfViewMiddleware بر اساس همین request.scheme غلط انجام می‌شود: جنگو انتظار
# "http://…" دارد ولی مرورگر (درست) "https://…" می‌فرستد — عدم تطابق باعث رد
# شدن با خطای CSRF می‌شود. این خط به جنگو می‌گوید هدر X-Forwarded-Proto را که
# LiteSpeed/Apache واقعاً ست می‌کند، معتبر بداند.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# اگر کاربری (مخصوصاً موبایل — مثلاً از یک لینکِ قدیمی یا تایپِ آدرس بدون
# https://) با HTTP خام به سایت برسد، چون CSRF_COOKIE_SECURE=True است،
# مرورگر کوکیِ csrftoken را که با پرچمِ Secure فرستاده می‌شود اصلاً ذخیره
# نمی‌کند (مرورگرها کوکیِ Secure روی اتصالِ غیر-HTTPS را رد می‌کنند) — دقیقاً
# همان چیزی که پیام «CSRF cookie not set» را ایجاد می‌کند. این خط هر
# درخواستِ HTTP را قبل از هر پردازشی خودکار به همان آدرس با https:// هدایت
# می‌کند، پس کوکی همیشه روی یک اتصالِ واقعاً امن ست می‌شود. (وابسته به
# SECURE_PROXY_SSL_HEADER بالا — بدون آن، جنگو هیچ‌وقت متوجه نمی‌شود
# درخواستِ عبوریِ از LiteSpeed در اصل HTTPS بوده، و همه‌چیز را «باز هم HTTP
# است» تشخیص می‌دهد و در یک حلقه‌ی ریدایرکتِ بی‌پایان گیر می‌کند.)
SECURE_SSL_REDIRECT = os.environ.get('DJANGO_SSL_REDIRECT', str(not DEBUG)) == 'True'

# ── برنامه‌ها ─────────────────────────────────────────────
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'karname',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',   # فایل‌های static بدون Nginx
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'school_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'school_project.wsgi.application'

# ── دیتابیس ──────────────────────────────────────────────
# SQLite برای همه حالت‌ها (لوکال + cPanel) — ساده، بدون نیاز به تنظیم جداگانه
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

LANGUAGE_CODE = 'fa-ir'
TIME_ZONE = 'Asia/Tehran'
USE_I18N = True
USE_TZ = True

# ── فایل‌های Static (CSS/JS/تصاویر داخلی برنامه) ──────────
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        # WhiteNoise: فشرده‌سازی و cache‌گذاری خودکار فایل‌های static
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# ── فایل‌های Media (مهرهای آپلودشده) ─────────────────────
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# این پروژه یک اپ تک‌دامنه‌ای است — فرانت‌اند (index.html) و API هر دو از
# همین سرور Django سرو می‌شوند، پس هیچ درخواست cross-origin واقعی‌ای لازم
# نیست. CORS_ALLOW_ALL_ORIGINS=True سطح حمله‌ی غیرضروری اضافه می‌کرد (هر
# سایتی می‌توانست به API درخواست بزند)، بدون این‌که هیچ کارکردی برای خودِ
# اپ فراهم کند.
CORS_ALLOW_ALL_ORIGINS = False

REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_PARSER_CLASSES': [
        'rest_framework.parsers.JSONParser',
        'rest_framework.parsers.MultiPartParser',
        'rest_framework.parsers.FormParser',
    ],
    # این پروژه از سشن سفارشی (نه django.contrib.auth) استفاده می‌کند، پس
    # SessionAuthentication پیش‌فرض DRF هیچ‌وقت CSRF را بررسی نمی‌کرد.
    # KarnamehSessionCSRFAuthentication واقعاً CSRF را برای درخواست‌های
    # غیرامن اعمال می‌کند (نگاه کنید به karname/authentication.py).
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'karname.authentication.KarnamehSessionCSRFAuthentication',
    ],
}
