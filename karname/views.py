from django.shortcuts import get_object_or_404, render
from django.http import JsonResponse
from django.core.files.images import get_image_dimensions
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from django.contrib.auth.hashers import make_password, check_password, identify_hasher
from django.core.cache import cache
from django.db.models import Q
from rest_framework import viewsets, status
from rest_framework.decorators import api_view, action, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
import json
import os

from .models import (Teacher, Term, Class, Student, Grade, Activity, Setting,
                      Announcement, Attendance, DisciplinaryRecord, Enrollment)
from .sms import send_sms, send_lookup, render_sms_template, SMSError
from .serializers import (TeacherSerializer, TeacherPublicSerializer, TermSerializer,
                           ClassSerializer, StudentSerializer, GradeSerializer,
                           ActivitySerializer, SettingSerializer, AnnouncementSerializer,
                           AttendanceSerializer, DisciplinaryRecordSerializer)


# ── Access control ───────────────────────────────────────
#
# قبل از این، هیچ‌کدام از ویوها/ویوست‌های زیر واقعاً محافظت نمی‌شدند: صفحه‌ی
# لاگین فقط تزئینی بود (فقط در مرورگر یک متغیر جاوااسکریپت ست می‌کرد) و هیچ‌جا
# سمت سرور چک نمی‌شد که واقعاً کسی لاگین کرده یا نه. یعنی هرکسی روی اینترنت،
# بدون لاگین، می‌توانست مستقیماً به API (مثلاً /api/teachers/ یا /api/settings/)
# درخواست بزند و رمز عبور همه‌ی اساتید (متن ساده!)، رمز ادمین، کلید API
# کاوه‌نگار را ببیند یا هر داده‌ای را حذف/ویرایش کند.
#
# این کلاس همراه با ست‌کردن session در login_view، این مشکل را حل می‌کند:
# فقط کسی که واقعاً از /api/login/ با نام‌کاربری/رمز درست وارد شده،
# session معتبر می‌گیرد و اجازه‌ی دسترسی به این endpoint ها را دارد.
class IsLoggedInViaSession(BasePermission):
    message = 'ابتدا وارد سیستم شوید.'

    def has_permission(self, request, view):
        return bool(request.session.get('karname_role'))


# پنل مدیریت (Admin Panel) در برابر پنل معلم (Teacher Panel):
# این کلاس تضمین می‌کند که فقط کاربر با نقش «admin» به عملیات‌های مدیریتی
# (مدیریت اساتید، ترم‌ها، تنظیمات، پشتیبان‌گیری، اطلاعیه‌ها و غیره) دسترسی
# دارد؛ یک استاد لاگین‌شده حتی با فراخوانی مستقیم API هم نمی‌تواند این
# عملیات‌ها را انجام دهد.
class IsAdminSession(BasePermission):
    message = 'این عملیات فقط برای مدیر سیستم مجاز است.'

    def has_permission(self, request, view):
        return request.session.get('karname_role') == 'admin'


# ── Helpers ──────────────────────────────────────────────

def _session_role(request):
    return request.session.get('karname_role')


def _session_teacher_id(request):
    return request.session.get('karname_teacher_id')


def _teacher_owns_student(teacher_id, student):
    """آیا این دانش‌آموز به استاد داده‌شده اختصاص دارد؟

    نکته‌ی مهم: اگر دانش‌آموز به یک کلاس اختصاص داشته باشد، مالکیت را همیشه
    استادِ همان کلاس تعیین می‌کند — نه فیلد student.teacher_id. قبلاً این دو
    شرط با «یا» ترکیب می‌شدند، یعنی اگر (به هر دلیلی، مثلاً جابه‌جایی
    دانش‌آموز بین کلاس‌ها) این دو فیلد با هم ناهماهنگ می‌شدند، یک دانش‌آموز
    هم‌زمان هم برای استاد قبلی و هم برای استاد کلاسِ فعلی نمایش داده می‌شد."""
    if not teacher_id or not student:
        return False
    if student.class_ref_id:
        return student.class_ref.teacher_id == teacher_id
    return student.teacher_id == teacher_id


def _student_owner_q(teacher_id, prefix=''):
    """معادلِ _teacher_owns_student ولی به‌صورت Q، برای فیلتر کردن QuerySetها.

    prefix برای زمانی‌ست که این فیلتر روی یک مدل مرتبط اعمال می‌شود، مثلاً
    Grade که از طریق student به دانش‌آموز وصل است: prefix='student__'
    ← دانش‌آموزانی که کلاس دارند فقط بر اساس استادِ همان کلاس در نظر گرفته
      می‌شوند (نه teacher_id خودشان، تا از تناقض/نشتی بین دو استاد جلوگیری شود).
    ← دانش‌آموزانی که هنوز کلاسی ندارند، بر اساس teacher_id خودشان.
    """
    has_class = f'{prefix}class_ref__isnull'
    class_teacher = f'{prefix}class_ref__teacher_id'
    own_teacher = f'{prefix}teacher_id'
    return (Q(**{has_class: False, class_teacher: teacher_id}) |
            Q(**{has_class: True, own_teacher: teacher_id}))


def log_activity(icon, text):
    Activity.objects.create(icon=icon, text=text)
    # keep last 100 only
    ids = Activity.objects.values_list('id', flat=True).order_by('-id')[100:]
    Activity.objects.filter(id__in=list(ids)).delete()


def get_setting():
    s, _ = Setting.objects.get_or_create(id=1)
    return s


# ── Auth ─────────────────────────────────────────────────

LOGIN_MAX_ATTEMPTS = 8
LOGIN_LOCKOUT_SECONDS = 15 * 60  # ۱۵ دقیقه


def _login_throttle_key(request, username):
    # هم بر اساس IP و هم نام کاربری قفل می‌شود تا یک مهاجم نتواند با امتحان
    # کردن نام‌های کاربری مختلف از یک IP، محدودیت را دور بزند بدون این‌که
    # قفل‌شدنِ حساب یک استاد با ترافیک عادی بقیه قاطی شود.
    ip = request.META.get('REMOTE_ADDR', 'unknown')
    return f'login_fail:{ip}:{username}'


@api_view(['POST'])
def login_view(request):
    username = request.data.get('username', '').strip()
    password = request.data.get('password', '')
    setting = get_setting()

    throttle_key = _login_throttle_key(request, username)
    if cache.get(throttle_key, 0) >= LOGIN_MAX_ATTEMPTS:
        return Response(
            {'error': 'تعداد تلاش‌های ناموفق ورود بیش از حد مجاز است. چند دقیقه دیگر دوباره تلاش کنید.'},
            status=status.HTTP_429_TOO_MANY_REQUESTS)

    if username == 'admin' and check_password(password, setting.admin_password):
        cache.delete(throttle_key)
        request.session['karname_role'] = 'admin'
        request.session['karname_teacher_id'] = None
        request.session.set_expiry(60 * 60 * 24 * 14)  # 14 روز
        return Response({'role': 'admin', 'name': 'مدیر سیستم', 'initials': 'م', 'id': None})

    try:
        teacher = Teacher.objects.get(username=username)
    except Teacher.DoesNotExist:
        teacher = None

    if teacher and check_password(password, teacher.password):
        cache.delete(throttle_key)
        request.session['karname_role'] = 'teacher'
        request.session['karname_teacher_id'] = teacher.id
        request.session.set_expiry(60 * 60 * 24 * 14)
        return Response({'role': 'teacher', 'name': teacher.name,
                         'initials': teacher.name[0], 'id': teacher.id})

    cache.set(throttle_key, cache.get(throttle_key, 0) + 1, LOGIN_LOCKOUT_SECONDS)
    return Response({'error': 'نام کاربری یا رمز اشتباه است'}, status=status.HTTP_401_UNAUTHORIZED)


@api_view(['POST'])
def logout_view(request):
    request.session.flush()
    return Response({'status': 'ok'})


@api_view(['GET'])
def session_view(request):
    """بررسی می‌کند که آیا سشن فعلی معتبر است یا نه (برای حفظ لاگین بعد از رفرش صفحه)."""
    role = request.session.get('karname_role')
    if not role:
        return Response({'error': 'وارد نشده‌اید'}, status=status.HTTP_401_UNAUTHORIZED)
    if role == 'admin':
        return Response({'role': 'admin', 'name': 'مدیر سیستم', 'initials': 'م', 'id': None})
    try:
        teacher = Teacher.objects.get(id=request.session.get('karname_teacher_id'))
        return Response({'role': 'teacher', 'name': teacher.name,
                         'initials': teacher.name[0], 'id': teacher.id})
    except Teacher.DoesNotExist:
        request.session.flush()
        return Response({'error': 'وارد نشده‌اید'}, status=status.HTTP_401_UNAUTHORIZED)


# ── Dashboard ────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsLoggedInViaSession])
def dashboard_view(request):
    role = _session_role(request)
    teacher_id = _session_teacher_id(request)

    students = Student.objects.all()
    grades = Grade.objects.all()
    classes = Class.objects.all()

    # پنل معلم فقط آمار کلاس‌ها/دانش‌آموزان خودش را می‌بیند، نه کل آموزشگاه را.
    if role == 'teacher':
        students = students.filter(_student_owner_q(teacher_id))
        grades = grades.filter(Q(teacher_id=teacher_id) | _student_owner_q(teacher_id, prefix='student__'))
        classes = classes.filter(teacher_id=teacher_id)

    totals = [g.total for g in grades]
    avg = round(sum(totals) / len(totals), 1) if totals else None
    active_term = Term.objects.filter(status='active').first()
    activities = Activity.objects.order_by('-created_at')[:10]
    setting = get_setting()

    return Response({
        'student_count': students.count(),
        'grade_count': grades.count(),
        'teacher_count': Teacher.objects.count() if role == 'admin' else None,
        'average': avg,
        'active_term': active_term.name if active_term else None,
        'class_count': classes.count(),
        'term_count': Term.objects.count(),
        'sms_sent_count': grades.filter(sms_sent=True).count(),
        'school_name': setting.school_name,
        'activities': ActivitySerializer(activities, many=True).data if role == 'admin' else [],
        'grade_distribution': _grade_distribution(grades),
    })


@api_view(['GET'])
@permission_classes([IsAdminSession])
def activities_view(request):
    """همه‌ی فعالیت‌های اخیر (نه فقط ۱۰ موردی که در داشبورد نشان داده می‌شود).
    log_activity خودش همیشه فقط ۱۰۰ رکورد آخر را نگه می‌دارد، پس این لیست
    هم حداکثر همان ۱۰۰ مورد را برمی‌گرداند."""
    activities = Activity.objects.order_by('-created_at')
    return Response({'activities': ActivitySerializer(activities, many=True).data})


def _grade_distribution(grades):
    """Buckets aligned with the grading labels: مردود / مشروط / خوب / عالی / ممتاز."""
    buckets = [0, 0, 0, 0, 0]
    for g in grades:
        t = g.total
        if t < 60: buckets[0] += 1        # مردود
        elif t < 70: buckets[1] += 1       # مشروط
        elif t < 80: buckets[2] += 1       # خوب
        elif t < 90: buckets[3] += 1       # عالی
        else: buckets[4] += 1              # ممتاز
    return buckets


# ── Teachers ─────────────────────────────────────────────

class TeacherViewSet(viewsets.ModelViewSet):
    queryset = Teacher.objects.all()
    serializer_class = TeacherSerializer

    def get_permissions(self):
        # مشاهده‌ی لیست (بدون رمز عبور — نگاه کنید به get_serializer_class) برای
        # هر کاربر لاگین‌شده آزاد است چون فرم‌های افزودن کلاس/دانش‌آموز به آن
        # نیاز دارند؛ اما مدیریت کامل اساتید (افزودن/ویرایش/حذف) فقط با مدیر
        # سیستم است — این بخشِ «تفکیک کامل دسترسی مدیر و معلم» است.
        if self.action in ('create', 'update', 'partial_update', 'destroy'):
            return [IsAdminSession()]
        return [IsLoggedInViaSession()]

    def get_serializer_class(self):
        if _session_role(self.request) != 'admin':
            return TeacherPublicSerializer
        return TeacherSerializer

    def perform_create(self, serializer):
        raw_password = serializer.validated_data.get('password') or ''
        if not raw_password:
            raise ValidationError({'password': 'رمز عبور برای استاد جدید الزامی است.'})
        obj = serializer.save(password=make_password(raw_password))
        log_activity('👨‍🏫', f'استاد {obj.name} اضافه شد')

    def perform_update(self, serializer):
        # اگر فیلد رمز عبور خالی فرستاده شود، یعنی «بدون تغییر» — رمز فعلی
        # (که هش‌شده است) دست‌نخورده باقی می‌ماند و دوباره هش نمی‌شود.
        raw_password = serializer.validated_data.get('password') or ''
        extra = {'password': make_password(raw_password)} if raw_password else {}
        obj = serializer.save(**extra)
        log_activity('✏️', f'استاد {obj.name} ویرایش شد')

    def perform_destroy(self, instance):
        name = instance.name
        instance.delete()
        log_activity('🗑', f'استاد {name} حذف شد')


# ── Terms ────────────────────────────────────────────────

class TermViewSet(viewsets.ModelViewSet):
    queryset = Term.objects.all()
    serializer_class = TermSerializer

    def get_permissions(self):
        # لیست ترم‌ها برای استاد هم لازم است (فیلتر کارنامه/ثبت نمره)، اما
        # تعریف/ویرایش/حذف/فعال‌سازی ترم فقط کار مدیر است.
        if self.action in ('create', 'update', 'partial_update', 'destroy', 'activate'):
            return [IsAdminSession()]
        return [IsLoggedInViaSession()]

    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        Term.objects.all().update(status='closed')
        term = self.get_object()
        term.status = 'active'
        term.save()
        log_activity('📅', f'ترم {term.name} فعال شد')
        return Response({'status': 'ok'})

    def perform_create(self, serializer):
        obj = serializer.save()
        log_activity('📅', f'ترم {obj.name} تعریف شد')

    def destroy(self, request, *args, **kwargs):
        # طبق طراحیِ سیستم، یک ترمِ تمام‌شده باید به‌عنوان سابقه در پلتفرم
        # بماند (نه پاک شود) — پس اگر این ترم واقعاً استفاده شده (کلاس یا
        # کارنامه دارد)، حذفش را رد می‌کنیم تا آن تاریخچه برای همیشه از
        # بین نرود. راهِ درستِ «تمام کردن» یک ترم، تغییر وضعیتش به «بسته»
        # است (از طریق ویرایش ترم)، نه حذف آن.
        instance = self.get_object()
        grade_count = Grade.objects.filter(term=instance).count()
        class_count = Class.objects.filter(term=instance).count()
        if grade_count or class_count:
            return Response({
                'error': f'این ترم قابل‌حذف نیست چون {class_count} کلاس و {grade_count} کارنامه به آن '
                         f'وابسته‌اند و حذفش آن‌ها را هم برای همیشه پاک می‌کند. اگر ترم تمام شده، به‌جای '
                         f'حذف، در ویرایشِ ترم وضعیتش را «بسته» بگذارید تا به‌عنوان سابقه در سیستم بماند.'
            }, status=400)
        name = instance.name
        instance.delete()
        log_activity('🗑', f'ترم {name} حذف شد')
        return Response(status=204)


# ── Classes ──────────────────────────────────────────────

class ClassViewSet(viewsets.ModelViewSet):
    queryset = Class.objects.select_related('teacher', 'term').all()
    serializer_class = ClassSerializer

    def get_permissions(self):
        if self.action in ('create', 'update', 'partial_update', 'destroy'):
            return [IsAdminSession()]
        return [IsLoggedInViaSession()]

    def get_queryset(self):
        qs = super().get_queryset()
        # پنل معلم: «مشاهده فقط کلاس‌های اختصاص‌داده‌شده» — یک استاد فقط
        # کلاس‌های خودش را می‌بیند، نه کلاس‌های سایر اساتید را.
        if _session_role(self.request) == 'teacher':
            qs = qs.filter(teacher_id=_session_teacher_id(self.request))
        return qs

    def perform_create(self, serializer):
        obj = serializer.save()
        log_activity('🏫', f'کلاس {obj.name} تعریف شد')

    def destroy(self, request, *args, **kwargs):
        # همان اصل ترم‌ها: چون Enrollment با CASCADE به کلاس وصل است، حذفِ
        # یک کلاس که سابقه‌ی واقعی دارد (دانش‌آموزِ فعلی یا Enrollment) کل آن
        # تاریخچه را هم برای همیشه پاک می‌کند — دقیقاً همان چیزی که این
        # سیستم قرار است از آن جلوگیری کند. کلاس‌های خالی و بدون سابقه
        # (مثلاً یک کلاسِ اشتباهی که هرگز دانش‌آموزی نگرفته) هنوز به‌راحتی
        # قابل‌حذف‌اند.
        instance = self.get_object()
        enrolled = instance.enrollments.count()
        current = instance.student_set.count()
        if enrolled or current:
            return Response({
                'error': f'این کلاس قابل‌حذف نیست چون {enrolled} دانش‌آموز (فعلی یا سابق) در سابقه‌اش '
                         f'ثبت شده و حذفش آن سابقه را برای همیشه پاک می‌کند. اگر این کلاس دیگر استفاده '
                         f'نمی‌شود، همین‌طور بدون دانش‌آموزِ فعلی رهایش کنید — به‌عنوان سابقه در سیستم '
                         f'می‌ماند و در تبِ ترمِ خودش قابل‌مرور خواهد بود.'
            }, status=400)
        name = instance.name
        instance.delete()
        log_activity('🗑', f'کلاس {name} حذف شد')
        return Response(status=204)

    @action(detail=True, methods=['get'])
    def roster(self, request, pk=None):
        """
        فهرست دانش‌آموزانِ این کلاس: هم دانش‌آموزانِ *فعلی* (class_ref آن‌ها
        همین کلاس است)، هم دانش‌آموزانِ *سابق* (طبق Enrollment زمانی در این
        کلاس بوده‌اند ولی الان کلاسشان چیز دیگری است — یعنی جابه‌جا شده‌اند).
        این دومی دقیقاً همان چیزی است که پیش از افزودن مدل Enrollment قابل‌دیدن
        نبود: کلاسِ یک ترمِ قدیمی که همه‌ی دانش‌آموزانش به ترم بعد منتقل
        شده‌اند، دیگر خالی به نظر نمی‌رسد.
        """
        cls = self.get_object()
        current = Student.objects.filter(class_ref_id=cls.id).select_related('class_ref').order_by('name')
        former_qs = (Enrollment.objects.filter(class_ref_id=cls.id)
                     .exclude(student__class_ref_id=cls.id)
                     .select_related('student', 'student__class_ref')
                     .order_by('student__name'))
        former = [{
            'id': e.student_id,
            'name': e.student.name,
            'gender': e.student.gender,
            'moved_to': e.student.class_ref.name if e.student.class_ref_id else None,
        } for e in former_qs]
        return Response({
            'current': StudentSerializer(current, many=True).data,
            'former': former,
        })


# ── Students ─────────────────────────────────────────────

class StudentViewSet(viewsets.ModelViewSet):
    queryset = Student.objects.select_related('class_ref', 'teacher').all()
    serializer_class = StudentSerializer

    def get_permissions(self):
        # پنل معلم: «مشاهده فقط دانش‌آموزان اختصاص‌داده‌شده» — افزودن/ویرایش/
        # حذف دانش‌آموز کار مدیر است. (توجه: تغییر شماره‌تلفن هنگام ثبت نمره
        # از مسیر دیگری — GradeViewSet.create — انجام می‌شود و این محدودیت
        # را دور نمی‌زند، پس گردش‌کار «ثبت نمره» استاد هم‌چنان کار می‌کند.)
        if self.action in ('create', 'update', 'partial_update', 'destroy'):
            return [IsAdminSession()]
        return [IsLoggedInViaSession()]

    def get_queryset(self):
        qs = super().get_queryset()
        if _session_role(self.request) == 'teacher':
            teacher_id = _session_teacher_id(self.request)
            qs = qs.filter(_student_owner_q(teacher_id))
        q = self.request.query_params.get('search', '')
        class_id = self.request.query_params.get('class_id', '')
        teacher_id_f = self.request.query_params.get('teacher_id', '')
        if q:
            qs = qs.filter(name__icontains=q)
        if class_id:
            qs = qs.filter(class_ref_id=class_id)
        if teacher_id_f:
            qs = qs.filter(_student_owner_q(teacher_id_f))
        return qs

    def _resolve_teacher_id(self, class_id, teacher_id):
        """اگر دانش‌آموز به کلاسی اختصاص داده شود، مالکِ واقعی همیشه استادِ
        همان کلاس است — هر چه هم در teacherId فرستاده شده باشد نادیده گرفته
        می‌شود. این از ناهماهنگی بین classId و teacherId جلوگیری می‌کند که
        باعث می‌شد یک دانش‌آموز هم‌زمان برای دو استاد نمایش داده شود."""
        if class_id:
            cls = Class.objects.filter(id=class_id).first()
            if cls:
                return cls.teacher_id
        return teacher_id

    def _record_enrollment(self, student, class_id):
        """هر بار دانش‌آموزی به کلاسی اختصاص داده می‌شود، یک رکورد Enrollment
        ثبت می‌کند تا سابقه‌ی کلاس‌های قبلی حفظ شود — حتی اگر بعداً دانش‌آموز
        جابه‌جا شود یا خودِ کلاس حذف/بازنام‌گذاری شود. class_name_snapshot
        نامِ کلاس را در همین لحظه (نه بعداً) کپی نگه می‌دارد."""
        if not class_id:
            return
        cls = Class.objects.filter(id=class_id).first()
        if not cls:
            return
        Enrollment.objects.get_or_create(
            student=student, class_ref_id=class_id,
            defaults={'term_id': cls.term_id, 'class_name_snapshot': cls.name},
        )

    def create(self, request, *args, **kwargs):
        data = request.data.copy()
        class_id = data.get('classId') or None
        teacher_id = self._resolve_teacher_id(class_id, data.get('teacherId') or None)
        s = Student(
            name=data.get('name', ''),
            gender=data.get('gender') or 'boy',
            phone=data.get('phone', ''),
            class_ref_id=class_id,
            teacher_id=teacher_id,
            date=data.get('date', ''),
        )
        s.save()
        self._record_enrollment(s, class_id)
        log_activity('👤', f'دانش‌آموز {s.name} افزوده شد')
        return Response(StudentSerializer(s).data, status=201)

    def update(self, request, *args, **kwargs):
        data = request.data.copy()
        instance = self.get_object()
        old_class_id = instance.class_ref_id
        if 'name' in data:
            instance.name = data.get('name', instance.name)
        if 'gender' in data:
            instance.gender = data.get('gender', instance.gender)
        if 'phone' in data:
            instance.phone = data.get('phone', instance.phone)
        # نکته‌ی مهم: این دو فیلد را فقط زمانی تغییر می‌دهیم که واقعاً در
        # درخواست فرستاده شده باشند. قبلاً حتی یک PATCH جزئی (مثلاً فقط
        # تغییر کلاس) به‌صورت ناخواسته استاد دانش‌آموز را هم پاک می‌کرد،
        # چون این خط همیشه اجرا می‌شد، حتی اگر teacherId اصلاً در درخواست
        # نبود.
        if 'classId' in data:
            instance.class_ref_id = data.get('classId') or None
        if 'classId' in data or 'teacherId' in data:
            new_class_id = instance.class_ref_id
            new_teacher_id = data.get('teacherId') if 'teacherId' in data else instance.teacher_id
            instance.teacher_id = self._resolve_teacher_id(new_class_id, new_teacher_id or None)
        instance.save()
        if 'classId' in data:
            self._record_enrollment(instance, instance.class_ref_id)

        # لاگ دقیق جابه‌جایی کلاس — قبلاً فقط «دانش‌آموز افزوده شد» یا حذف
        # ثبت می‌شد و هیچ ردی از این‌که چه زمانی و از کدام کلاس به کدام کلاس
        # منتقل شده باقی نمی‌ماند؛ همین ردیابی مشکلات مشابه باگ قبلی را سخت
        # می‌کرد.
        if 'classId' in data and instance.class_ref_id != old_class_id:
            old_cls = Class.objects.filter(id=old_class_id).first() if old_class_id else None
            new_cls = Class.objects.filter(id=instance.class_ref_id).first() if instance.class_ref_id else None
            if old_cls and new_cls:
                log_activity('🔀', f'دانش‌آموز {instance.name} از کلاس {old_cls.name} به کلاس {new_cls.name} منتقل شد')
            elif new_cls:
                log_activity('🔀', f'دانش‌آموز {instance.name} به کلاس {new_cls.name} اضافه شد')
            elif old_cls:
                log_activity('🔀', f'دانش‌آموز {instance.name} از کلاس {old_cls.name} خارج شد')

        return Response(StudentSerializer(instance).data)

    def perform_destroy(self, instance):
        name = instance.name
        instance.delete()
        log_activity('🗑', f'دانش‌آموز {name} حذف شد')


# ── Grades ───────────────────────────────────────────────

class GradeViewSet(viewsets.ModelViewSet):
    queryset = Grade.objects.select_related('student', 'term', 'teacher', 'student__class_ref').all()
    serializer_class = GradeSerializer

    def get_permissions(self):
        # پنل معلم: «ثبت و ویرایش نمرات دانش‌آموزان خود، و مشاهده‌ی کارنامه» —
        # اما حذف یک کارنامه‌ی ثبت‌شده و ارسال پیامک کارنامه (mark_sms) فقط
        # کار مدیر است. استاد می‌تواند نمره ثبت/ویرایش کند و کارنامه را ببیند
        # (لیست/جزئیات همچنان با IsLoggedInViaSession باز است) اما اجازه‌ی
        # اطلاع‌رسانی پیامکی به خانواده‌ها را ندارد.
        if self.action in ('destroy', 'mark_sms'):
            return [IsAdminSession()]
        return [IsLoggedInViaSession()]

    def get_queryset(self):
        qs = super().get_queryset()
        if _session_role(self.request) == 'teacher':
            teacher_id = _session_teacher_id(self.request)
            # قبلاً اینجا Q(student__teacher_id=…) | Q(student__class_ref__teacher_id=…)
            # با «یا» ترکیب می‌شد — یعنی اگر دانش‌آموزی جابه‌جا می‌شد (مثلاً ترم جدید،
            # کلاس/استاد جدید) ولی فیلد student.teacher_id هنوز به استاد قبلی اشاره
            # داشت، همان استادِ قبلی هم در نتایج این کوئری (نمرات) ظاهر می‌شد — یک
            # نوع «تداخل ترم» دیگر. _student_owner_q همان منطقِ درست‌شده‌ای است که
            # در dashboard_view استفاده می‌شود: وقتی دانش‌آموز کلاس دارد، فقط استادِ
            # همان کلاس مالک است (نه هر دو).
            qs = qs.filter(Q(teacher_id=teacher_id) | _student_owner_q(teacher_id, prefix='student__'))
        term_id = self.request.query_params.get('term_id', '')
        teacher_id_f = self.request.query_params.get('teacher_id', '')
        q = self.request.query_params.get('search', '')
        if term_id:
            qs = qs.filter(term_id=term_id)
        if teacher_id_f:
            qs = qs.filter(teacher_id=teacher_id_f)
        if q:
            qs = qs.filter(student__name__icontains=q)
        return qs

    def create(self, request, *args, **kwargs):
        data = request.data
        student_id = data.get('studentId')
        term_id = data.get('termId')

        role = _session_role(request)
        if role == 'teacher':
            student = get_object_or_404(Student, id=student_id)
            if not _teacher_owns_student(_session_teacher_id(request), student):
                return Response({'error': 'شما اجازه‌ی ثبت نمره برای این دانش‌آموز را ندارید.'},
                                 status=status.HTTP_403_FORBIDDEN)

        def clamp(val, max_val):
            v = float(val or 0)
            return max(0, min(max_val, v))

        grade, created = Grade.objects.get_or_create(
            student_id=student_id,
            term_id=term_id,
        )
        grade.teacher_id = data.get('teacherId') or None
        grade.phone = data.get('phone', '')
        grade.final_exam = clamp(data.get('final_exam', 0), 40)
        grade.midterm_exam = clamp(data.get('midterm_exam', 0), 30)
        grade.reading = clamp(data.get('reading', 0), 5)
        grade.writing = clamp(data.get('writing', 0), 5)
        grade.listening = clamp(data.get('listening', 0), 5)
        grade.speaking = clamp(data.get('speaking', 0), 5)
        grade.discipline = clamp(data.get('discipline', 0), 5)
        grade.progress = clamp(data.get('progress', 0), 5)
        grade.date = data.get('date', '')
        grade.save()

        student = Student.objects.get(id=student_id)
        student.phone = grade.phone
        student.save()

        log_activity('📝', f'نمرات {student.name} ثبت شد')
        return Response(GradeSerializer(grade).data, status=200)

    @action(detail=True, methods=['post'])
    def mark_sms(self, request, pk=None):
        grade = self.get_object()
        setting = get_setting()

        if not setting.sms_enabled:
            return Response(
                {'error': 'ارسال پیامک فعال نیست. در تنظیمات سرویس پیامک را فعال کنید.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not grade.phone:
            return Response({'error': 'شماره تلفن برای این دانش‌آموز ثبت نشده است.'},
                             status=status.HTTP_400_BAD_REQUEST)

        # لینک صفحه‌ی نمایش کارنامه (نه دانلود مستقیم PDF) — در همان صفحه
        # والدین می‌توانند کارنامه را ببینند و در صورت نیاز خودشان دکمه‌ی
        # دانلود PDF را بزنند.
        report_url = f'{setting.site_url.rstrip("/")}/report/{grade.token}/'

        message = render_sms_template(
            setting.sms_tpl_report_card,
            school=setting.school_name, student=grade.student.name,
            **{'class': grade.student.class_ref.name if grade.student.class_ref else ''},
            term=grade.term.name, total=grade.total, grade_label=grade.grade_label,
            link=report_url,
        )

        try:
            send_sms(api_key=setting.sms_api_key, sender=setting.sms_sender,
                      receptor=grade.phone, message=message)
        except SMSError as e:
            log_activity('⚠️', f'خطا در ارسال پیامک به {grade.student.name}: {e}')
            return Response({'error': str(e)}, status=status.HTTP_502_BAD_GATEWAY)

        grade.sms_sent = True
        grade.save()
        log_activity('📩', f'پیامک کارنامه {grade.student.name} ارسال شد')
        return Response({'status': 'ok'})

    def perform_destroy(self, instance):
        student_name = instance.student.name
        term_name = instance.term.name
        instance.delete()
        log_activity('🗑', f'کارنامه‌ی {student_name} (ترم {term_name}) حذف شد')


# ── Announcements (اطلاعیه و پیامک گروهی) ─────────────────
#
# فقط مدیر می‌تواند اطلاعیه بسازد و ارسال کند — این بخش «پنل مدیریت» است.
# مدیر عنوان + متن دلخواه می‌نویسد، یک یا چند کلاس (یا «ارسال به همه») را
# انتخاب می‌کند، و پیامک متنی آزاد (نه با الگوی از پیش تاییدشده‌ی Lookup،
# چون متن هر بار دلخواه و متفاوت است) برای دانش‌آموزان همان کلاس‌ها ارسال
# می‌شود. کاربردها طبق مستند پروژه: شروع ترم، تعطیلی کلاس، تخفیف، تغییر
# ساعت کلاس، آزمون‌ها و غیره.
class AnnouncementViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminSession]
    queryset = Announcement.objects.prefetch_related('classes').all()
    serializer_class = AnnouncementSerializer
    http_method_names = ['get', 'post', 'delete', 'head', 'options']

    def create(self, request, *args, **kwargs):
        title = (request.data.get('title') or '').strip()
        body = (request.data.get('body') or '').strip()
        class_ids = request.data.get('classIds') or []
        send_to_all = request.data.get('sendToAll') in (True, 'true', 'True', '1', 1)

        if not title or not body:
            return Response({'error': 'عنوان و متن اطلاعیه الزامی است.'}, status=400)
        if not send_to_all and not class_ids:
            return Response({'error': 'حداقل یک کلاس انتخاب کنید یا گزینه «ارسال به همه» را بزنید.'}, status=400)

        setting = get_setting()
        if not setting.sms_enabled:
            return Response({'error': 'ارسال پیامک فعال نیست. در تنظیمات سرویس پیامک را فعال کنید.'}, status=400)

        if send_to_all:
            qs = Student.objects.exclude(phone='')
        else:
            qs = Student.objects.filter(class_ref_id__in=class_ids).exclude(phone='')

        # ارسال برای هر شماره فقط یک‌بار (اگر خانواده‌ای چند فرزند هم‌کلاس/هم‌شماره داشته باشد)
        seen_phones, targets = set(), []
        for s in qs:
            if s.phone not in seen_phones:
                seen_phones.add(s.phone)
                targets.append(s)

        if not targets:
            return Response({'error': 'هیچ دانش‌آموزی با شماره تلفن ثبت‌شده در این انتخاب یافت نشد.'}, status=400)

        message = f'{setting.school_name}\n\nاطلاعیه: {title}\n\n{body}'
        sent = failed = 0
        for s in targets:
            try:
                send_sms(api_key=setting.sms_api_key, sender=setting.sms_sender,
                          receptor=s.phone, message=message)
                sent += 1
            except SMSError:
                failed += 1

        ann = Announcement.objects.create(title=title, body=body, send_to_all=send_to_all,
                                           sent_count=sent, failed_count=failed)
        if not send_to_all:
            ann.classes.set(class_ids)

        suffix = f' ({failed} ناموفق)' if failed else ''
        log_activity('📢', f'اطلاعیه «{title}» برای {sent} نفر ارسال شد{suffix}')
        return Response(AnnouncementSerializer(ann).data, status=201)


# ── Attendance (حضور و غیاب) ───────────────────────────────
#
# برای هر جلسه‌ی یک کلاس در یک تاریخ مشخص، وضعیت هر دانش‌آموز (حاضر/غایب/
# تأخیر) ثبت می‌شود. برخلاف نسخه‌ی قبلی، ثبتِ حضور و غیاب دیگر خودش پیامک
# نمی‌فرستد — ارسال پیامک یک اکشن جداگانه و صریح است (send_session_sms)
# که از پایین همان فرم یا از تاریخچه‌ی جلسات صدا زده می‌شود، تا استاد
# کنترل و آگاهی کامل روی زمان اطلاع‌رسانی به خانواده‌ها داشته باشد.
class AttendanceViewSet(viewsets.ModelViewSet):
    queryset = Attendance.objects.select_related('student', 'class_ref', 'teacher').all()
    serializer_class = AttendanceSerializer

    def get_permissions(self):
        # مسیر رسمی و امنِ ثبت حضور و غیاب برای استاد فقط bulk_save است (که
        # مالکیت کلاس را بررسی می‌کند). create/update مستقیم (که این
        # بررسی‌ها را ندارند) فقط برای مدیر باز است تا از یک مسیر جانبیِ
        # بدون اعتبارسنجی برای استاد جلوگیری شود.
        if self.action in ('create', 'update', 'partial_update', 'destroy'):
            return [IsAdminSession()]
        return [IsLoggedInViaSession()]

    def get_queryset(self):
        qs = super().get_queryset()
        if _session_role(self.request) == 'teacher':
            qs = qs.filter(class_ref__teacher_id=_session_teacher_id(self.request))
        class_id = self.request.query_params.get('class_id', '')
        date = self.request.query_params.get('date', '')
        student_id = self.request.query_params.get('student_id', '')
        if class_id:
            qs = qs.filter(class_ref_id=class_id)
        if date:
            qs = qs.filter(date=date)
        if student_id:
            qs = qs.filter(student_id=student_id)
        return qs

    @action(detail=False, methods=['post'])
    def bulk_save(self, request):
        """
        ثبت حضور و غیاب یک کلاس کامل برای یک تاریخ، در یک درخواست:
        {classId, date, records: [{studentId, status}, ...]}
        فقط ثبت می‌کند — پیامک نمی‌فرستد (نگاه کنید به send_session_sms).
        """
        class_id = request.data.get('classId')
        date = (request.data.get('date') or '').strip()
        records = request.data.get('records') or []

        if not class_id or not date:
            return Response({'error': 'انتخاب کلاس و تاریخ الزامی است.'}, status=400)

        cls = get_object_or_404(Class, id=class_id)
        role = _session_role(request)
        if role == 'teacher' and cls.teacher_id != _session_teacher_id(request):
            return Response({'error': 'شما به این کلاس دسترسی ندارید.'}, status=403)

        saved = 0

        for r in records:
            status_val = r.get('status')
            if status_val not in ('present', 'absent', 'late'):
                continue
            try:
                student = Student.objects.get(id=r.get('studentId'))
            except (Student.DoesNotExist, TypeError, ValueError):
                continue

            att, _created = Attendance.objects.update_or_create(
                student=student, class_ref=cls, date=date,
                defaults={'status': status_val, 'teacher_id': cls.teacher_id},
            )
            saved += 1

        log_activity('🗓️', f'حضور و غیاب کلاس {cls.name} برای تاریخ {date} ثبت شد ({saved} دانش‌آموز)')
        return Response({'status': 'ok', 'saved': saved})

    @action(detail=False, methods=['post'])
    def send_session_sms(self, request):
        """
        ارسال پیامک برای دانش‌آموزانی که در یک «جلسه» (یک کلاس در یک تاریخ
        مشخص) «غایب» یا «تأخیر» ثبت شده‌اند — به شماره‌ی والدینِ ثبت‌شده در
        پروفایل دانش‌آموز (Student.phone). فقط رکوردهایی که هنوز پیامکشان
        ارسال نشده (sms_sent=False) در نظر گرفته می‌شوند، پس این اکشن را
        چندبار (مثلاً بعد از ویرایش جلسه) صدا زدن، پیامک تکراری نمی‌فرستد.

        دکمه‌ی «📩 ارسال پیامک» هم در پایین فرم ثبت حضور و غیاب (بلافاصله
        بعد از ثبت همان جلسه) و هم روی هر ردیف از تاریخچه‌ی «جلسات اخیر»
        (برای ارسال دیرتر یا ارسال دوباره) همین اکشن را صدا می‌زند.
        """
        class_id = request.data.get('classId')
        date = (request.data.get('date') or '').strip()

        if not class_id or not date:
            return Response({'error': 'انتخاب کلاس و تاریخ الزامی است.'}, status=400)

        cls = get_object_or_404(Class, id=class_id)
        role = _session_role(request)
        if role == 'teacher' and cls.teacher_id != _session_teacher_id(request):
            return Response({'error': 'شما به این کلاس دسترسی ندارید.'}, status=403)

        setting = get_setting()
        if not setting.sms_enabled:
            return Response({'error': 'ارسال پیامک فعال نیست. در تنظیمات سرویس پیامک را فعال کنید.'},
                             status=400)

        targets = Attendance.objects.filter(
            class_ref_id=class_id, date=date, status__in=('absent', 'late'), sms_sent=False,
        ).select_related('student')

        status_word = {'absent': 'غیبت', 'late': 'تأخیر'}
        template_by_status = {
            'absent': setting.sms_tpl_attendance_absent,
            'late': setting.sms_tpl_attendance_late,
        }
        sent = failed = no_phone = 0
        for att in targets:
            if not att.student.phone:
                no_phone += 1
                continue
            message = render_sms_template(
                template_by_status[att.status],
                school=setting.school_name, student=att.student.name,
                **{'class': cls.name}, date=date,
            )
            try:
                send_sms(api_key=setting.sms_api_key, sender=setting.sms_sender,
                          receptor=att.student.phone, message=message)
                att.sms_sent = True
                att.save(update_fields=['sms_sent'])
                sent += 1
            except SMSError:
                failed += 1

        if sent or failed:
            suffix = f' — {failed} ناموفق' if failed else ''
            log_activity('📩', f'پیامک حضور و غیاب کلاس {cls.name} ({date}): {sent} ارسال شد{suffix}')

        return Response({'status': 'ok', 'sent': sent, 'failed': failed, 'no_phone': no_phone})

    @action(detail=False, methods=['post'])
    def delete_session(self, request):
        """
        حذف کامل یک «جلسه»‌ی حضور و غیاب — یعنی همه‌ی رکوردهای ثبت‌شده برای
        یک کلاس در یک تاریخ مشخص، با یک درخواست: {classId, date}

        همان الگوی امنیتیِ bulk_save: مسیر رسمی برای استاد است (نه create/
        update/destroy مستقیم روی هر رکورد که فقط مدیر اجازه دارد)، و مالکیت
        کلاس بررسی می‌شود تا استاد نتواند جلسه‌ی کلاسِ استاد دیگری را حذف کند.

        «ویرایش» جلسه نیازی به اکشن جداگانه ندارد: چون Attendance.unique_together
        روی (student, class_ref, date) است، فراخوانی دوباره‌ی bulk_save برای
        همان کلاس/تاریخ با وضعیت‌های جدید، رکوردهای قبلی را به‌روزرسانی می‌کند
        (update_or_create) — یعنی خودِ فرم ثبت حضور و غیاب، فرم ویرایش هم هست؛
        فقط کافی‌ست فرانت‌اند آن جلسه را دوباره در فرم بارگذاری کند.
        """
        class_id = request.data.get('classId')
        date = (request.data.get('date') or '').strip()

        if not class_id or not date:
            return Response({'error': 'انتخاب کلاس و تاریخ الزامی است.'}, status=400)

        cls = get_object_or_404(Class, id=class_id)
        role = _session_role(request)
        if role == 'teacher' and cls.teacher_id != _session_teacher_id(request):
            return Response({'error': 'شما به این کلاس دسترسی ندارید.'}, status=403)

        qs = Attendance.objects.filter(class_ref_id=class_id, date=date)
        count = qs.count()
        if not count:
            return Response({'error': 'جلسه‌ای با این کلاس و تاریخ یافت نشد.'}, status=404)
        qs.delete()

        log_activity('🗑️', f'حضور و غیاب کلاس {cls.name} برای تاریخ {date} حذف شد ({count} دانش‌آموز)')
        return Response({'status': 'ok', 'deleted': count})


# ── Disciplinary Records (موارد انضباطی) ───────────────────
#
# ثبت یک مورد انضباطی دیگر خودش پیامک نمی‌فرستد — ارسال پیامک یک اکشن
# جداگانه و صریح است (send_sms روی همان رکورد)، دقیقاً مثل حضور و غیاب،
# تا استاد آگاهانه تصمیم بگیرد چه زمانی خانواده مطلع شود.
class DisciplinaryRecordViewSet(viewsets.ModelViewSet):
    queryset = DisciplinaryRecord.objects.select_related('student', 'class_ref', 'teacher').all()
    serializer_class = DisciplinaryRecordSerializer
    http_method_names = ['get', 'post', 'delete', 'head', 'options']

    def get_permissions(self):
        if self.action == 'destroy':
            return [IsAdminSession()]
        return [IsLoggedInViaSession()]

    def get_queryset(self):
        qs = super().get_queryset()
        if _session_role(self.request) == 'teacher':
            teacher_id = _session_teacher_id(self.request)
            # قبلاً Q(student__teacher_id=…) هم با «یا» اضافه شده بود — یعنی چون
            # student.teacher_id فیلدی مستقل و قابل‌تغییر است (نه یک عکس‌فوری
            # لحظه‌ی ثبت رکورد)، اگر دانش‌آموزی بعداً به استاد/کلاس دیگری منتقل
            # می‌شد، استادِ فعلیِ او علاوه‌بر سوابق واقعیِ خودش، سوابق انضباطیِ
            # ترم‌های قبلی (که اصلاً کلاس آن استاد نبوده) را هم می‌دید. class_ref
            # (کلاسی که رکورد واقعاً برایش ثبت شده) به‌تنهایی معیار درستی است —
            # همان الگویی که AttendanceViewSet هم استفاده می‌کند.
            qs = qs.filter(Q(teacher_id=teacher_id) | Q(class_ref__teacher_id=teacher_id))
        student_id = self.request.query_params.get('student_id', '')
        class_id = self.request.query_params.get('class_id', '')
        if student_id:
            qs = qs.filter(student_id=student_id)
        if class_id:
            qs = qs.filter(class_ref_id=class_id)
        return qs

    def create(self, request, *args, **kwargs):
        student_id = request.data.get('studentId')
        items = request.data.get('items') or []
        note = (request.data.get('note') or '').strip()
        date = (request.data.get('date') or '').strip()

        student = get_object_or_404(Student, id=student_id)
        role = _session_role(request)
        teacher_id = _session_teacher_id(request)
        if role == 'teacher' and not _teacher_owns_student(teacher_id, student):
            return Response({'error': 'شما به این دانش‌آموز دسترسی ندارید.'}, status=403)

        valid_codes = dict(DisciplinaryRecord.ITEM_CHOICES)
        items = [i for i in items if i in valid_codes]
        if not items:
            return Response({'error': 'حداقل یک مورد انضباطی انتخاب کنید.'}, status=400)

        rec = DisciplinaryRecord.objects.create(
            student=student,
            class_ref=student.class_ref,
            teacher_id=teacher_id or student.teacher_id,
            items=','.join(items),
            note=note,
            date=date,
        )

        log_activity('⚠️', f'مورد انضباطی برای {student.name} ثبت شد')
        return Response(DisciplinaryRecordSerializer(rec).data, status=201)

    @action(detail=True, methods=['post'])
    def send_sms(self, request, pk=None):
        """
        ارسال پیامک این مورد انضباطی به شماره‌ی والدینِ ثبت‌شده در پروفایل
        دانش‌آموز. self.get_object() از get_queryset بالا رد می‌شود، پس یک
        استاد فقط می‌تواند برای دانش‌آموزان خودش این اکشن را صدا بزند —
        برای بقیه خودکار ۴۰۴ می‌گیرد.
        """
        rec = self.get_object()
        setting = get_setting()

        if not setting.sms_enabled:
            return Response({'error': 'ارسال پیامک فعال نیست. در تنظیمات سرویس پیامک را فعال کنید.'},
                             status=400)
        if not rec.student.phone:
            return Response({'error': 'شماره تلفن برای این دانش‌آموز ثبت نشده است.'}, status=400)
        if rec.sms_sent:
            return Response({'error': 'پیامک این مورد قبلاً ارسال شده است.'}, status=400)

        valid_codes = dict(DisciplinaryRecord.ITEM_CHOICES)
        labels = [valid_codes.get(code, code) for code in rec.items_list()]
        lines = '\n'.join(f'- {l}' for l in labels)
        note_line = f'\nتوضیح: {rec.note}' if rec.note else ''
        message = render_sms_template(
            setting.sms_tpl_discipline,
            school=setting.school_name, student=rec.student.name,
            **{'class': rec.class_ref.name if rec.class_ref else ''},
            date=rec.date, items=lines, note_line=note_line,
        )

        try:
            send_sms(api_key=setting.sms_api_key, sender=setting.sms_sender,
                      receptor=rec.student.phone, message=message)
        except SMSError as e:
            return Response({'error': str(e)}, status=502)

        rec.sms_sent = True
        rec.save(update_fields=['sms_sent'])
        log_activity('📩', f'پیامک مورد انضباطی {rec.student.name} ارسال شد')
        return Response({'status': 'ok'})


# ── Public Report (no login) ─────────────────────────────

@api_view(['GET'])
def public_report(request, token):
    grade = get_object_or_404(Grade.objects.select_related(
        'student', 'term', 'teacher', 'student__class_ref'), token=token)
    setting = get_setting()

    # Pick the stamp image matching the student's gender
    stamp = setting.stamp_boys if grade.student.gender == 'boy' else setting.stamp_girls
    stamp_url = request.build_absolute_uri(stamp.url) if stamp else None

    return Response({
        'student_name': grade.student.name,
        'student_gender': grade.student.gender,
        'class_name': grade.student.class_ref.name if grade.student.class_ref else '',
        'teacher_name': grade.teacher.name if grade.teacher else '',
        'term_name': grade.term.name,
        'date': grade.date,
        'final_exam': grade.final_exam,
        'midterm_exam': grade.midterm_exam,
        'reading': grade.reading,
        'writing': grade.writing,
        'listening': grade.listening,
        'speaking': grade.speaking,
        'discipline': grade.discipline,
        'progress': grade.progress,
        'class_activity_total': grade.class_activity_total,
        'total': grade.total,
        'grade_label': grade.grade_label,
        'school_name': setting.school_name,
        'stamp_url': stamp_url,
        'token': grade.token,
    })


# ── Settings ─────────────────────────────────────────────

ALLOWED_STAMP_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp')
MAX_STAMP_SIZE_BYTES = 3 * 1024 * 1024  # ۳ مگابایت


def _validate_stamp_file(f):
    """
    ImageField جنگو فقط وقتی از طریق ModelForm ذخیره شود اعتبارسنجی محتوای
    فایل (با Pillow) را انجام می‌دهد؛ اینجا مستقیم روی instance ست می‌شود
    پس آن بررسی به‌طور خودکار انجام نمی‌شد و هر فایلی (حتی یک HTML/SVG با
    اسکریپت داخلش) با پسوند دلخواه قابل آپلود و سرو شدن از مسیر media بود.
    """
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in ALLOWED_STAMP_EXTENSIONS:
        raise ValueError('فرمت فایل مهر باید یکی از این‌ها باشد: PNG، JPG، JPEG، WEBP')
    if f.size > MAX_STAMP_SIZE_BYTES:
        raise ValueError('حجم فایل مهر نباید بیشتر از ۳ مگابایت باشد.')
    try:
        width, height = get_image_dimensions(f)
    except Exception:
        width = height = None
    if not width or not height:
        raise ValueError('فایل ارسال‌شده یک تصویر معتبر نیست.')


@api_view(['GET', 'POST'])
@permission_classes([IsLoggedInViaSession])
def settings_view(request):
    setting = get_setting()
    if request.method == 'POST':
        # فقط GET (خواندن نام آموزشگاه/آدرس سایت که در کل رابط کاربری لازم است)
        # برای هر کاربر لاگین‌شده آزاد است؛ تغییر تنظیمات فقط کار مدیر است.
        if _session_role(request) != 'admin':
            return Response({'error': 'این عملیات فقط برای مدیر سیستم مجاز است.'},
                             status=status.HTTP_403_FORBIDDEN)
        setting.school_name = request.data.get('school_name', setting.school_name)
        setting.site_url = request.data.get('site_url', setting.site_url)
        if request.data.get('admin_password'):
            setting.admin_password = make_password(request.data['admin_password'])

        # SMS settings
        if 'sms_api_key' in request.data:
            setting.sms_api_key = request.data.get('sms_api_key', '')
        if 'sms_sender' in request.data:
            setting.sms_sender = request.data.get('sms_sender', '')
        if 'sms_enabled' in request.data:
            # FormData sends booleans as the strings "true"/"false"
            val = request.data.get('sms_enabled')
            setting.sms_enabled = val in (True, 'true', 'True', '1', 1)
        # متن قابل‌ویرایش هر نوع پیامک
        if 'sms_tpl_attendance_absent' in request.data:
            setting.sms_tpl_attendance_absent = request.data.get('sms_tpl_attendance_absent', '')
        if 'sms_tpl_attendance_late' in request.data:
            setting.sms_tpl_attendance_late = request.data.get('sms_tpl_attendance_late', '')
        if 'sms_tpl_discipline' in request.data:
            setting.sms_tpl_discipline = request.data.get('sms_tpl_discipline', '')
        if 'sms_tpl_report_card' in request.data:
            setting.sms_tpl_report_card = request.data.get('sms_tpl_report_card', '')

        # School stamp images (multipart/form-data file uploads)
        if 'stamp_boys' in request.FILES:
            try:
                _validate_stamp_file(request.FILES['stamp_boys'])
            except ValueError as e:
                return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
            setting.stamp_boys = request.FILES['stamp_boys']
        if 'stamp_girls' in request.FILES:
            try:
                _validate_stamp_file(request.FILES['stamp_girls'])
            except ValueError as e:
                return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
            setting.stamp_girls = request.FILES['stamp_girls']

        setting.save()
        log_activity('⚙️', 'تنظیمات سیستم ذخیره شد')
        return Response(SettingSerializer(setting, context={'request': request}).data)
    return Response(SettingSerializer(setting, context={'request': request}).data)




# ── SMS Test ─────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAdminSession])
def test_sms(request):
    """ارسال یک پیامک آزمایشی برای بررسی صحت تنظیمات کاوه‌نگار."""
    setting = get_setting()
    phone = request.data.get('phone', '').strip()
    if not phone:
        return Response({'error': 'شماره تلفن برای تست الزامی است.'}, status=400)
    if not setting.sms_api_key:
        return Response({'error': 'کلید API کاوه‌نگار تنظیم نشده است.'}, status=400)

    message = f'پیامک آزمایشی از {setting.school_name} — اتصال با موفقیت برقرار شد ✅'
    try:
        send_sms(api_key=setting.sms_api_key, sender=setting.sms_sender,
                  receptor=phone, message=message)
    except SMSError as e:
        return Response({'error': str(e)}, status=502)

    log_activity('🧪', f'پیامک آزمایشی به {phone} ارسال شد')
    return Response({'status': 'ok'})


# ── Sample Data ──────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAdminSession])
def load_sample_data(request):
    Teacher.objects.all().delete()
    Term.objects.all().delete()
    Class.objects.all().delete()
    Student.objects.all().delete()
    Grade.objects.all().delete()
    Activity.objects.all().delete()

    _sample_pw = make_password('1234')
    t1 = Teacher.objects.create(name='علی احمدی', subject='General English', phone='09121111111', username='teacher1', password=_sample_pw)
    t2 = Teacher.objects.create(name='مریم رضایی', subject='IELTS / Cambridge', phone='09122222222', username='teacher2', password=_sample_pw)
    t3 = Teacher.objects.create(name='رضا کریمی', subject='Business English', phone='09123333333', username='teacher3', password=_sample_pw)

    tr1 = Term.objects.create(name='نیم‌سال اول ۱۴۰۴', start='۱۴۰۴/۰۱/۰۱', end='۱۴۰۴/۰۶/۳۱', status='active')
    Term.objects.create(name='نیم‌سال دوم ۱۴۰۴', start='۱۴۰۴/۰۷/۰۱', end='۱۴۰۴/۱۲/۲۹', status='upcoming')
    Term.objects.create(name='تابستان ۱۴۰۳', start='۱۴۰۳/۰۴/۰۱', end='۱۴۰۳/۰۶/۳۱', status='closed')

    c1 = Class.objects.create(name='Elementary A — گروه ۱', level='Elementary', teacher=t1, capacity=12)
    c2 = Class.objects.create(name='Intermediate B — گروه ۲', level='Intermediate', teacher=t2, capacity=10)
    c3 = Class.objects.create(name='IELTS Prep — گروه ۳', level='Upper-Intermediate', teacher=t2, capacity=8, desc='آمادگی آیلتس')
    c4 = Class.objects.create(name='Business English — گروه ۴', level='Advanced', teacher=t3, capacity=8)

    import random, math
    names = [('علی','رضایی','boy'),('فاطمه','محمدی','girl'),('حسین','کریمی','boy'),('زهرا','احمدی','girl'),('محمد','جعفری','boy'),
             ('مریم','قاسمی','girl'),('امیر','نجفی','boy'),('سارا','طاهری','girl'),('نیلوفر','موسوی','girl'),('کیان','صادقی','boy')]
    phones = ['09121234567','09131234567','09141234567','09151234567','09161234567',
              '09171234567','09181234567','09191234567','09111111111','09112222222']
    classes = [c1,c1,c1,c2,c2,c3,c3,c4,c4,c1]
    teachers = [t1,t1,t1,t2,t2,t2,t2,t3,t3,t1]

    for i,(fn,ln,gender) in enumerate(names):
        s = Student.objects.create(name=f'{fn} {ln}', gender=gender, phone=phones[i],
                                   class_ref=classes[i], teacher=teachers[i], date='۱۴۰۴/۰۱/۱۵')
        def rnd(max_val):
            # random score weighted toward 65-95% of max, rounded to nearest 0.5
            return round((random.random()*0.30 + 0.65) * max_val * 2) / 2
        Grade.objects.create(
            student=s, term=tr1, teacher=teachers[i], phone=phones[i],
            final_exam=rnd(40), midterm_exam=rnd(30),
            reading=rnd(5), writing=rnd(5), listening=rnd(5),
            speaking=rnd(5), discipline=rnd(5), progress=rnd(5),
            date='۱۴۰۴/۰۱/۲۰')

    log_activity('📦', 'داده‌های نمونه بارگذاری شد')
    return Response({'status': 'ok'})


# ── PDF Download ─────────────────────────────────────────

def _generate_report_pdf_bytes(base_url, token):
    """
    نسخه‌ی قابل استفاده‌مجدد از منطق ساخت PDF (بدون بخش HttpResponse) —
    توسط ویو دانلود مستقیم (report_pdf) استفاده می‌شود؛ همان آدرسی که لینک
    پیامک کارنامه (mark_sms) هم مستقیماً به آن اشاره می‌کند.

    این تابع کاملاً با پایتون خالص (xhtml2pdf) کار می‌کند و به هیچ مرورگر یا
    نرم‌افزار سیستمی نیاز ندارد — روی هر هاست لینوکسی (از جمله cPanel) کار
    می‌کند. پارامتر base_url دیگر استفاده نمی‌شود (برای سازگاری با فراخوانی‌های
    قبلی نگه داشته شده) چون دیگر نیازی به باز کردن آدرس در مرورگر نیست.

    Returns:
        (pdf_bytes, error_message) — دقیقاً یکی از این دو مقدار None است.
    """
    from .pdf_render import generate_report_pdf

    grade = get_object_or_404(Grade.objects.select_related(
        'student', 'term', 'teacher', 'student__class_ref'), token=token)
    return generate_report_pdf(grade)


def report_pdf(request, token):
    """
    تولید فایل PDF واقعی کارنامه با کتابخانه‌ی پایتون خالص xhtml2pdf (بدون نیاز
    به مرورگر یا هر نرم‌افزار سیستمی) — سازگار با هاست اشتراکی (cPanel و غیره).
    """
    from django.http import HttpResponse
    from django.utils.html import escape as html_escape
    from urllib.parse import quote

    grade = get_object_or_404(Grade.objects.select_related(
        'student', 'term', 'teacher', 'student__class_ref'), token=token)

    def error_page(title, message, technical=''):
        title, message, technical = html_escape(title), html_escape(message), html_escape(technical)
        tech_html = f'<pre style="background:#f0f0f0;padding:1rem;border-radius:6px;white-space:pre-wrap;font-family:monospace;direction:ltr;text-align:left;font-size:11px;color:#555;max-height:300px;overflow-y:auto;">{technical}</pre>' if technical else ''
        html = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<title>{title}</title>
<style>
body{{font-family:Tahoma,sans-serif;background:#f5f5f5;padding:3rem;direction:rtl;}}
.box{{max-width:700px;margin:0 auto;background:white;border-radius:10px;padding:2rem;
      box-shadow:0 2px 10px rgba(0,0,0,.1);border-right:5px solid #f85149;}}
h2{{color:#f85149;margin-bottom:1rem;}}
</style></head>
<body><div class="box">
<h2>⚠️ {title}</h2>
<p>{message}</p>
{tech_html}
</div></body></html>"""
        return HttpResponse(html, status=500, content_type='text/html; charset=utf-8')

    base_url = request.build_absolute_uri('/')
    pdf_bytes, error = _generate_report_pdf_bytes(base_url, token)

    if error:
        return error_page('فایل PDF ساخته نشد', error)

    # Build a safe filename from the student's name, e.g. "کارنامه-علی-رضایی.pdf"
    safe_name = grade.student.name.strip().replace(' ', '-')
    filename = f'کارنامه-{safe_name}.pdf'

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    # filename* (RFC 5987) ensures non-ASCII (Persian) filenames work across browsers
    response['Content-Disposition'] = (
        f"attachment; filename=karnameh.pdf; filename*=UTF-8''{quote(filename)}"
    )
    return response


# ── Frontend Pages ───────────────────────────────────────

@ensure_csrf_cookie
def index_view(request):
    return render(request, 'karname/index.html')

def report_page(request, token):
    return render(request, 'karname/report_public.html', {'token': token})


# ── Backup / Restore ─────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAdminSession])
def export_backup(request):
    """
    خروجی کامل دیتابیس به فرمت JSON — شامل تمام اساتید، ترم‌ها، کلاس‌ها،
    دانش‌آموزان، کارنامه‌ها و تنظیمات سیستم.
    فایل قابل دانلود و ذخیره روی کامپیوتر و در صورت نیاز، قابل بازگردانی با
    دکمه «وارد کردن پشتیبان» است.
    """
    from django.http import HttpResponse
    import datetime

    setting = get_setting()
    data = {
        'version': 1,
        'exported_at': datetime.datetime.now().isoformat(),
        'school_name': setting.school_name,
        'settings': SettingSerializer(setting).data,
        'teachers': list(Teacher.objects.values()),
        'terms': list(Term.objects.values()),
        'classes': list(Class.objects.values()),
        'students': list(Student.objects.values()),
        'grades': list(Grade.objects.values()),
    }

    filename = f"backup-karnameh-{datetime.date.today()}.json"
    response = HttpResponse(
        json.dumps(data, ensure_ascii=False, indent=2, default=str),
        content_type='application/json; charset=utf-8'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    log_activity('💾', f'پشتیبان‌گیری از دیتابیس انجام شد ({filename})')
    return response


@api_view(['POST'])
@permission_classes([IsAdminSession])
def import_backup(request):
    """
    بازگردانی دیتابیس از یک فایل پشتیبان JSON که قبلاً با دکمه «خروجی پشتیبان»
    گرفته شده است.

    هشدار: این عملیات تمام داده‌های فعلی را پاک کرده و داده‌های فایل پشتیبان
    را جایگزین می‌کند. قبل از اجرا از داده‌های فعلی پشتیبان بگیرید.
    """
    from django.db import transaction

    if 'file' not in request.FILES:
        return Response({'error': 'فایل پشتیبان ارسال نشد.'}, status=400)

    try:
        raw = request.FILES['file'].read().decode('utf-8')
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return Response({'error': f'فایل نامعتبر است: {e}'}, status=400)

    if data.get('version') != 1:
        return Response({'error': 'نسخه فایل پشتیبان پشتیبانی نمی‌شود.'}, status=400)

    try:
        with transaction.atomic():
            # حذف ترتیبی به‌خاطر foreign key
            Grade.objects.all().delete()
            Student.objects.all().delete()
            Class.objects.all().delete()
            Term.objects.all().delete()
            Teacher.objects.all().delete()

            # بازگردانی اساتید — id اصلی حفظ می‌شود چون کلاس‌ها/دانش‌آموزان/کارنامه‌ها
            # با همان id به استاد ارجاع می‌دهند (حذف id باعث خطای FOREIGN KEY می‌شد)
            for t in data.get('teachers', []):
                # اگر این یک فایل پشتیبانِ قدیمی (قبل از رمزنگاری) باشد که هنوز
                # رمز عبور متنی دارد، این‌جا هش می‌شود تا دوباره متنی روی دیتابیس
                # ننشیند.
                pw = t.get('password') or ''
                try:
                    identify_hasher(pw)
                except (ValueError, TypeError):
                    t = {**t, 'password': make_password(pw)}
                Teacher.objects.create(**t)

            # بازگردانی ترم‌ها و کلاس‌ها با id اصلی (برای حفظ روابط)
            for t in data.get('terms', []):
                Term.objects.create(**t)
            for c in data.get('classes', []):
                Class.objects.create(**c)
            for s in data.get('students', []):
                Student.objects.create(**s)
            for g in data.get('grades', []):
                # token اصلی حفظ می‌شود تا لینک‌هایی که قبلاً برای خانواده‌ها
                # پیامک شده، بعد از بازگردانی هم کار کنند
                Grade.objects.create(**g)

            # بازگردانی تنظیمات (بجز رمز عبور ادمین که از فایل نمی‌آید)
            settings_data = data.get('settings', {})
            setting = get_setting()
            for field in ['school_name', 'site_url', 'sms_api_key', 'sms_sender', 'sms_enabled']:
                if field in settings_data:
                    setattr(setting, field, settings_data[field])
            setting.save()

    except Exception as e:
        return Response({'error': f'خطا در بازگردانی: {e}'}, status=500)

    counts = {
        'teachers': Teacher.objects.count(),
        'terms': Term.objects.count(),
        'classes': Class.objects.count(),
        'students': Student.objects.count(),
        'grades': Grade.objects.count(),
    }
    log_activity('📥', f'بازگردانی پشتیبان انجام شد — {counts["students"]} دانش‌آموز، {counts["grades"]} کارنامه')
    return Response({'success': True, 'counts': counts})


@api_view(['POST'])
@permission_classes([IsAdminSession])
def backfill_enrollments(request):
    """
    برخلاف «وارد کردن پشتیبان» (که همه‌چیز را پاک و جایگزین می‌کند)، این
    اکشن کاملاً افزایشی/بی‌خطر است: هیچ داده‌ی فعلی‌ای را پاک یا تغییر
    نمی‌دهد. فقط از روی یک فایل پشتیبانِ قدیمی (مثلاً بکاپِ ترم قبل)،
    رکوردهای Enrollment را برای دانش‌آموزانی که آن زمان در یک کلاس بودند و
    آن کلاس هنوز در دیتابیس فعلی وجود دارد، می‌سازد — تا سابقه‌ی «چه کسی
    کِی کجا بوده» کامل شود، حتی برای جابه‌جایی‌هایی که قبل از وجود این
    قابلیت اتفاق افتاده‌اند.
    """
    if 'file' not in request.FILES:
        return Response({'error': 'فایل پشتیبان ارسال نشد.'}, status=400)

    try:
        raw = request.FILES['file'].read().decode('utf-8')
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return Response({'error': f'فایل نامعتبر است: {e}'}, status=400)

    if data.get('version') != 1:
        return Response({'error': 'نسخه فایل پشتیبان پشتیبانی نمی‌شود.'}, status=400)

    classes_by_id = {c['id']: c for c in data.get('classes', [])}
    existing_class_ids = set(Class.objects.values_list('id', flat=True))
    existing_student_ids = set(Student.objects.values_list('id', flat=True))

    created = skipped_no_class = skipped_no_student = already_had = 0
    for s in data.get('students', []):
        class_id = s.get('class_ref_id')
        if not class_id:
            continue
        if class_id not in existing_class_ids or class_id not in classes_by_id:
            skipped_no_class += 1
            continue
        if s['id'] not in existing_student_ids:
            skipped_no_student += 1
            continue
        cls_snapshot = classes_by_id[class_id]
        obj, was_created = Enrollment.objects.get_or_create(
            student_id=s['id'], class_ref_id=class_id,
            defaults={'term_id': cls_snapshot.get('term_id'),
                      'class_name_snapshot': cls_snapshot.get('name', '')},
        )
        if was_created:
            created += 1
        else:
            already_had += 1

    log_activity('🕘', f'بازسازی سابقه‌ی کلاس‌ها از بکاپ قدیمی — {created} رکورد جدید')
    return Response({
        'success': True,
        'created': created,
        'already_had': already_had,
        'skipped_class_not_found': skipped_no_class,
        'skipped_student_not_found': skipped_no_student,
    })
