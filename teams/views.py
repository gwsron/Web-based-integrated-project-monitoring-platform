"""
Views for Teams app.
"""
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView, FormView
from django.urls import reverse_lazy, reverse
from django.contrib import messages
from django.contrib.auth import login, authenticate
from django.contrib.auth.views import LoginView, LogoutView
from django.http import JsonResponse
from django.db.models import Q, Count
from django.utils import timezone

from teams.models import User, Team, Membership, Notification, NotificationPreference
from teams.forms import UserRegistrationForm, UserProfileForm, TeamForm, MembershipForm, NotificationPreferenceForm
from projects.models import Project


class CustomLoginView(LoginView):
    """Custom login view."""
    template_name = 'teams/login.html'
    redirect_authenticated_user = True
    
    def get_success_url(self):
        return reverse('dashboard:home')


class CustomLogoutView(LogoutView):
    """Custom logout view."""
    next_page = 'teams:login'


class RegisterView(FormView):
    """User registration."""
    template_name = 'teams/register.html'
    form_class = UserRegistrationForm
    success_url = reverse_lazy('dashboard:home')
    
    def form_valid(self, form):
        user = form.save()
        login(self.request, user)
        messages.success(self.request, 'Welcome to Project Monitor!')
        return super().form_valid(form)


class UserProfileView(LoginRequiredMixin, DetailView):
    """User profile view."""
    model = User
    template_name = 'teams/profile.html'
    context_object_name = 'profile_user'
    
    def get_object(self):
        return self.request.user
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Stats
        context['stats'] = {
            'projects_count': Project.objects.filter(members__user=user, members__is_active=True).count(),
            'assigned_tasks': user.assigned_tasks.filter(status__in=['backlog', 'todo', 'in_progress', 'in_review']).count(),
            'completed_tasks': user.assigned_tasks.filter(status='done').count(),
            'teams_count': user.memberships.filter(is_active=True).count(),
        }
        
        # Recent activity
        from projects.models import ProjectActivity
        context['recent_activity'] = ProjectActivity.objects.filter(
            user=user
        ).select_related('project', 'related_task').order_by('-created_at')[:10]
        
        return context


class UserProfileUpdateView(LoginRequiredMixin, UpdateView):
    """Update user profile."""
    model = User
    form_class = UserProfileForm
    template_name = 'teams/profile_form.html'
    success_url = reverse_lazy('teams:profile')
    
    def get_object(self):
        return self.request.user
    
    def form_valid(self, form):
        messages.success(self.request, 'Profile updated successfully.')
        return super().form_valid(form)


class UserListView(LoginRequiredMixin, ListView):
    """List users (for admin/team management)."""
    model = User
    template_name = 'teams/user_list.html'
    context_object_name = 'users'
    paginate_by = 50
    
    def get_queryset(self):
        queryset = User.objects.filter(is_active=True).select_related().annotate(
            projects_count=Count('project_memberships', filter=Q(project_memberships__is_active=True)),
            teams_count=Count('memberships', filter=Q(memberships__is_active=True))
        )
        
        search = self.request.GET.get('search')
        if search:
            queryset = queryset.filter(
                Q(username__icontains=search) | Q(email__icontains=search) |
                Q(first_name__icontains=search) | Q(last_name__icontains=search)
            )
        
        return queryset.order_by('username')


class UserDetailView(LoginRequiredMixin, DetailView):
    """User detail view."""
    model = User
    template_name = 'teams/user_detail.html'
    context_object_name = 'profile_user'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.object
        
        # Projects
        context['projects'] = Project.objects.filter(
            members__user=user,
            members__is_active=True
        ).select_related('owner')[:10]
        
        # Teams
        context['teams'] = user.memberships.filter(is_active=True).select_related('team')
        
        # Assigned tasks
        context['assigned_tasks'] = user.assigned_tasks.filter(
            status__in=['backlog', 'todo', 'in_progress', 'in_review']
        ).select_related('project')[:10]
        
        return context


# Team Views
class TeamListView(LoginRequiredMixin, ListView):
    """List user's teams."""
    model = Team
    template_name = 'teams/list.html'
    context_object_name = 'teams'
    paginate_by = 20
    
    def get_queryset(self):
        user = self.request.user
        return Team.objects.filter(
            memberships__user=user,
            memberships__is_active=True
        ).select_related('owner').annotate(
            member_count=Count('memberships', filter=Q(memberships__is_active=True)),
            project_count=Count('projects', filter=Q(projects__is_active=True))
        ).order_by('-updated_at')


class TeamDetailView(LoginRequiredMixin, DetailView):
    """Team detail view."""
    model = Team
    template_name = 'teams/detail.html'
    context_object_name = 'team'
    
    def get_queryset(self):
        user = self.request.user
        return Team.objects.filter(
            memberships__user=user,
            memberships__is_active=True
        ).select_related('owner').prefetch_related('memberships__user', 'projects')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        team = self.object
        user = self.request.user
        
        # User's membership
        membership = team.memberships.filter(user=user, is_active=True).first()
        context['membership'] = membership
        context['is_admin'] = membership and membership.can_manage_team
        
        # Members
        context['members'] = team.memberships.filter(is_active=True).select_related('user', 'added_by')
        
        # Projects
        context['projects'] = team.projects.filter(is_active=True).select_related('owner')[:10]
        
        # Stats
        context['stats'] = {
            'members': team.member_count,
            'projects': team.project_count,
            'active_projects': team.projects.filter(status='active', is_active=True).count(),
        }
        
        return context


class TeamCreateView(LoginRequiredMixin, CreateView):
    """Create new team."""
    model = Team
    form_class = TeamForm
    template_name = 'teams/form.html'
    
    def form_valid(self, form):
        form.instance.owner = self.request.user
        response = super().form_valid(form)
        
        # Add creator as owner
        Membership.objects.create(
            team=self.object,
            user=self.request.user,
            role='owner',
            added_by=self.request.user
        )
        
        messages.success(self.request, f'Team "{self.object.name}" created successfully.')
        return response
    
    def get_success_url(self):
        return reverse('teams:detail', kwargs={'pk': self.object.pk})


class TeamUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """Update team."""
    model = Team
    form_class = TeamForm
    template_name = 'teams/form.html'
    
    def test_func(self):
        team = self.get_object()
        membership = team.memberships.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_team
    
    def get_success_url(self):
        return reverse('teams:detail', kwargs={'pk': self.object.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Team updated successfully.')
        return super().form_valid(form)


class TeamDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """Delete team."""
    model = Team
    template_name = 'teams/confirm_delete.html'
    success_url = reverse_lazy('teams:list')
    
    def test_func(self):
        team = self.get_object()
        return team.owner == self.request.user
    
    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Team deleted successfully.')
        return super().delete(request, *args, **kwargs)


# Team Members
class TeamMemberListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """List team members."""
    model = Membership
    template_name = 'teams/members.html'
    context_object_name = 'members'
    
    def get_queryset(self):
        self.team = get_object_or_404(Team, pk=self.kwargs['pk'])
        return self.team.memberships.filter(is_active=True).select_related('user', 'added_by')
    
    def test_func(self):
        team = get_object_or_404(Team, pk=self.kwargs['pk'])
        membership = team.memberships.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_team
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['team'] = self.team
        context['role_choices'] = Membership.ROLE_CHOICES
        return context


class TeamMemberAddView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """Add member to team."""
    model = Membership
    form_class = MembershipForm
    template_name = 'teams/member_form.html'
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        self.team = get_object_or_404(Team, pk=self.kwargs['pk'])
        kwargs['team'] = self.team
        return kwargs
    
    def test_func(self):
        team = get_object_or_404(Team, pk=self.kwargs['pk'])
        membership = team.memberships.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_team
    
    def form_valid(self, form):
        form.instance.team = self.team
        form.instance.added_by = self.request.user
        messages.success(self.request, 'Member added successfully.')
        return super().form_valid(form)
    
    def get_success_url(self):
        return reverse('teams:members', kwargs={'pk': self.team.pk})


class TeamMemberUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """Update team member."""
    model = Membership
    form_class = MembershipForm
    template_name = 'teams/member_form.html'
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['team'] = self.object.team
        return kwargs
    
    def test_func(self):
        member = self.get_object()
        membership = member.team.memberships.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_team
    
    def get_success_url(self):
        return reverse('teams:members', kwargs={'pk': self.object.team.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Member updated successfully.')
        return super().form_valid(form)


class TeamMemberRemoveView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """Remove member from team."""
    model = Membership
    template_name = 'teams/member_confirm_remove.html'
    
    def test_func(self):
        member = self.get_object()
        membership = member.team.memberships.filter(user=self.request.user, is_active=True).first()
        return membership and membership.can_manage_team
    
    def get_success_url(self):
        return reverse('teams:members', kwargs={'pk': self.object.team.pk})
    
    def delete(self, request, *args, **kwargs):
        member = self.get_object()
        member.is_active = False
        member.save()
        messages.success(request, 'Member removed successfully.')
        return redirect(self.get_success_url())


# Notifications
class NotificationListView(LoginRequiredMixin, ListView):
    """List user notifications."""
    model = Notification
    template_name = 'teams/notifications.html'
    context_object_name = 'notifications'
    paginate_by = 30
    
    def get_queryset(self):
        return Notification.objects.filter(
            recipient=self.request.user
        ).select_related('sender', 'related_project', 'related_task', 'related_team').order_by('-created_at')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['unread_count'] = Notification.objects.filter(
            recipient=self.request.user, is_read=False
        ).count()
        return context


@require_POST
def notification_mark_read(request, pk):
    """Mark notification as read."""
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notification.mark_as_read()
    
    if request.headers.get('HX-Request'):
        return HttpResponse('')
    
    return JsonResponse({'success': True})


@require_POST
def notification_mark_all_read(request):
    """Mark all notifications as read."""
    Notification.objects.filter(
        recipient=request.user, is_read=False
    ).update(is_read=True, read_at=timezone.now())
    
    if request.headers.get('HX-Request'):
        return HttpResponse('')
    
    return JsonResponse({'success': True})


class NotificationPreferenceView(LoginRequiredMixin, UpdateView):
    """Update notification preferences."""
    model = NotificationPreference
    form_class = NotificationPreferenceForm
    template_name = 'teams/notification_preferences.html'
    success_url = reverse_lazy('teams:notification_preferences')
    
    def get_object(self):
        obj, created = NotificationPreference.objects.get_or_create(user=self.request.user)
        return obj
    
    def form_valid(self, form):
        messages.success(self.request, 'Notification preferences updated.')
        return super().form_valid(form)


# HTMX Partials
def user_avatar_partial(request, pk):
    """Render user avatar for HTMX."""
    user = get_object_or_404(User, pk=pk)
    return render(request, 'teams/partials/avatar.html', {'user': user})


def user_card_partial(request, pk):
    """Render user card for HTMX."""
    user = get_object_or_404(User, pk=pk)
    return render(request, 'teams/partials/user_card.html', {'user': user})


def team_card_partial(request, pk):
    """Render team card for HTMX."""
    team = get_object_or_404(Team, pk=pk)
    return render(request, 'teams/partials/team_card.html', {'team': team})


def notification_bell_partial(request):
    """Render notification bell with count for HTMX."""
    if not request.user.is_authenticated:
        return HttpResponse('')
    
    unread_count = Notification.objects.filter(
        recipient=request.user, is_read=False
    ).count()
    
    recent = Notification.objects.filter(
        recipient=request.user
    ).select_related('sender', 'related_project', 'related_task').order_by('-created_at')[:5]
    
    return render(request, 'teams/partials/notification_bell.html', {
        'unread_count': unread_count,
        'recent_notifications': recent,
    })


# API
def user_search_api(request):
    """Search users API."""
    query = request.GET.get('q', '')
    if len(query) < 2:
        return JsonResponse({'users': []})
    
    users = User.objects.filter(
        Q(username__icontains=query) | Q(email__icontains=query) |
        Q(first_name__icontains=query) | Q(last_name__icontains=query),
        is_active=True
    )[:10]
    
    data = {
        'users': [
            {
                'id': u.id,
                'username': u.username,
                'email': u.email,
                'full_name': u.get_full_name(),
                'avatar': u.avatar.url if u.avatar else None,
                'initials': u.initials,
            }
            for u in users
        ]
    }
    
    return JsonResponse(data)