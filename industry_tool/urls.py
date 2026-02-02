"""App URLs"""

# Django
from django.urls import path

# AA Industry Tool
from industry_tool import views

app_name: str = "industry_tool"  # pylint: disable=invalid-name

urlpatterns = [
    path("", views.index, name="index"),
    path("blueprints/", views.blueprints_list, name="blueprints_list"),
    path("blueprints/sync/", views.sync_blueprints, name="sync_blueprints"),
    path("submit-job/", views.submit_job, name="submit_job"),
    path("import-fit/", views.import_fit, name="import_fit"),
    path("calculate-bom/", views.calculate_bom, name="calculate_bom"),
    path("job/<int:job_id>/", views.job_detail, name="job_detail"),
    path("jobs/available/", views.jobs_available, name="jobs_available"),
    path("jobs/pending-approval/", views.jobs_pending_approval, name="jobs_pending_approval"),
    path("job/<int:job_id>/claim/", views.claim_job, name="claim_job"),
    path("job/<int:job_id>/approve/", views.approve_job, name="approve_job"),
    path("job/<int:job_id>/reject/", views.reject_job, name="reject_job"),
    path("my-claims/", views.my_claims, name="my_claims"),
    path("claims/<int:claim_id>/start/", views.claim_start, name="claim_start"),
    path("claims/<int:claim_id>/complete/", views.claim_complete, name="claim_complete"),
    path("stock/", views.stock_management, name="stock_management"),
    path("reports/", views.reports, name="reports"),
    
    # Build Requests
    path("build-requests/", views.build_request_list, name="build_request_list"),
    path("build-requests/create/", views.build_request_create, name="build_request_create"),
    path("build-requests/<int:pk>/", views.build_request_detail, name="build_request_detail"),
    path("build-requests/<int:pk>/add-item/", views.build_request_add_item, name="build_request_add_item"),
    path("build-requests/<int:pk>/remove-item/<int:item_id>/", views.build_request_remove_item, name="build_request_remove_item"),
    path("build-requests/<int:pk>/approve/", views.build_request_approve, name="build_request_approve"),
    path("build-requests/<int:pk>/submit/", views.build_request_submit_approval, name="build_request_submit_approval"),
]
