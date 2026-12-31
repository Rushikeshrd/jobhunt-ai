from django.urls import path

from apps.applications.views import ApplicationDetailView, ApplicationListView
from apps.common.views import DashboardSummaryView, HealthView
from apps.contacts.views import (
    CompanyDomainView,
    ContactBouncedView,
    ContactDetailView,
    ContactDirectoryView,
    ContactFindEmailView,
    ContactSearchView,
    ContactVerifyView,
    JobContactsView,
)
from apps.jobs.views import (
    CollectJobSourceView,
    ImportAlertsView,
    JobApplicationView,
    JobDetailView,
    JobListView,
    JobSourceDetailView,
    JobSourceListView,
)
from apps.outreach.views import (
    GmailCallbackView,
    GmailTestView,
    GmailView,
    OutreachDetailView,
    OutreachFollowUpView,
    OutreachListView,
    OutreachSendView,
    OutreachSuggestView,
)
from apps.profiles.views import ProfileView
from apps.resumes.views import ResumeDetailView, ResumeFileView, ResumeListView
from apps.resumes.tailoring.views import (
    AIStatusView,
    TailoredCopyView,
    TailoredDetailView,
    TailoredFileView,
    TailoredFinalizeView,
    TailoredListView,
)

urlpatterns = [
    path("api/health/", HealthView.as_view(), name="health"),
    path("api/dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("api/profile/", ProfileView.as_view(), name="profile"),
    path("api/jobs/", JobListView.as_view(), name="job-list"),
    path("api/jobs/import-alerts/", ImportAlertsView.as_view(), name="job-import-alerts"),
    path("api/jobs/<uuid:pk>/", JobDetailView.as_view(), name="job-detail"),
    path("api/jobs/<uuid:pk>/application/", JobApplicationView.as_view(), name="job-application"),
    path("api/jobs/<uuid:pk>/contacts/", JobContactsView.as_view(), name="job-contacts"),
    path("api/jobs/<uuid:pk>/contacts/domain/", CompanyDomainView.as_view(), name="job-contacts-domain"),
    path("api/jobs/<uuid:pk>/contacts/search/", ContactSearchView.as_view(), name="job-contacts-search"),
    path("api/contacts/", ContactDirectoryView.as_view(), name="contact-directory"),
    path("api/contacts/<uuid:contact_id>/", ContactDetailView.as_view(), name="contact-detail"),
    path("api/contacts/<uuid:contact_id>/verify/", ContactVerifyView.as_view(), name="contact-verify"),
    path("api/contacts/<uuid:contact_id>/bounced/", ContactBouncedView.as_view(), name="contact-bounced"),
    path("api/contacts/<uuid:contact_id>/find-email/", ContactFindEmailView.as_view(), name="contact-find-email"),
    path("api/applications/", ApplicationListView.as_view(), name="application-list"),
    path("api/applications/<uuid:pk>/", ApplicationDetailView.as_view(), name="application-detail"),
    path("api/outreach/", OutreachListView.as_view(), name="outreach-list"),
    path("api/outreach/<uuid:email_id>/", OutreachDetailView.as_view(), name="outreach-detail"),
    path("api/outreach/<uuid:email_id>/follow-up/", OutreachFollowUpView.as_view(), name="outreach-follow-up"),
    path("api/outreach/<uuid:email_id>/suggest/", OutreachSuggestView.as_view(), name="outreach-suggest"),
    path("api/outreach/<uuid:email_id>/send/", OutreachSendView.as_view(), name="outreach-send"),
    path("api/gmail/", GmailView.as_view(), name="gmail"),
    path("api/gmail/test/", GmailTestView.as_view(), name="gmail-test"),
    path("api/gmail/callback/", GmailCallbackView.as_view(), name="gmail-callback"),
    path("api/job-sources/", JobSourceListView.as_view(), name="job-source-list"),
    path("api/job-sources/<uuid:source_id>/", JobSourceDetailView.as_view(), name="job-source-detail"),
    path("api/job-sources/<uuid:source_id>/collect/", CollectJobSourceView.as_view(), name="job-source-collect"),
    path("api/resumes/", ResumeListView.as_view(), name="resume-list"),
    path("api/resumes/<uuid:resume_id>/", ResumeDetailView.as_view(), name="resume-detail"),
    path("api/resumes/<uuid:resume_id>/file/", ResumeFileView.as_view(), name="resume-file"),
    path("api/ai/status/", AIStatusView.as_view(), name="ai-status"),
    path("api/tailored-resumes/", TailoredListView.as_view(), name="tailored-list"),
    path("api/tailored-resumes/<uuid:version_id>/", TailoredDetailView.as_view(), name="tailored-detail"),
    path("api/tailored-resumes/<uuid:version_id>/finalize/", TailoredFinalizeView.as_view(), name="tailored-finalize"),
    path("api/tailored-resumes/<uuid:version_id>/copy/", TailoredCopyView.as_view(), name="tailored-copy"),
    path("api/tailored-resumes/<uuid:version_id>/file/<str:kind>/", TailoredFileView.as_view(), name="tailored-file"),
]
