"""
ارسال پیامک از طریق وب‌سرویس کاوه‌نگار (Kavenegar).
مستندات: https://kavenegar.com/rest.html

این ماژول فقط یک wrapper ساده روی REST API کاوه‌نگار است؛
هیچ SDK خارجی نیاز نیست — فقط `requests`.
"""
import re
import requests


class SMSError(Exception):
    """خطای ارسال پیامک — پیام آن مستقیماً قابل نمایش به کاربر است."""
    pass


def render_sms_template(template: str, **variables) -> str:
    """
    جایگزینی متغیرها در متنِ قابل‌ویرایشِ پیامک (Setting.sms_tpl_*).

    نگهدارنده‌ها به شکل {نام} داخل متن نوشته می‌شوند، مثل:
        "{school}\\n\\nغیبت {student} در کلاس {class} در تاریخ {date} ثبت شد."

    عمداً از str.format() استفاده نشده: چون ادمین خودش این متن را از پنل
    تنظیمات ویرایش می‌کند، ممکن است یک آکولاد تنهای اشتباهی تایپ کند —
    format() در آن صورت با KeyError کرش می‌کند. اینجا صرفاً جایگزینی متنی
    ساده انجام می‌شود، پس هر متن دلخواهی (even با آکولاد اضافه) بدون خطا
    پردازش می‌شود؛ نگهدارنده‌های ناشناخته هم دست‌نخورده در متن باقی می‌مانند.
    """
    if not template:
        return ''
    result = template
    for key, value in variables.items():
        result = result.replace('{' + key + '}', '' if value is None else str(value))
    return result


def send_sms(api_key: str, sender: str, receptor: str, message: str, timeout: int = 10) -> dict:
    """
    یک پیامک ساده ارسال می‌کند.

    Args:
        api_key:  کلید API حساب کاوه‌نگار (از پنل کاربری).
        sender:   شماره خط ارسال‌کننده (مثلاً 10004346 یا خط اختصاصی شما).
        receptor: شماره موبایل گیرنده، مثل 09121234567.
        message:  متن پیامک (فارسی مجاز است).

    Returns:
        دیکشنری حاوی messageid, status, statustext, ... (طبق پاسخ کاوه‌نگار)

    Raises:
        SMSError: اگر کلید API نامعتبر بود، اعتبار حساب کافی نبود،
                  شماره گیرنده نامعتبر بود یا مشکل شبکه‌ای رخ داد.
    """
    if not api_key:
        raise SMSError('کلید API کاوه‌نگار تنظیم نشده است. به تنظیمات بروید.')
    if not receptor:
        raise SMSError('شماره گیرنده نامعتبر است.')

    url = f'https://api.kavenegar.com/v1/{api_key}/sms/send.json'
    params = {
        'receptor': receptor,
        'message': message,
    }
    if sender:
        params['sender'] = sender

    try:
        resp = requests.post(url, data=params, timeout=timeout)
    except requests.exceptions.Timeout:
        raise SMSError('اتصال به سرویس پیامک با تأخیر مواجه شد. دوباره تلاش کنید.')
    except requests.exceptions.ConnectionError:
        raise SMSError('اتصال اینترنت برقرار نیست یا سرویس پیامک در دسترس نیست.')
    except requests.exceptions.RequestException as e:
        raise SMSError(f'خطای ارتباط با سرویس پیامک: {e}')

    try:
        data = resp.json()
    except ValueError:
        raise SMSError('پاسخ نامعتبر از سرویس پیامک دریافت شد.')

    ret = data.get('return', {})
    status_code = ret.get('status')

    # کدهای خطای رایج کاوه‌نگار: https://kavenegar.com/rest.html#errors
    KNOWN_ERRORS = {
        401: 'حساب کاوه‌نگار غیرفعال شده است.',
        402: 'کلید API نامعتبر است.',
        403: 'دسترسی برای این متد مجاز نیست.',
        404: 'متد یا سرویس درخواستی پیدا نشد.',
        405: 'متد ارسال (GET/POST) اشتباه است.',
        406: 'پارامتر‌های ارسالی ناقص هستند.',
        407: 'اعتبار حساب کافی نیست. لطفاً شارژ کنید.',
        409: 'سرور قبول درخواست را نکرد (احتمالاً متن پیامک حاوی کلمه فیلتر شده است).',
        411: 'شماره گیرنده نامعتبر است.',
        412: 'شماره ارسال‌کننده (خط) نامعتبر است.',
    }

    if status_code != 200:
        msg = KNOWN_ERRORS.get(status_code, ret.get('message', 'خطای نامشخص از سرویس پیامک'))
        raise SMSError(msg)

    entries = data.get('entries') or []
    return entries[0] if entries else {}


# کدهای خطای رایج کاوه‌نگار: https://kavenegar.com/rest.html#errors
_KNOWN_ERRORS = {
    401: 'حساب کاوه‌نگار غیرفعال شده است.',
    402: 'کلید API نامعتبر است.',
    403: 'دسترسی برای این متد مجاز نیست.',
    404: 'متد یا سرویس درخواستی پیدا نشد.',
    405: 'متد ارسال (GET/POST) اشتباه است.',
    406: 'پارامتر‌های ارسالی ناقص هستند.',
    407: 'اعتبار حساب کافی نیست. لطفاً شارژ کنید.',
    409: 'سرور قبول درخواست را نکرد (احتمالاً متن الگو با محتوای پیامک هم‌خوانی ندارد یا الگو هنوز تأیید نشده است).',
    411: 'شماره گیرنده نامعتبر است.',
    412: 'شماره ارسال‌کننده (خط) نامعتبر است.',
    414: 'نام الگو (template) اشتباه است یا هنوز در پنل تأیید نشده.',
}


def send_lookup(api_key: str, receptor: str, template: str, *,
                 token: str = '', token2: str = '', token3: str = '',
                 token10: str = '', token20: str = '',
                 sms_type: str = 'sms', timeout: int = 10) -> dict:
    """
    ارسال پیامک با استفاده از سرویس «اعتبارسنجی» (Verify Lookup) کاوه‌نگار.

    ⚠️ در حال حاضر در پروژه استفاده نمی‌شود — همه‌ی پیامک‌ها (غیبت/تأخیر،
    موارد انضباطی، کارنامه) از send_sms (متن‌آزاد) با خط خدماتی و سرشماره‌ی
    اختصاصی آموزشگاه ارسال می‌شوند، چون این نوع خط برخلاف الگوی Lookup
    نیازی به تایید از پیش هر متن ندارد و امکان ویرایش کامل متن هر پیامک را
    از پنل تنظیمات می‌دهد. این تابع فقط برای استفاده‌ی احتمالی آینده (مثلاً
    اگر روزی نیاز به کد یک‌بارمصرف/OTP شد) نگه داشته شده است.

    این سرویس برخلاف sms/send.json نیاز به تایید محتوای هر پیام ندارد،
    چون از قبل یک «الگو» (template) با متن ثابت در پنل کاوه‌نگار ساخته و
    تایید شده و فقط بخش‌های متغیر آن (token, token2, token3, token10,
    token20) در زمان ارسال جایگزین می‌شوند.
    مستندات: https://kavenegar.com/rest.html#sms-Lookup

    Args:
        api_key:  کلید API حساب کاوه‌نگار.
        receptor: شماره موبایل گیرنده، مثل 09121234567.
        template: نام دقیق الگویی که در پنل کاوه‌نگار ساخته‌اید
                  (باید حرف به حرف با «نام الگو» در پنل یکسان باشد).
        token, token2, token3, token10, token20:
            مقادیر متغیرهایی که در متن الگو با همین نام‌ها جای‌گذاری شده‌اند
            (فقط همین ۵ نام مجاز است — نام‌های دیگری مثل token4 وجود ندارد).
        sms_type: 'sms' برای پیامک یا 'call' برای تماس صوتی خودکار.

    Returns:
        دیکشنری حاوی messageid, status, statustext, ... (طبق پاسخ کاوه‌نگار)

    Raises:
        SMSError: اگر کلید API نامعتبر بود، الگو هنوز تایید نشده بود،
                  شماره گیرنده نامعتبر بود یا مشکل شبکه‌ای رخ داد.
    """
    if not api_key:
        raise SMSError('کلید API کاوه‌نگار تنظیم نشده است. به تنظیمات بروید.')
    if not receptor:
        raise SMSError('شماره گیرنده نامعتبر است.')
    if not template:
        raise SMSError('نام الگوی پیامک (template) در تنظیمات وارد نشده است.')

    # کاوه‌نگار مقادیر توکن حاوی فاصله (چه فاصله‌ی معمولی، چه غیرشکن و...) را
    # با خطای «ساختار کد صحیح نمی‌باشد» (کد 431) رد می‌کند — با آزمایش مستقیم
    # تایید شده که تنها راه‌حل بدون نیاز به تیکت پشتیبانی، جایگزینی هر نوع
    # فاصله با یک کاراکتر مجاز (خط تیره) پیش از ارسال است.
    def _sanitize(value: str) -> str:
        return re.sub(r'\s+', '-', value.strip()) if value else value

    token = _sanitize(token)
    token2 = _sanitize(token2)
    token3 = _sanitize(token3)
    token10 = _sanitize(token10)
    token20 = _sanitize(token20)

    url = f'https://api.kavenegar.com/v1/{api_key}/verify/lookup.json'
    params = {
        'receptor': receptor,
        'template': template,
        'type': sms_type,
    }
    if token:
        params['token'] = token
    if token2:
        params['token2'] = token2
    if token3:
        params['token3'] = token3
    if token10:
        params['token10'] = token10
    if token20:
        params['token20'] = token20

    try:
        resp = requests.post(url, data=params, timeout=timeout)
    except requests.exceptions.Timeout:
        raise SMSError('اتصال به سرویس پیامک با تأخیر مواجه شد. دوباره تلاش کنید.')
    except requests.exceptions.ConnectionError:
        raise SMSError('اتصال اینترنت برقرار نیست یا سرویس پیامک در دسترس نیست.')
    except requests.exceptions.RequestException as e:
        raise SMSError(f'خطای ارتباط با سرویس پیامک: {e}')

    try:
        data = resp.json()
    except ValueError:
        raise SMSError('پاسخ نامعتبر از سرویس پیامک دریافت شد.')

    ret = data.get('return', {})
    status_code = ret.get('status')

    if status_code != 200:
        msg = _KNOWN_ERRORS.get(status_code, ret.get('message', 'خطای نامشخص از سرویس پیامک'))
        raise SMSError(f'{msg} (کد کاوه‌نگار: {status_code})')

    entries = data.get('entries') or []
    return entries[0] if entries else {}
