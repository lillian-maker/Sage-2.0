from django.urls import path
from django.contrib import admin
from . import desktop_auth, desktop_billing, desktop_store, payments, store_keys, store_mcp, store_web, views

urlpatterns = [path('sales/', admin.site.urls), path('health/live', views.health),
               path('health/ready', views.health, {'readiness': True}),
               path('api/desktop/account', desktop_auth.desktop_account),
               path('api/desktop/billing', desktop_billing.desktop_billing),
               path('api/desktop/orders', desktop_billing.desktop_orders),
               path('api/desktop/orders/<uuid:order_id>', desktop_billing.desktop_order_detail),
               path('api/desktop/subscriptions', desktop_billing.desktop_subscriptions),
               path('api/desktop/usage', desktop_billing.desktop_usage),
               path('api/desktop/store/<path:path>', desktop_store.store_api),
               path('api/billing/quotes', views.preview_quote),
               path('api/payments/webhooks/alipay', payments.alipay_sandbox_webhook),
               path('api/payments/webhooks/wechat', payments.wechat_native_webhook),
               path('mcp/v1', store_mcp.mcp),
               path('oauth/device', store_keys.device_start), path('oauth/token', store_keys.token),
               path('api/store/inputs/<uuid:file_id>', store_web.input_file),
               path('api/store/downloads/<str:number>/<str:name>', store_web.download),
               path('api/<path:path>', views.api),
               path('', views.public_file), path('<path:path>', views.public_file)]
