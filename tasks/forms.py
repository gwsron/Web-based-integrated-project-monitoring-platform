"""
Forms for Tasks app.
"""
from django import forms
from django.core.exceptions import ValidationError
from tasks.models import Task, TaskComment, TaskAttachment, TimeEntry, Tag, KanbanBoard, KanbanColumn
from projects.models import Project, Milestone
from teams.models import User


class TaskForm(forms.ModelForm):
    """Form for creating/updating tasks."""
    
    class Meta:
        model = Task
        fields = [
            'title', 'description', 'task_type', 'status', 'priority',
            'assignee', 'milestone', 'parent', 'board', 'column',
            'start_date', 'due_date', 'estimated_hours',
            'tags', 'is_blocked', 'block_reason',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Task title'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 4, 'placeholder': 'Task description'}),
            'task_type': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'assignee': forms.Select(attrs={'class': 'form-select'}),
            'milestone': forms.Select(attrs={'class': 'form-select'}),
            'parent': forms.Select(attrs={'class': 'form-select'}),
            'board': forms.Select(attrs={'class': 'form-select'}),
            'column': forms.Select(attrs={'class': 'form-select'}),
            'start_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'due_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'estimated_hours': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.5', 'min': '0'}),
            'tags': forms.CheckboxSelectMultiple(attrs={'class': 'form-checkbox'}),
            'is_blocked': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'block_reason': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2, 'placeholder': 'Reason for being blocked'}),
        }
    
    def __init__(self, *args, **kwargs):
        self.project = kwargs.pop('project', None)
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        if self.project:
            # Filter assignees to project members
            member_users = self.project.members.filter(is_active=True).values_list('user_id', flat=True)
            self.fields['assignee'].queryset = User.objects.filter(id__in=member_users)
            
            # Filter milestones
            self.fields['milestone'].queryset = self.project.milestones.all()
            
            # Filter parent tasks (exclude self and subtasks)
            if self.instance.pk:
                excluded_ids = [self.instance.pk] + list(self.instance.subtasks.values_list('id', flat=True))
                self.fields['parent'].queryset = self.project.tasks.exclude(id__in=excluded_ids)
            else:
                self.fields['parent'].queryset = self.project.tasks.all()
            
            # Filter boards
            self.fields['board'].queryset = self.project.kanban_boards.all()
            
            # Filter columns based on selected board
            if 'board' in self.data:
                try:
                    board_id = int(self.data.get('board'))
                    self.fields['column'].queryset = KanbanColumn.objects.filter(board_id=board_id).order_by('order')
                except (ValueError, TypeError):
                    pass
            elif self.instance.pk and self.instance.board:
                self.fields['column'].queryset = self.instance.board.columns.order_by('order')
            
            # Filter tags
            self.fields['tags'].queryset = self.project.tags.all()
        
        # Set default status from column if available
        if not self.instance.pk and 'column' in self.initial:
            column = self.initial['column']
            if column:
                self.fields['status'].initial = column.status
    
    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        due_date = cleaned_data.get('due_date')
        
        if start_date and due_date and start_date > due_date:
            raise ValidationError('Due date must be after start date.')
        
        # Validate parent task
        parent = cleaned_data.get('parent')
        if parent and parent.project != self.project:
            raise ValidationError('Parent task must be in the same project.')
        
        return cleaned_data


class TaskCommentForm(forms.ModelForm):
    """Form for task comments."""
    
    class Meta:
        model = TaskComment
        fields = ['content', 'parent']
        widgets = {
            'content': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3, 'placeholder': 'Write a comment...'}),
            'parent': forms.HiddenInput(),
        }


class TaskAttachmentForm(forms.ModelForm):
    """Form for task attachments."""
    
    class Meta:
        model = TaskAttachment
        fields = ['file', 'description']
        widgets = {
            'file': forms.FileInput(attrs={'class': 'form-file-input'}),
            'description': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Description (optional)'}),
        }
    
    def clean_file(self):
        file = self.cleaned_data['file']
        if file:
            if file.size > 50 * 1024 * 1024:
                raise ValidationError('File size must be less than 50MB.')
            
            allowed_types = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'png', 'jpg', 'jpeg', 'gif', 'svg', 'txt', 'csv', 'zip']
            ext = file.name.split('.')[-1].lower()
            if ext not in allowed_types:
                raise ValidationError(f'File type not allowed. Allowed: {", ".join(allowed_types)}')
        
        return file


class TimeEntryForm(forms.ModelForm):
    """Form for time entries."""
    
    class Meta:
        model = TimeEntry
        fields = ['date', 'hours', 'description', 'is_billable', 'hourly_rate']
        widgets = {
            'date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'hours': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.25', 'min': '0.25', 'max': '24'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2, 'placeholder': 'Work description'}),
            'is_billable': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'hourly_rate': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['date'].initial = timezone.now().date()
    
    def clean_hours(self):
        hours = self.cleaned_data['hours']
        if hours <= 0:
            raise ValidationError('Hours must be greater than 0.')
        if hours > 24:
            raise ValidationError('Hours cannot exceed 24 per day.')
        return hours


class TagForm(forms.ModelForm):
    """Form for tags."""
    
    class Meta:
        model = Tag
        fields = ['name', 'color', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Tag name'}),
            'color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'description': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Description (optional)'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['color'].initial = '#6b7280'


class KanbanBoardForm(forms.ModelForm):
    """Form for Kanban boards."""
    
    class Meta:
        model = KanbanBoard
        fields = [
            'name', 'description', 'is_default',
            'show_task_numbers', 'show_assignee_avatars', 'show_priority',
            'show_tags', 'show_due_dates', 'show_time_tracking',
            'enable_3d_view', 'camera_position',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Board name'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3, 'placeholder': 'Description'}),
            'is_default': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'show_task_numbers': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'show_assignee_avatars': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'show_priority': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'show_tags': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'show_due_dates': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'show_time_tracking': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'enable_3d_view': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'camera_position': forms.HiddenInput(),
        }


class KanbanColumnForm(forms.ModelForm):
    """Form for Kanban columns."""
    
    class Meta:
        model = KanbanColumn
        fields = ['name', 'order', 'color', 'status', 'wip_limit', 'is_collapsed', 'auto_assign']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Column name'}),
            'order': forms.NumberInput(attrs={'class': 'form-input', 'min': '0'}),
            'color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'wip_limit': forms.NumberInput(attrs={'class': 'form-input', 'min': '1', 'placeholder': 'WIP limit (optional)'}),
            'is_collapsed': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'auto_assign': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['color'].initial = '#6b7280'
        
        # Set initial order to last
        if not self.instance.pk:
            board = getattr(self.instance, 'board', None)
            if not board and 'board' in kwargs.get('initial', {}):
                board = kwargs['initial']['board']
            if board:
                last_order = board.columns.aggregate(max_order=models.Max('order'))['max_order'] or -1
                self.fields['order'].initial = last_order + 1