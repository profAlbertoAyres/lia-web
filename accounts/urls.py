from django.urls import path
from django.views.generic import TemplateView

from . import views

urlpatterns = [
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path(
        'teachers/signup/',
        views.TeacherSignupView.as_view(),
        name='teacher_signup',
    ),
    path(
        'teachers/signup/done/',
        TemplateView.as_view(template_name='accounts/teacher_signup_done.html'),
        name='teacher_signup_done',
    ),
    path(
        'teachers/request/',
        views.TeacherRequestView.as_view(),
        name='teacher_request',
    ),
    path('students/', views.StudentListView.as_view(), name='students'),
    path(
        'students/new/',
        views.StudentCreateView.as_view(),
        name='student_create',
    ),
    path(
        'invites/<int:pk>/',
        views.InviteAnswerView.as_view(),
        name='invite_answer',
    ),
    path(
        'students/rejected/',
        views.StudentRejectedListView.as_view(),
        name='student_rejected_list',
    ),
    path(
        'students/<int:pk>/',
        views.StudentDetailView.as_view(),
        name='student_detail',
    ),
    path(
        'students/<int:pk>/approve/',
        views.StudentApproveView.as_view(),
        name='student_approve',
    ),
    path(
        'students/<int:pk>/reject/',
        views.StudentRejectView.as_view(),
        name='student_reject',
    ),
    path(
        'students/<int:pk>/resend-link/',
        views.StudentResendLinkView.as_view(),
        name='student_resend_link',
    ),
    path(
        'students/choose-teacher/',
        views.TeacherChoiceView.as_view(),
        name='teacher_choice',
    ),
    path(
        'accounts/create-password/<uidb64>/<token>/',
        views.PasswordCreateView.as_view(),
        name='password_create',
    ),
    path('account/', views.AccountEditView.as_view(), name='account_edit'),
    path(
        'account/email/',
        views.EmailChangeView.as_view(),
        name='email_change',
    ),
    path(
        'account/email/<str:token>/',
        views.EmailConfirmView.as_view(),
        name='email_confirm',
    ),
    path('my-teachers/', views.MyTeachersView.as_view(), name='my_teachers'),
    path(
        'my-teachers/<int:pk>/end/',
        views.MyTeacherEndView.as_view(),
        name='my_teacher_end',
    ),
    path(
        'request-teacher/',
        views.TeacherLinkChoiceView.as_view(),
        name='teacher_link_choice',
    ),
    path(
        'request-teacher/<int:pk>/',
        views.TeacherLinkRequestView.as_view(),
        name='teacher_link_request',
    ),
    path(
        'students/ended/',
        views.StudentEndedListView.as_view(),
        name='student_ended_list',
    ),
    path(
        'students/<int:pk>/end/',
        views.StudentEndView.as_view(),
        name='student_end',
    ),
    path('profile/', views.ProfileEditView.as_view(), name='profile_edit'),
]
