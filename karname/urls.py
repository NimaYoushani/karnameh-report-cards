from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'teachers', views.TeacherViewSet)
router.register(r'terms', views.TermViewSet)
router.register(r'classes', views.ClassViewSet)
router.register(r'students', views.StudentViewSet)
router.register(r'grades', views.GradeViewSet)
router.register(r'announcements', views.AnnouncementViewSet, basename='announcement')
router.register(r'attendance', views.AttendanceViewSet, basename='attendance')
router.register(r'discipline', views.DisciplinaryRecordViewSet, basename='discipline')

urlpatterns = [
    path('api/', include(router.urls)),
    path('api/login/', views.login_view),
    path('api/logout/', views.logout_view),
    path('api/session/', views.session_view),
    path('api/dashboard/', views.dashboard_view),
    path('api/activities/', views.activities_view),
    path('api/settings/', views.settings_view),
    path('api/test-sms/', views.test_sms),
    path('api/sample-data/', views.load_sample_data),
    path('api/backup/export/', views.export_backup),
    path('api/backup/import/', views.import_backup),
    path('api/backup/backfill-enrollments/', views.backfill_enrollments),
    path('api/report/<str:token>/', views.public_report),
    path('', views.index_view, name='index'),
    path('report/<str:token>/', views.report_page, name='report_page'),
    path('report/<str:token>/pdf/', views.report_pdf, name='report_pdf'),
]
