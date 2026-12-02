"""
Forms for Analytics app.
"""
from django import forms
from django.core.exceptions import ValidationError
from analytics.models import Report, Metric
from projects.models import Project
from teams.models import Team


class ReportForm(forms.ModelForm):
    """Form for creating/updating reports."""
    
    class Meta:
        model = Report
        fields = [
            'name', 'description', 'report_type', 'project', 'team',
            'filters', 'date_range', 'group_by', 'metrics',
            'is_public', 'is_scheduled', 'schedule_frequency',
            'default_format',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Report name'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3, 'placeholder': 'Description'}),
            'report_type': forms.Select(attrs={'class': 'form-select'}),
            'project': forms.Select(attrs={'class': 'form-select'}),
            'team': forms.Select(attrs={'class': 'form-select'}),
            'filters': forms.HiddenInput(),
            'date_range': forms.HiddenInput(),
            'group_by': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., status, assignee, priority'}),
            'metrics': forms.HiddenInput(),
            'is_public': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'is_scheduled': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'schedule_frequency': forms.Select(attrs={'class': 'form-select'}),
            'default_format': forms.Select(attrs={'class': 'form-select'}),
        }
    
    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        if user:
            self.fields['project'].queryset = Project.objects.filter(
                members__user=user,
                members__is_active=True
            ).distinct()
            self.fields['team'].queryset = Team.objects.filter(
                memberships__user=user,
                memberships__is_active=True
            ).distinct()


class MetricForm(forms.ModelForm):
    """Form for creating/updating metrics."""
    
    class Meta:
        model = Metric
        fields = [
            'name', 'description', 'metric_type', 'model_name', 'field_name',
            'filter_conditions', 'group_by_field', 'format_string', 'unit',
            'precision', 'color', 'icon', 'visualization_3d', 'is_active',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Metric name'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3, 'placeholder': 'Description'}),
            'metric_type': forms.Select(attrs={'class': 'form-select'}),
            'model_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., tasks.Task'}),
            'field_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Field to aggregate'}),
            'filter_conditions': forms.HiddenInput(),
            'group_by_field': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Group by field'}),
            'format_string': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '{value}'}),
            'unit': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Unit (e.g., hours, tasks)'}),
            'precision': forms.NumberInput(attrs={'class': 'form-input', 'min': '0', 'max': '10'}),
            'color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'icon': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Icon name'}),
            'visualization_3d': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['color'].initial = '#3b82f6'
        self.fields['format_string'].initial = '{value}'
        self.fields['precision'].initial = 2