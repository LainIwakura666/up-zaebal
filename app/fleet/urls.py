"""Маршруты URL приложения fleet."""

from django.urls import path

from . import views

app_name = 'fleet'

urlpatterns = [
    path('', views.home, name='home'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('demo-login/', views.demo_login_view, name='demo_login'),
    path('catalog/', views.catalog, name='catalog'),
    path('rent/<int:scooter_id>/', views.rent_scooter, name='rent_scooter'),
    path('courier/', views.courier_cabinet, name='courier'),
    path('courier/orders/<int:order_id>/cancel/', views.courier_cancel_order, name='courier_cancel_order'),
    path('courier/orders/<int:order_id>/report/', views.courier_report_issue, name='courier_report_issue'),
    path('dispatcher/', views.dispatcher_cabinet, name='dispatcher'),
    path('dispatcher/orders/<int:order_id>/issue/', views.dispatcher_issue_order, name='dispatcher_issue_order'),
    path('dispatcher/orders/<int:order_id>/return/', views.dispatcher_return_order, name='dispatcher_return_order'),
    path(
        'dispatcher/scooters/<int:scooter_id>/maintenance/',
        views.dispatcher_send_to_maintenance,
        name='dispatcher_send_maintenance',
    ),
    path('mechanic/', views.mechanic_cabinet, name='mechanic'),
    path('mechanic/tickets/<int:ticket_id>/take/', views.mechanic_take_ticket, name='mechanic_take_ticket'),
    path(
        'mechanic/tickets/<int:ticket_id>/complete/',
        views.mechanic_complete_ticket,
        name='mechanic_complete_ticket',
    ),
    path('telemetry-sim/', views.telemetry_simulator, name='telemetry_sim'),
    path('analytics/', views.analytics_view, name='analytics'),
]
