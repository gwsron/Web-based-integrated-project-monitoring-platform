"""
Task views with Kanban board and 3D support.
"""
import json
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy, reverse
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.db.models import Count, Q, Sum, Avg
from django.utils import timezone
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt

from tasks.models import Task, TaskComment, TaskAttachment, TimeEntry, Tag, KanbanBoard, KanbanColumn, TaskDependency
from tasks.forms import TaskForm, TaskCommentForm, TaskAttachmentForm, TimeEntryForm, KanbanBoardForm, KanbanColumnForm, TagForm
from projects.models import Project, ProjectMember, Milestone
from teams.models import User


class TaskListView(LoginRequiredMixin, ListView):
    """List tasks with filters."""
    model = Task
    template_name = 'tasks/list.html'
    context_object_name = 'tasks'
    paginate_by = 50
    
    def get_queryset(self):
        user = self.request.user
        queryset = Task.objects.for_user(user).with_relations()
        
        # Project filter
        project_id = self.request.GET.get('project')
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        
        # Status filter
        status = self.request.GET.get('status')
        if status:
            queryset = queryset.filter(status=status)
        
        # Assignee filter
        assignee = self.request.GET.get('assignee')
        if assignee:
            queryset = queryset.filter(assignee_id=assignee)
        
        # Priority filter
        priority = self.request.GET.get('priority')
        if priority:
            queryset = queryset.filter(priority=priority)
        
        # Milestone filter
        milestone = self.request.GET.get('milestone')
        if milestone:
            queryset = queryset.filter(milestone_id=milestone)
        
        # Tag filter
        tag = self.request.GET.get('tag')
        if tag:
            queryset = queryset.filter(tags__id=tag)
        
        # Search
        search = self.request.GET.get('search')
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(description__icontains=search)
            )
        
        # Overdue filter
        overdue = self.request.GET.get('overdue')
        if overdue == 'true':
            queryset = queryset.filter(
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=timezone.now().date()
            )
        
        # My tasks filter
        my_tasks = self.request.GET.get('my_tasks')
        if my_tasks == 'true':
            queryset = queryset.filter(assignee=user)
        
        return queryset.order_by('project', 'position', '-priority', 'due_date')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Available filters
        user_projects = Project.objects.filter(
            members__user=user,
            members__is_active=True
        )
        
        context['projects'] = user_projects
        context['status_choices'] = Task.STATUS_CHOICES
        context['priority_choices'] = Task.PRIORITY_CHOICES
        context['current_filters'] = {
            'project': self.request.GET.get('project', ''),
            'status': self.request.GET.get('status', ''),
            'assignee': self.request.GET.get('assignee', ''),
            'priority': self.request.GET.get('priority', ''),
            'milestone': self.request.GET.get('milestone', ''),
            'tag': self.request.GET.get('tag', ''),
            'search': self.request.GET.get('search', ''),
            'overdue': self.request.GET.get('overdue', ''),
            'my_tasks': self.request.GET.get('my_tasks', ''),
        }
        
        # Stats
        base_qs = Task.objects.for_user(user)
        context['stats'] = {
            'total': base_qs.count(),
            'backlog': base_qs.filter(status='backlog').count(),
            'todo': base_qs.filter(status='todo').count(),
            'in_progress': base_qs.filter(status='in_progress').count(),
            'in_review': base_qs.filter(status='in_review').count(),
            'done': base_qs.filter(status='done').count(),
            'overdue': base_qs.filter(
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=timezone.now().date()
            ).count(),
            'my_tasks': base_qs.filter(assignee=user).count(),
        }
        
        return context


class TaskDetailView(LoginRequiredMixin, DetailView):
    """Task detail view."""
    model = Task
    template_name = 'tasks/detail.html'
    context_object_name = 'task'
    
    def get_queryset(self):
        user = self.request.user
        return Task.objects.for_user(user).with_relations()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        task = self.object
        user = self.request.user
        
        # Check permissions
        membership = task.project.members.filter(user=user, is_active=True).first()
        context['can_edit'] = membership and membership.can_edit_tasks
        context['can_delete'] = membership and membership.can_delete_tasks
        context['is_assignee'] = task.assignee == user
        context['is_creator'] = task.created_by == user
        
        # Comments
        context['comments'] = task.comments.select_related('author').prefetch_related('mentions', 'replies__author').order_by('created_at')
        context['comment_form'] = TaskCommentForm()
        
        # Subtasks
        context['subtasks'] = task.subtasks.select_related('assignee', 'column').order_by('position')
        
        # Attachments
        context['attachments'] = task.attachments.select_related('uploaded_by').order_by('-created_at')
        context['attachment_form'] = TaskAttachmentForm()
        
        # Time entries
        context['time_entries'] = task.time_entries.select_related('user').order_by('-date')
        context['time_entry_form'] = TimeEntryForm()
        context['total_logged_hours'] = task.time_entries.aggregate(total=Sum('hours'))['total'] or 0
        
        # Dependencies
        context['dependencies'] = task.dependencies.select_related('to_task__project', 'to_task__assignee')
        context['dependents'] = task.dependents.select_related('from_task__project', 'from_task__assignee')
        
        # Tags
        context['available_tags'] = task.project.tags.all()
        
        # Activity
        context['activities'] = task.project.activities.filter(
            Q(related_task=task) | Q(related_task__parent=task)
        ).select_related('user').order_by('-created_at')[:20]
        
        return context


class TaskCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """Create new task."""
    model = Task
    form_class = TaskForm
    template_name = 'tasks/form.html'
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        self.project = get_object_or_404(Project, pk=self.kwargs['project_pk'])
        kwargs['project'] = self.project
        kwargs['user'] = self.request.user
        return kwargs
    
    def test_func(self):
        project = get_object_or_404(Project, pk=self.kwargs['project_pk'])
        membership = project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_create_tasks
    
    def form_valid(self, form):
        form.instance.project = self.project
        form.instance.created_by = self.request.user
        
        # Set default column (first column of default board)
        default_board = self.project.kanban_boards.filter(is_default=True).first()
        if default_board:
            first_column = default_board.columns.order_by('order').first()
            if first_column:
                form.instance.board = default_board
                form.instance.column = first_column
                form.instance.status = first_column.status
        
        messages.success(self.request, 'Task created successfully.')
        return super().form_valid(form)
    
    def get_success_url(self):
        return reverse('tasks:detail', kwargs={'project_pk': self.project.pk, 'pk': self.object.pk})


class TaskUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """Update task."""
    model = Task
    form_class = TaskForm
    template_name = 'tasks/form.html'
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['project'] = self.object.project
        kwargs['user'] = self.request.user
        return kwargs
    
    def test_func(self):
        task = self.get_object()
        membership = task.project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_edit_tasks
    
    def get_success_url(self):
        return reverse('tasks:detail', kwargs={'project_pk': self.object.project.pk, 'pk': self.object.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Task updated successfully.')
        return super().form_valid(form)


class TaskDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """Delete task."""
    model = Task
    template_name = 'tasks/confirm_delete.html'
    
    def test_func(self):
        task = self.get_object()
        membership = task.project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_delete_tasks
    
    def get_success_url(self):
        return reverse('projects:detail', kwargs={'pk': self.object.project.pk})
    
    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Task deleted successfully.')
        return super().delete(request, *args, **kwargs)


# Task Comments
@require_POST
def task_comment_add(request, project_pk, pk):
    """Add comment to task."""
    task = get_object_or_404(Task, pk=pk, project_id=project_pk)
    
    # Check permission
    membership = task.project.members.filter(user=request.user, is_active=True).first()
    if not membership:
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    form = TaskCommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.task = task
        comment.author = request.user
        comment.save()
        
        # Return comment partial for HTMX
        html = render_to_string('tasks/partials/comment.html', {'comment': comment, 'task': task}, request=request)
        return HttpResponse(html)
    
    return JsonResponse({'errors': form.errors}, status=400)


@require_POST
def task_comment_update(request, project_pk, pk, comment_pk):
    """Update task comment."""
    comment = get_object_or_404(TaskComment, pk=comment_pk, task_id=pk)
    
    if comment.author != request.user:
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    form = TaskCommentForm(request.POST, instance=comment)
    if form.is_valid():
        comment = form.save()
        html = render_to_string('tasks/partials/comment.html', {'comment': comment, 'task': comment.task}, request=request)
        return HttpResponse(html)
    
    return JsonResponse({'errors': form.errors}, status=400)


@require_POST
def task_comment_delete(request, project_pk, pk, comment_pk):
    """Delete task comment."""
    comment = get_object_or_404(TaskComment, pk=comment_pk, task_id=pk)
    
    if comment.author != request.user and not request.user.is_superuser:
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    comment.delete()
    return HttpResponse('')


# Task Attachments
@require_POST
def task_attachment_upload(request, project_pk, pk):
    """Upload task attachment."""
    task = get_object_or_404(Task, pk=pk, project_id=project_pk)
    
    form = TaskAttachmentForm(request.POST, request.FILES)
    if form.is_valid():
        attachment = form.save(commit=False)
        attachment.task = task
        attachment.uploaded_by = request.user
        attachment.save()
        
        html = render_to_string('tasks/partials/attachment.html', {'attachment': attachment}, request=request)
        return HttpResponse(html)
    
    return JsonResponse({'errors': form.errors}, status=400)


@require_POST
def task_attachment_delete(request, project_pk, pk, attachment_pk):
    """Delete task attachment."""
    attachment = get_object_or_404(TaskAttachment, pk=attachment_pk, task_id=pk)
    
    if attachment.uploaded_by != request.user and not request.user.is_superuser:
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    attachment.delete()
    return HttpResponse('')


# Time Entries
@require_POST
def time_entry_add(request, project_pk, pk):
    """Add time entry to task."""
    task = get_object_or_404(Task, pk=pk, project_id=project_pk)
    
    form = TimeEntryForm(request.POST)
    if form.is_valid():
        entry = form.save(commit=False)
        entry.task = task
        entry.user = request.user
        entry.save()
        
        # Update task logged hours
        total = task.time_entries.aggregate(total=Sum('hours'))['total'] or 0
        task.logged_hours = total
        task.save(update_fields=['logged_hours'])
        
        html = render_to_string('tasks/partials/time_entry.html', {'entry': entry, 'task': task}, request=request)
        return HttpResponse(html)
    
    return JsonResponse({'errors': form.errors}, status=400)


@require_POST
def time_entry_delete(request, project_pk, pk, entry_pk):
    """Delete time entry."""
    entry = get_object_or_404(TimeEntry, pk=entry_pk, task_id=pk)
    
    if entry.user != request.user and not request.user.is_superuser:
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    task = entry.task
    entry.delete()
    
    # Update task logged hours
    total = task.time_entries.aggregate(total=Sum('hours'))['total'] or 0
    task.logged_hours = total
    task.save(update_fields=['logged_hours'])
    
    return HttpResponse('')


# Tags
class TagListView(LoginRequiredMixin, ListView):
    """List project tags."""
    model = Tag
    template_name = 'tasks/tags.html'
    context_object_name = 'tags'
    
    def get_queryset(self):
        self.project = get_object_or_404(Project, pk=self.kwargs['project_pk'])
        return self.project.tags.all()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['project'] = self.project
        return context


class TagCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """Create tag."""
    model = Tag
    form_class = TagForm
    template_name = 'tasks/tag_form.html'
    
    def test_func(self):
        project = get_object_or_404(Project, pk=self.kwargs['project_pk'])
        membership = project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_project
    
    def form_valid(self, form):
        form.instance.project = get_object_or_404(Project, pk=self.kwargs['project_pk'])
        messages.success(self.request, 'Tag created successfully.')
        return super().form_valid(form)
    
    def get_success_url(self):
        return reverse('tasks:tags', kwargs={'project_pk': self.kwargs['project_pk']})


class TagUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """Update tag."""
    model = Tag
    form_class = TagForm
    template_name = 'tasks/tag_form.html'
    
    def test_func(self):
        tag = self.get_object()
        membership = tag.project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_project
    
    def get_success_url(self):
        return reverse('tasks:tags', kwargs={'project_pk': self.object.project.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Tag updated successfully.')
        return super().form_valid(form)


class TagDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """Delete tag."""
    model = Tag
    template_name = 'tasks/tag_confirm_delete.html'
    
    def test_func(self):
        tag = self.get_object()
        membership = tag.project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_project
    
    def get_success_url(self):
        return reverse('tasks:tags', kwargs={'project_pk': self.object.project.pk})
    
    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Tag deleted successfully.')
        return super().delete(request, *args, **kwargs)


# Kanban Board
class KanbanBoardView(LoginRequiredMixin, DetailView):
    """Kanban board view."""
    model = KanbanBoard
    template_name = 'tasks/board.html'
    context_object_name = 'board'
    
    def get_queryset(self):
        user = self.request.user
        return KanbanBoard.objects.filter(
            project__members__user=user,
            project__members__is_active=True
        ).select_related('project').prefetch_related('columns__tasks__assignee', 'columns__tasks__tags')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        board = self.object
        user = self.request.user
        
        # Get columns with tasks
        columns = board.columns.prefetch_related(
            'tasks__assignee', 'tasks__tags', 'tasks__column'
        ).order_by('order')
        
        # Organize tasks by column
        board_data = []
        for column in columns:
            tasks = column.tasks.select_related('assignee', 'milestone').prefetch_related('tags').order_by('position')
            board_data.append({
                'column': column,
                'tasks': tasks,
                'task_count': tasks.count(),
                'wip_exceeded': column.is_wip_exceeded,
            })
        
        context['board_data'] = board_data
        context['project'] = board.project
        context['enable_3d'] = board.enable_3d_view
        
        # Check permissions
        membership = board.project.members.filter(user=user, is_active=True).first()
        context['can_create_tasks'] = membership and membership.can_create_tasks
        context['can_edit_tasks'] = membership and membership.can_edit_tasks
        
        return context


class KanbanBoardCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """Create Kanban board."""
    model = KanbanBoard
    form_class = KanbanBoardForm
    template_name = 'tasks/board_form.html'
    
    def test_func(self):
        project = get_object_or_404(Project, pk=self.kwargs['project_pk'])
        membership = project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_project
    
    def form_valid(self, form):
        form.instance.project = get_object_or_404(Project, pk=self.kwargs['project_pk'])
        messages.success(self.request, 'Board created successfully.')
        return super().form_valid(form)
    
    def get_success_url(self):
        return reverse('tasks:board', kwargs={'project_pk': self.kwargs['project_pk'], 'board_pk': self.object.pk})


class KanbanBoardUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """Update Kanban board."""
    model = KanbanBoard
    form_class = KanbanBoardForm
    template_name = 'tasks/board_form.html'
    
    def test_func(self):
        board = self.get_object()
        membership = board.project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_project
    
    def get_success_url(self):
        return reverse('tasks:board', kwargs={'project_pk': self.object.project.pk, 'board_pk': self.object.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Board updated successfully.')
        return super().form_valid(form)


# Kanban Columns
class KanbanColumnCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """Create Kanban column."""
    model = KanbanColumn
    form_class = KanbanColumnForm
    template_name = 'tasks/column_form.html'
    
    def test_func(self):
        board = get_object_or_404(KanbanBoard, pk=self.kwargs['board_pk'])
        membership = board.project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_project
    
    def form_valid(self, form):
        form.instance.board = get_object_or_404(KanbanBoard, pk=self.kwargs['board_pk'])
        
        # Set order to last
        last_order = form.instance.board.columns.aggregate(max_order=models.Max('order'))['max_order'] or -1
        form.instance.order = last_order + 1
        
        messages.success(self.request, 'Column added successfully.')
        return super().form_valid(form)
    
    def get_success_url(self):
        return reverse('tasks:board', kwargs={'project_pk': self.object.board.project.pk, 'board_pk': self.object.board.pk})


class KanbanColumnUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """Update Kanban column."""
    model = KanbanColumn
    form_class = KanbanColumnForm
    template_name = 'tasks/column_form.html'
    
    def test_func(self):
        column = self.get_object()
        membership = column.board.project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_project
    
    def get_success_url(self):
        return reverse('tasks:board', kwargs={'project_pk': self.object.board.project.pk, 'board_pk': self.object.board.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Column updated successfully.')
        return super().form_valid(form)


class KanbanColumnDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """Delete Kanban column."""
    model = KanbanColumn
    template_name = 'tasks/column_confirm_delete.html'
    
    def test_func(self):
        column = self.get_object()
        membership = column.board.project.members.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_project
    
    def get_success_url(self):
        return reverse('tasks:board', kwargs={'project_pk': self.object.board.project.pk, 'board_pk': self.object.board.pk})
    
    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Column deleted successfully.')
        return super().delete(request, *args, **kwargs)


# HTMX: Task Move (Drag & Drop)
@csrf_exempt
@require_POST
def task_move(request, project_pk, pk):
    """Move task to new column/position (for drag & drop)."""
    task = get_object_or_404(Task, pk=pk, project_id=project_pk)
    
    # Check permission
    membership = task.project.members.filter(user=request.user, is_active=True).first()
    if not membership or not membership.can_edit_tasks:
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    data = json.loads(request.body)
    column_id = data.get('column_id')
    position = data.get('position', 0)
    
    if column_id:
        column = get_object_or_404(KanbanColumn, pk=column_id, board__project=task.project)
        task.column = column
        task.status = column.status
    
    task.position = position
    task.save(update_fields=['column', 'status', 'position', 'updated_at'])
    
    # Reorder other tasks in column
    if column_id:
        tasks = Task.objects.filter(column_id=column_id).exclude(pk=task.pk).order_by('position')
        for i, t in enumerate(tasks):
            if i >= position:
                t.position = i + 1
                t.save(update_fields=['position'])
    
    return JsonResponse({'success': True, 'task_key': task.task_key, 'status': task.status})


# HTMX Partials
def task_card_partial(request, project_pk, pk):
    """Render task card for HTMX."""
    task = get_object_or_404(Task, pk=pk, project_id=project_pk)
    return render(request, 'tasks/partials/task_card.html', {'task': task})


def task_detail_partial(request, project_pk, pk):
    """Render task detail modal for HTMX."""
    task = get_object_or_404(Task, pk=pk, project_id=project_pk)
    return render(request, 'tasks/partials/task_detail.html', {'task': task})


def task_form_partial(request, project_pk, pk=None):
    """Render task form for HTMX."""
    project = get_object_or_404(Project, pk=project_pk)
    
    if pk:
        task = get_object_or_404(Task, pk=pk, project=project)
        form = TaskForm(instance=task, project=project, user=request.user)
    else:
        form = TaskForm(project=project, user=request.user)
    
    return render(request, 'tasks/partials/task_form.html', {'form': form, 'project': project, 'task': task if pk else None})


def board_column_partial(request, board_pk, column_pk):
    """Render board column for HTMX."""
    column = get_object_or_404(KanbanColumn, pk=column_pk, board_id=board_pk)
    tasks = column.tasks.select_related('assignee').prefetch_related('tags').order_by('position')
    return render(request, 'tasks/partials/board_column.html', {'column': column, 'tasks': tasks})


# API Views
def task_api(request, project_pk, pk):
    """API for task data."""
    task = get_object_or_404(Task, pk=pk, project_id=project_pk)
    
    data = {
        'id': task.id,
        'key': task.task_key,
        'title': task.title,
        'description': task.description,
        'status': task.status,
        'priority': task.priority,
        'task_type': task.task_type,
        'assignee': {
            'id': task.assignee.id,
            'name': task.assignee.get_full_name(),
            'avatar': task.assignee.avatar.url if task.assignee.avatar else None,
        } if task.assignee else None,
        'due_date': task.due_date.isoformat() if task.due_date else None,
        'progress': task.progress,
        'estimated_hours': float(task.estimated_hours) if task.estimated_hours else None,
        'logged_hours': float(task.logged_hours),
        'tags': [{'id': t.id, 'name': t.name, 'color': t.color} for t in task.tags.all()],
        'milestone': {
            'id': task.milestone.id,
            'name': task.milestone.name,
        } if task.milestone else None,
    }
    
    return JsonResponse(data)


def board_tasks_api(request, board_pk):
    """API for board tasks data."""
    board = get_object_or_404(KanbanBoard, pk=board_pk)
    
    columns = board.columns.prefetch_related(
        'tasks__assignee', 'tasks__tags'
    ).order_by('order')
    
    data = {
        'columns': [
            {
                'id': col.id,
                'name': col.name,
                'status': col.status,
                'color': col.color,
                'order': col.order,
                'wip_limit': col.wip_limit,
                'tasks': [
                    {
                        'id': t.id,
                        'key': t.task_key,
                        'title': t.title,
                        'priority': t.priority,
                        'assignee': t.assignee.get_full_name() if t.assignee else None,
                        'due_date': t.due_date.isoformat() if t.due_date else None,
                        'tags': [{'name': tag.name, 'color': tag.color} for tag in t.tags.all()],
                        'position': t.position,
                    }
                    for t in col.tasks.order_by('position')
                ],
            }
            for col in columns
        ]
    }
    
    return JsonResponse(data)