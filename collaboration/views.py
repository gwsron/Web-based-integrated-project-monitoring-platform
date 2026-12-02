"""
Views for Collaboration app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Count
from django.utils import timezone

from collaboration.models import (
    Comment, Mention, Notification, NotificationPreference,
    Reaction, Activity, Watch, Announcement, AnnouncementRead
)
from collaboration.serializers import (
    CommentSerializer, MentionSerializer,
    NotificationSerializer, NotificationPreferenceSerializer,
    ReactionSerializer, ReactionSummarySerializer,
    ActivitySerializer, WatchSerializer,
    AnnouncementSerializer, AnnouncementCreateSerializer, AnnouncementReadSerializer,
)
from core.permissions import IsProjectMember, IsProjectManager


class CommentViewSet(viewsets.ModelViewSet):
    """ViewSet for Comment management."""
    queryset = Comment.objects.filter(is_active=True).select_related(
        'created_by', 'edited_by', 'parent', 'pinned_by', 'resolved_by'
    ).prefetch_related('mentions', 'replies')
    serializer_class = CommentSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['content_type', 'object_id', 'parent', 'is_resolved']
    ordering = ['created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    @action(detail=True, methods=['post'])
    def add_reaction(self, request, pk=None):
        """Add reaction to comment."""
        comment = self.get_object()
        emoji = request.data.get('emoji')

        if not emoji:
            return Response({'detail': 'emoji required'}, status=status.HTTP_400_BAD_REQUEST)

        reactions = comment.reactions or {}
        user_id = str(request.user.id)

        if emoji not in reactions:
            reactions[emoji] = []

        if user_id not in reactions[emoji]:
            reactions[emoji].append(user_id)
            comment.reactions = reactions
            comment.save(update_fields=['reactions', 'modified'])

        return Response({'reactions': reactions, 'added': True})

    @action(detail=True, methods=['post'])
    def remove_reaction(self, request, pk=None):
        """Remove reaction from comment."""
        comment = self.get_object()
        emoji = request.data.get('emoji')

        if not emoji:
            return Response({'detail': 'emoji required'}, status=status.HTTP_400_BAD_REQUEST)

        reactions = comment.reactions or {}
        user_id = str(request.user.id)

        if emoji in reactions and user_id in reactions[emoji]:
            reactions[emoji].remove(user_id)
            if not reactions[emoji]:
                del reactions[emoji]
            comment.reactions = reactions
            comment.save(update_fields=['reactions', 'modified'])

        return Response({'reactions': reactions, 'removed': True})

    @action(detail=True, methods=['post'])
    def pin(self, request, pk=None):
        """Pin comment."""
        comment = self.get_object()
        comment.is_pinned = True
        comment.pinned_by = request.user
        comment.pinned_at = timezone.now()
        comment.save(update_fields=['is_pinned', 'pinned_by', 'pinned_at', 'modified'])
        return Response(CommentSerializer(comment, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def unpin(self, request, pk=None):
        """Unpin comment."""
        comment = self.get_object()
        comment.is_pinned = False
        comment.pinned_by = None
        comment.pinned_at = None
        comment.save(update_fields=['is_pinned', 'pinned_by', 'pinned_at', 'modified'])
        return Response({'detail': 'Comment unpinned'})

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        """Resolve comment."""
        comment = self.get_object()
        comment.is_resolved = True
        comment.resolved_by = request.user
        comment.resolved_at = timezone.now()
        comment.save(update_fields=['is_resolved', 'resolved_by', 'resolved_at', 'modified'])
        return Response(CommentSerializer(comment, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def unresolve(self, request, pk=None):
        """Unresolve comment."""
        comment = self.get_object()
        comment.is_resolved = False
        comment.resolved_by = None
        comment.resolved_at = None
        comment.save(update_fields=['is_resolved', 'resolved_by', 'resolved_at', 'modified'])
        return Response({'detail': 'Comment unresolved'})


class MentionViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Mentions."""
    queryset = Mention.objects.select_related('user', 'mentioned_by', 'content_type')
    serializer_class = MentionSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['user', 'is_read', 'content_type']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset
        return self.queryset.filter(user=user)

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        """Mark mention as read."""
        mention = self.get_object()
        if mention.user != request.user:
            return Response({'detail': 'Not authorized'}, status=status.HTTP_403_FORBIDDEN)

        mention.is_read = True
        mention.read_at = timezone.now()
        mention.save(update_fields=['is_read', 'read_at', 'modified'])
        return Response(MentionSerializer(mention, context={'request': request}).data)

    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        """Mark all mentions as read."""
        self.get_queryset().filter(is_read=False).update(is_read=True, read_at=timezone.now())
        return Response({'detail': 'All mentions marked as read'})


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Notifications."""
    queryset = Notification.objects.select_related('recipient', 'actor', 'target_content_type', 'action_content_type', 'project')
    serializer_class = NotificationSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['type', 'level', 'unread', 'project']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset
        return self.queryset.filter(recipient=user)

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        """Mark notification as read."""
        notification = self.get_object()
        if notification.recipient != request.user:
            return Response({'detail': 'Not authorized'}, status=status.HTTP_403_FORBIDDEN)

        notification.mark_as_read()
        return Response(NotificationSerializer(notification, context={'request': request}).data)

    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        """Mark all notifications as read."""
        self.get_queryset().filter(unread=True).update(unread=False, read_at=timezone.now())
        return Response({'detail': 'All notifications marked as read'}

    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        """Get unread notification count."""
        count = self.get_queryset().filter(unread=True).count()
        return Response({'count': count})

    @action(detail=False, methods=['get'])
    def by_type(self, request):
        """Get notifications grouped by type."""
        queryset = self.get_queryset()
        grouped = {}
        for notif in queryset[:100]:
            if notif.type not in grouped:
                grouped[notif.type] = []
            grouped[notif.type].append(NotificationSerializer(notif, context={'request': request}).data)
        return Response(grouped)


class NotificationPreferenceViewSet(viewsets.ModelViewSet):
    """ViewSet for Notification Preferences."""
    queryset = NotificationPreference.objects.select_related('user')
    serializer_class = NotificationPreferenceSerializer
    permission_classes = [IsProjectMember]

    def get_queryset(self):
        return self.queryset.filter(user=self.request.user)

    def get_object(self):
        obj, created = NotificationPreference.objects.get_or_create(user=self.request.user)
        return obj

    @action(detail=False, methods=['get', 'put', 'patch'])
    def me(self, request):
        """Get or update current user's preferences."""
        pref, created = NotificationPreference.objects.get_or_create(user=request.user)
        if request.method == 'GET':
            serializer = self.get_serializer(pref)
            return Response(serializer.data)
        else:
            serializer = self.get_serializer(pref, data=request.data, partial=request.method == 'PATCH')
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(serializer.data)


class ReactionViewSet(viewsets.ModelViewSet):
    """ViewSet for Reactions."""
    queryset = Reaction.objects.select_related('user', 'content_type')
    serializer_class = ReactionSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['content_type', 'object_id', 'emoji']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset
        return self.queryset.filter(user=user)

    @action(detail=False, methods=['get'])
    def summary(self, request):
        """Get reaction summary for an object."""
        content_type_id = request.query_params.get('content_type_id')
        object_id = request.query_params.get('object_id')

        if not content_type_id or not object_id:
            return Response({'detail': 'content_type_id and object_id required'}, status=status.HTTP_400_BAD_REQUEST)

        from django.contrib.contenttypes.models import ContentType
        try:
            ct = ContentType.objects.get(id=content_type_id)
        except ContentType.DoesNotExist:
            return Response({'detail': 'Content type not found'}, status=status.HTTP_404_NOT_FOUND)

        reactions = Reaction.objects.filter(
            content_type=ct,
            object_id=object_id
        ).select_related('user')

        # Group by emoji
        summary = {}
        for reaction in reactions:
            if reaction.emoji not in summary:
                summary[reaction.emoji] = {'emoji': reaction.emoji, 'count': 0, 'users': [], 'user_reacted': False}
            summary[reaction.emoji]['count'] += 1
            summary[reaction.emoji]['users'].append(UserSimpleSerializer(reaction.user).data)
            if reaction.user == request.user:
                summary[reaction.emoji]['user_reacted'] = True

        return Response(list(summary.values()))


class ActivityViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Activity Feed."""
    queryset = Activity.objects.select_related('actor', 'target_content_type', 'action_content_type', 'project', 'organization')
    serializer_class = ActivitySerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['actor', 'target_content_type', 'action_content_type', 'project', 'organization']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)

        return self.queryset.filter(
            Q(project_id__in=project_ids) | Q(organization_id__in=org_ids)
        ).distinct()

    @action(detail=False, methods=['get'])
    def project_feed(self, request):
        """Get activity feed for a project."""
        project_id = request.query_params.get('project_id')
        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        activities = self.get_queryset().filter(project_id=project_id)[:50]
        serializer = self.get_serializer(activities, many=True)
        return Response(serializer.data)


class WatchViewSet(viewsets.ModelViewSet):
    """ViewSet for Watches."""
    queryset = Watch.objects.select_related('user', 'content_type')
    serializer_class = WatchSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['user', 'content_type']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset
        return self.queryset.filter(user=user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=['post'])
    def toggle(self, request):
        """Toggle watch on an object."""
        content_type_id = request.data.get('content_type_id')
        object_id = request.data.get('object_id')

        if not content_type_id or not object_id:
            return Response({'detail': 'content_type_id and object_id required'}, status=status.HTTP_400_BAD_REQUEST)

        from django.contrib.contenttypes.models import ContentType
        try:
            ct = ContentType.objects.get(id=content_type_id)
        except ContentType.DoesNotExist:
            return Response({'detail': 'Content type not found'}, status=status.HTTP_404_NOT_FOUND)

        watch, created = Watch.objects.get_or_create(
            user=request.user,
            content_type=ct,
            object_id=object_id,
        )

        if not created:
            watch.delete()
            return Response({'watching': False})

        return Response(WatchSerializer(watch, context={'request': request}).data, status=status.HTTP_201_CREATED)


class AnnouncementViewSet(viewsets.ModelViewSet):
    """ViewSet for Announcements."""
    queryset = Announcement.objects.select_related('created_by', 'organization', 'project').prefetch_related('target_users', 'target_teams')
    serializer_class = AnnouncementSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'content']
    filterset_fields = ['organization', 'project', 'priority', 'is_published']
    ordering = ['-published_at', '-created']

    def get_serializer_class(self):
        if self.action == 'create':
            return AnnouncementCreateSerializer
        return AnnouncementSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)

        return self.queryset.filter(
            Q(organization_id__in=org_ids) |
            Q(project_id__in=project_ids) |
            Q(target_users=user) |
            Q(target_teams__members=user)
        ).distinct()

    def perform_create(self, serializer):
        project = self.get_project()
        serializer.save(created_by=self.request.user, project=project)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        """Publish announcement."""
        announcement = self.get_object()
        if announcement.is_published:
            return Response({'detail': 'Already published'}, status=status.HTTP_400_BAD_REQUEST)

        announcement.is_published = True
        announcement.published_at = timezone.now()
        announcement.save(update_fields=['is_published', 'published_at', 'modified'])

        # Create notifications for target users
        self._notify_targets(announcement)

        return Response(AnnouncementSerializer(announcement, context={'request': request}).data)

    def _notify_targets(self, announcement):
        """Send notifications to target users."""
        from collaboration.models import Notification
        from django.contrib.contenttypes.models import ContentType

        ct = ContentType.objects.get_for_model(Announcement)

        # Direct targets
        for user in announcement.target_users.all():
            Notification.objects.create(
                recipient=user,
                actor=announcement.created_by,
                verb='posted an announcement',
                type=Notification.Type.SYSTEM,
                description=announcement.title,
                target_content_type=ct,
                target_object_id=announcement.id,
                project=announcement.project,
                action_url=announcement.get_absolute_url() if hasattr(announcement, 'get_absolute_url') else '',
            )

        # Team targets
        for team in announcement.target_teams.all():
            for membership in team.team_memberships.filter(is_active=True):
                Notification.objects.create(
                    recipient=membership.user,
                    actor=announcement.created_by,
                    verb='posted an announcement',
                    type=Notification.Type.SYSTEM,
                    description=announcement.title,
                    target_content_type=ct,
                    target_object_id=announcement.id,
                    project=announcement.project,
                )

    @action(detail=True, methods=['post'])
    def read(self, request, pk=None):
        """Mark announcement as read."""
        announcement = self.get_object()
        read, created = AnnouncementRead.objects.get_or_create(
            announcement=announcement,
            user=request.user,
        )
        return Response({'read': True, 'read_at': read.created})

    @action(detail=True, methods=['post'])
    def dismiss(self, request, pk=None):
        """Dismiss announcement (mark as read)."""
        return self.read(request, pk)

    @action(detail=False, methods=['get'])
    def active(self, request):
        """Get active announcements for user."""
        now = timezone.now()
        announcements = self.get_queryset().filter(
            is_published=True,
            published_at__lte=now,
        ).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now)
        )

        # Filter by user targeting
        user = request.user
        announcements = announcements.filter(
            Q(target_users__isnull=True) | Q(target_users=user) |
            Q(target_teams__members=user) |
            Q(target_roles__contains=[user.get_organization_role(request.organization)]) if request.organization else Q()
        ).distinct()

        # Exclude dismissed
        read_ids = AnnouncementRead.objects.filter(user=user).values_list('announcement_id', flat=True)
        announcements = announcements.exclude(id__in=read_ids)

        serializer = self.get_serializer(announcements[:10], many=True)
        return Response(serializer.data)