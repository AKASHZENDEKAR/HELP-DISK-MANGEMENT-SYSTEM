from django.urls import path

from reports import views

app_name = "reports"

urlpatterns = [
    path("", views.reports_dashboard_view, name="dashboard"),
    path("export-csv/", views.export_reports_csv_view, name="export_csv"),
]
