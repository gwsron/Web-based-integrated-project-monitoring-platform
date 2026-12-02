"""
Forms for Projects app.
"""
from django import forms
from django.core.exceptions import ValidationError
from projects.models import Project, ProjectMember, Milestone, ProjectFile
from teams.models import User


class ProjectForm(forms.ModelForm):
    """Form for creating/updating projects."""
    
    class Meta:
        model = Project
        fields = [
            'name', 'key', 'description', 'team', 'status', 'visibility',
            'start_date', 'end_date', 'estimated_hours',
            'primary_color', 'secondary_color', 'enable_3d_view',
            'allow_task_creation', 'allow_time_tracking',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Project name'}),
            'key': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'PROJ', 'maxlength': 10}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 4, 'placeholder': 'Project description'}),
            'team': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'visibility': forms.Select(attrs={'class': 'form-select'}),
            'start_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'estimated_hours': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.5', 'min': '0'}),
            'primary_color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'secondary_color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'enable_3d_view': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'allow_task_creation': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'allow_time_tracking': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }
    
    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        # Filter teams to user's teams
        if self.user:
            self.fields['team'].queryset = self.user.teams.filter(
                memberships__user=self.user,
                memberships__is_active=True
            ).distinct()
        
        # Generate key from name if not provided
        if not self.instance.pk and 'name' in self.data:
            name = self.data.get('name', '')
            if name:
                # Generate key from first letters of words
                words = name.split()
                key = ''.join(w[0].upper() for w in words if w)[:10]
                self.fields['key'].initial = key
    
    def clean_key(self):
        key = self.cleaned_data['key'].upper()
        if not key.isalnum():
            raise ValidationError('Key must be alphanumeric.')
        
        # Check uniqueness
        qs = Project.objects.filter(key=key)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError('A project with this key already exists.')
        
        return key
    
    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        
        if start_date and end_date and start_date > end_date:
            raise ValidationError('End date must be after start date.')
        
        return cleaned_data


class ProjectMemberForm(forms.ModelForm):
    """Form for adding/updating project members."""
    
    class Meta:
        model = ProjectMember
        fields = ['user', 'role', 'can_create_tasks', 'can_edit_tasks', 'can_delete_tasks', 
                  'can_manage_members', 'can_manage_project', 'can_view_reports', 'can_export_data']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-select'}),
            'role': forms.Select(attrs={'class': 'form-select'}),
            'can_create_tasks': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'can_edit_tasks': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'can_delete_tasks': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'can_manage_members': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'can_manage_project': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'can_view_reports': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'can_export_data': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }
    
    def __init__(self, *args, **kwargs):
        self.project = kwargs.pop('project', None)
        super().__init__(*args, **kwargs)
        
        # Exclude current members
        if self.project:
            current_member_ids = self.project.members.filter(is_active=True).values_list('user_id', flat=True)
            self.fields['user'].queryset = User.objects.exclude(id__in=current_member_ids)
        
        # Set initial permissions based on role
        if 'role' in self.data:
            role = self.data.get('role')
            self.set_permissions_for_role(role)
        elif self.instance.pk:
            self.set_permissions_for_role(self.instance.role)
    
    def set_permissions_for_role(self, role):
        """Set permission checkboxes based on role."""
        permissions = {
            'owner': {
                'can_create_tasks': True, 'can_edit_tasks': True, 'can_delete_tasks': True,
                'can_manage_members': True, 'can_manage_project': True, 'can_view_reports': True, 'can_export_data': True,
            },
            'manager': {
                'can_create_tasks': True, 'can_edit_tasks': True, 'can_delete_tasks': True,
                'can_manage_members': True, 'can_manage_project': True, 'can_view_reports': True, 'can_export_data': True,
            },
            'member': {
                'can_create_tasks': True, 'can_edit_tasks': True, 'can_delete_tasks': False,
                'can_manage_members': False, 'can_manage_project': False, 'can_view_reports': True, 'can_export_data': True,
            },
            'viewer': {
                'can_create_tasks': False, 'can_edit_tasks': False, 'can_delete_tasks': False,
                'can_manage_members': False, 'can_manage_project': False, 'can_view_reports': True, 'can_export_data': False,
            },
        }
        
        if role in permissions:
            for field, value in permissions[role].items():
                if field in self.fields:
                    self.fields[field].initial = value


class MilestoneForm(forms.ModelForm):
    """Form for creating/updating milestones."""
    
    class Meta:
        model = Milestone
        fields = ['name', 'description', 'start_date', 'due_date', 'color', 'position_3d']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Milestone name'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3, 'placeholder': 'Description'}),
            'start_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'due_date': forms.DateInput(attrs={'class': 'form-input', 'type': 'date'}),
            'color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'position_3d': forms.HiddenInput(),
        }
    
    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        due_date = cleaned_data.get('due_date')
        
        if start_date and due_date and start_date > due_date:
            raise ValidationError('Due date must be after start date.')
        
        return cleaned_data


class ProjectFileForm(forms.ModelForm):
    """Form for uploading project files."""
    
    class Meta:
        model = ProjectFile
        fields = ['file', 'name', 'description']
        widgets = {
            'file': forms.FileInput(attrs={'class': 'form-file-input'}),
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'File name (optional)'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2, 'placeholder': 'Description (optional)'}),
        }
    
    def clean_file(self):
        file = self.cleaned_data['file']
        if file:
            # Check file size (50MB max)
            if file.size > 50 * 1024 * 1024:
                raise ValidationError('File size must be less than 50MB.')
            
            # Check file type
            allowed_types = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'png', 'jpg', 'jpeg', 'gif', 'svg', 'txt', 'csv']
            ext = file.name.split('.')[-1].lower()
            if ext not in allowed_types:
                raise ValidationError(f'File type not allowed. Allowed types: {", ".join(allowed_types)}')
        
        return file