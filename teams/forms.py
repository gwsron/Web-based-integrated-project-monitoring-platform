"""
Forms for Teams app.
"""
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from teams.models import User, Team, Membership, NotificationPreference


class UserRegistrationForm(UserCreationForm):
    """User registration form."""
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'Email address'})
    )
    first_name = forms.CharField(
        max_length=30,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'First name'})
    )
    last_name = forms.CharField(
        max_length=30,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Last name'})
    )
    
    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name', 'password1', 'password2')
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Username'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({'class': 'form-input', 'placeholder': 'Password'})
        self.fields['password2'].widget.attrs.update({'class': 'form-input', 'placeholder': 'Confirm password'})
    
    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email=email).exists():
            raise ValidationError('A user with this email already exists.')
        return email
    
    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        if commit:
            user.save()
        return user


class UserProfileForm(forms.ModelForm):
    """User profile update form."""
    
    class Meta:
        model = User
        fields = [
            'first_name', 'last_name', 'email', 'bio', 'phone', 'timezone', 'language',
            'avatar', 'email_notifications', 'push_notifications', 'weekly_digest',
            'dashboard_theme', 'status_message',
        ]
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-input'}),
            'last_name': forms.TextInput(attrs={'class': 'form-input'}),
            'email': forms.EmailInput(attrs={'class': 'form-input'}),
            'bio': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 4, 'placeholder': 'Tell us about yourself'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Phone number'}),
            'timezone': forms.Select(attrs={'class': 'form-select'}),
            'language': forms.Select(attrs={'class': 'form-select'}),
            'avatar': forms.FileInput(attrs={'class': 'form-file-input'}),
            'email_notifications': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'push_notifications': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'weekly_digest': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'dashboard_theme': forms.Select(attrs={'class': 'form-select'}),
            'status_message': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Status message', 'maxlength': 200}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Timezone choices
        import pytz
        self.fields['timezone'].choices = [(tz, tz) for tz in pytz.common_timezones]
        self.fields['language'].choices = [
            ('en', 'English'), ('es', 'Spanish'), ('fr', 'French'),
            ('de', 'German'), ('ja', 'Japanese'), ('zh', 'Chinese'),
        ]


class TeamForm(forms.ModelForm):
    """Team creation/update form."""
    
    class Meta:
        model = Team
        fields = [
            'name', 'slug', 'description', 'logo', 'is_public',
            'allow_member_invites', 'default_member_role',
            'primary_color', 'secondary_color', 'enable_3d_view',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Team name'}),
            'slug': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'team-slug'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 4, 'placeholder': 'Team description'}),
            'logo': forms.FileInput(attrs={'class': 'form-file-input'}),
            'is_public': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'allow_member_invites': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'default_member_role': forms.Select(attrs={'class': 'form-select'}),
            'primary_color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'secondary_color': forms.TextInput(attrs={'class': 'form-input', 'type': 'color'}),
            'enable_3d_view': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }
    
    def clean_slug(self):
        slug = self.cleaned_data['slug'].lower()
        if not slug.isalnum() and '-' not in slug:
            raise ValidationError('Slug can only contain letters, numbers, and hyphens.')
        
        qs = Team.objects.filter(slug=slug)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError('A team with this slug already exists.')
        
        return slug
    
    def clean_logo(self):
        logo = self.cleaned_data['logo']
        if logo:
            if logo.size > 5 * 1024 * 1024:
                raise ValidationError('Logo must be less than 5MB.')
            
            allowed = ['png', 'jpg', 'jpeg', 'gif', 'svg']
            ext = logo.name.split('.')[-1].lower()
            if ext not in allowed:
                raise ValidationError(f'Logo must be one of: {", ".join(allowed)}')
        
        return logo


class MembershipForm(forms.ModelForm):
    """Team/Project membership form."""
    
    class Meta:
        model = Membership
        fields = ['user', 'role']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-select'}),
            'role': forms.Select(attrs={'class': 'form-select'}),
        }
    
    def __init__(self, *args, **kwargs):
        self.team = kwargs.pop('team', None)
        self.project = kwargs.pop('project', None)
        super().__init__(*args, **kwargs)
        
        # Filter users not already members
        if self.team:
            current_ids = self.team.memberships.filter(is_active=True).values_list('user_id', flat=True)
            self.fields['user'].queryset = User.objects.filter(is_active=True).exclude(id__in=current_ids)
        elif self.project:
            current_ids = self.project.members.filter(is_active=True).values_list('user_id', flat=True)
            self.fields['user'].queryset = User.objects.filter(is_active=True).exclude(id__in=current_ids)
        
        # Role choices based on context
        if self.project:
            self.fields['role'].choices = Membership.ROLE_CHOICES
        else:
            self.fields['role'].choices = [c for c in Membership.ROLE_CHOICES if c[0] != 'owner']


class NotificationPreferenceForm(forms.ModelForm):
    """Notification preferences form."""
    
    class Meta:
        model = NotificationPreference
        fields = [
            'email_task_assigned', 'email_task_updated', 'email_task_comment',
            'email_project_invite', 'email_team_invite', 'email_mentions', 'email_weekly_digest',
            'push_task_assigned', 'push_task_updated', 'push_task_comment',
            'push_project_invite', 'push_team_invite', 'push_mentions',
        ]
        widgets = {
            'email_task_assigned': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'email_task_updated': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'email_task_comment': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'email_project_invite': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'email_team_invite': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'email_mentions': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'email_weekly_digest': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'push_task_assigned': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'push_task_updated': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'push_task_comment': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'push_project_invite': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'push_team_invite': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'push_mentions': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }