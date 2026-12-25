from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.views.static import serve

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('karname.urls')),
]

# فایل‌های media (مهر آموزشگاه) را همیشه Django سرو می‌کند —
# چه DEBUG=True باشد چه False (روی cPanel که Nginx/Apache خودش
# نمی‌تواند مستقیم مسیر media را serve کند).
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]
