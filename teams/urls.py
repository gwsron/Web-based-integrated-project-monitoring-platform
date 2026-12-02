"""
URL configuration for Teams app.
"""
from django.urls import path
from django.contrib.auth.views import LogoutView
from teams import views

app_name = 'teams'

urlpatterns = [
    # Auth
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(next_page='teams:login'), name='logout'),
    path('register/', views.RegisterView.as_view(), name='register'),
    
    # User Profile
    path('profile/', views.UserProfileView.as_view(), name='profile'),
    path('profile/edit/', views.UserProfileUpdateView.as_view(), name='profile_edit'),
    
    # User List/Detail
    path('users/', views.UserListView.as_view(), name='user_list'),
    path('users/<int:pk>/', views.UserDetailView.as_view(), name='user_detail'),
    
    # Teams
    path('', views.TeamListView.as_view(), name='list'),
    path('create/', views.TeamCreateView.as_view(), name='create'),
    path('<int:pk>/', views.TeamDetailView.as_view(), name='detail'),
    path('<int:pk>/edit/', views.TeamUpdateView.as_view(), name='update'),
    path('<int:pk>/delete/', views.TeamDeleteView.as_view(), name='delete'),
    
    # Team Members
    path('<int:pk>/members/', views.TeamMemberListView.as_view(), name='members'),
    path('<int:pk>/members/add/', views.TeamMemberAddView.as_view(), name='member_add'),
    path('<int:pk>/members/<int:member_pk>/edit/', views.TeamMemberUpdateView.as_view(), name='member_update'),
    path('<int:pk>/members/<int:member_pk>/remove/', views.TeamMemberRemoveView.as_view(), name='member_remove'),
    
    # Notifications
    path('notifications/', views.NotificationListView.as_view(), name='notifications'),
    path('notifications/<int:pk>/read/', views.notification_mark_read, name='notification_read'),
    path('notifications/read-all/', views.notification_mark_all_read, name='notification_read_all'),
    path('notifications/preferences/', views.NotificationPreferenceView.as_view(), name='notification_preferences'),
    
    # HTMX Partials
    path('user/<int:pk>/avatar/', views.user_avatar_partial, name='avatar_partial'),
    path('user/<int:pk>/card/', views.user_card_partial, name='user_card_partial'),
    path('team/<int:pk>/card/', views.team_card_partial, name='team_card_partial'),
    path('notifications/bell/', views.notification_bell_partial, name='notification_bell_partial'),
    
    # API
    path('api/users/search/', views.user_search_api, name='user_search_api'),
]