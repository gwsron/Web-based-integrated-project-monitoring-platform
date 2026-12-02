"""
URL configuration for Tasks app.
"""
from django.urls import path
from tasks import views

app_name = 'tasks'

urlpatterns = [
    # Task list
    path('', views.TaskListView.as_view(), name='list'),
    
    # Task detail/CRUD
    path('<int:project_pk>/create/', views.TaskCreateView.as_view(), name='create'),
    path('<int:project_pk>/<int:pk>/', views.TaskDetailView.as_view(), name='detail'),
    path('<int:project_pk>/<int:pk>/edit/', views.TaskUpdateView.as_view(), name='update'),
    path('<int:project_pk>/<int:pk>/delete/', views.TaskDeleteView.as_view(), name='delete'),
    
    # Task comments
    path('<int:project_pk>/<int:pk>/comments/add/', views.task_comment_add, name='comment_add'),
    path('<int:project_pk>/<int:pk>/comments/<int:comment_pk>/edit/', views.task_comment_update, name='comment_update'),
    path('<int:project_pk>/<int:pk>/comments/<int:comment_pk>/delete/', views.task_comment_delete, name='comment_delete'),
    
    # Task attachments
    path('<int:project_pk>/<int:pk>/attachments/upload/', views.task_attachment_upload, name='attachment_upload'),
    path('<int:project_pk>/<int:pk>/attachments/<int:attachment_pk>/delete/', views.task_attachment_delete, name='attachment_delete'),
    
    # Time entries
    path('<int:project_pk>/<int:pk>/time-entries/add/', views.time_entry_add, name='time_entry_add'),
    path('<int:project_pk>/<int:pk>/time-entries/<int:entry_pk>/delete/', views.time_entry_delete, name='time_entry_delete'),
    
    # Tags
    path('<int:project_pk>/tags/', views.TagListView.as_view(), name='tags'),
    path('<int:project_pk>/tags/create/', views.TagCreateView.as_view(), name='tag_create'),
    path('<int:project_pk>/tags/<int:pk>/edit/', views.TagUpdateView.as_view(), name='tag_update'),
    path('<int:project_pk>/tags/<int:pk>/delete/', views.TagDeleteView.as_view(), name='tag_delete'),
    
    # Kanban Board
    path('<int:project_pk>/board/<int:board_pk>/', views.KanbanBoardView.as_view(), name='board'),
    path('<int:project_pk>/board/create/', views.KanbanBoardCreateView.as_view(), name='board_create'),
    path('<int:project_pk>/board/<int:board_pk>/edit/', views.KanbanBoardUpdateView.as_view(), name='board_update'),
    
    # Kanban Columns
    path('<int:project_pk>/board/<int:board_pk>/column/create/', views.KanbanColumnCreateView.as_view(), name='column_create'),
    path('<int:project_pk>/board/<int:board_pk>/column/<int:pk>/edit/', views.KanbanColumnUpdateView.as_view(), name='column_update'),
    path('<int:project_pk>/board/<int:board_pk>/column/<int:pk>/delete/', views.KanbanColumnDeleteView.as_view(), name='column_delete'),
    
    # HTMX: Task Move
    path('<int:project_pk>/<int:pk>/move/', views.task_move, name='move'),
    
    # HTMX Partials
    path('<int:project_pk>/<int:pk>/card/', views.task_card_partial, name='card_partial'),
    path('<int:project_pk>/<int:pk>/detail/', views.task_detail_partial, name='detail_partial'),
    path('<int:project_pk>/form/', views.task_form_partial, name='form_partial'),
    path('<int:project_pk>/<int:pk>/form/', views.task_form_partial, name='form_partial_edit'),
    path('<int:board_pk>/column/<int:column_pk>/', views.board_column_partial, name='column_partial'),
    
    # API
    path('<int:project_pk>/<int:pk>/api/', views.task_api, name='api'),
    path('board/<int:board_pk>/api/', views.board_tasks_api, name='board_api'),
]