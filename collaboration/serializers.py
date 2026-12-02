"""
Serializers for Collaboration app.
"""
from rest_framework import serializers
from django.db.models import Count
from django.utils import timezone

from collaboration.models import (
    Comment, Mention, Notification, NotificationPreference,
    Reaction, Activity, Watch, Announcement, AnnouncementRead
)
from accounts.serializers import UserSimpleSerializer
from projects.serializers import ProjectSimpleSerializer, TaskSimpleSerializer


class CommentSerializer(serializers.ModelSerializer):
    """Comment serializer."""
    created_by = UserSimpleSerializer(read_only=True)
    edited_by = UserSimpleSerializer(read_only=True)
    mentions = UserSimpleSerializer(many=True, read_only=True)
    mention_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    replies = serializers.SerializerMethodField()
    reply_count = serializers.IntegerField(read_only=True)
    reaction_summary = serializers.SerializerMethodField()
    user_reactions = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = '__all__'
        read_only_fields = ['id', 'content_html', 'edited_at', 'edited_by', 'is_pinned', 'pinned_by', 'pinned_at', 'is_resolved', 'resolved_by', 'resolved_at', 'created', 'modified']

    def get_replies(self, obj):
        replies = obj.replies.all()[:3]  # Limit nested
        return CommentSerializer(replies, many=True, context=self.context).data

    def get_reaction_summary(self, obj):
        # Aggregate reactions
        summary = {}
        for emoji, users in obj.reactions.items():
            summary[emoji] = len(users)
        return summary

    def get_user_reactions(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            return [emoji for emoji, users in obj.reactions.items() if str(request.user.id) in users]
        return []

    def create(self, validated_data):
        mention_ids = validated_data.pop('mention_ids', [])
        request = self.context['request']

        validated_data['created_by'] = request.user
        comment = Comment.objects.create(**validated_data)

        if mention_ids:
            from accounts.models import User
            users = User.objects.filter(id__in=mention_ids)
            comment.mentions.set(users)

            # Create mention records and notifications
            for user in users:
                from collaboration.models import Mention, Notification
                from django.contrib.contenttypes.models import ContentType

                ct = ContentType.objects.get_for_model(Comment)
                Mention.objects.create(
                    user=user,
                    content_type=ct,
                    object_id=comment.id,
                    mentioned_by=request.user,
                    context=comment.content[:200],
                )

                Notification.objects.create(
                    recipient=user,
                    actor=request.user,
                    verb='mentioned you in a comment',
                    type=Notification.Type.MENTIONED,
                    target_content_type=ct,
                    target_object_id=comment.id,
                    project=comment.project,
                )

        return comment


class MentionSerializer(serializers.ModelSerializer):
    """Mention serializer."""
    user = UserSimpleSerializer(read_only=True)
    mentioned_by = UserSimpleSerializer(read_only=True)

    class Meta:
        model = Mention
        fields = '__all__'
        read_only_fields = '__all__'


class NotificationSerializer(serializers.ModelSerializer):
    """Notification serializer."""
    actor = UserSimpleSerializer(read_only=True)
    target = serializers.SerializerMethodField()
    action_object = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)

    class Meta:
        model = Notification
        fields = '__all__'
        read_only_fields = '__all__'

    def get_target(self, obj):
        if obj.target_content_type and obj.target_object_id:
            try:
                target = obj.target_content_type.get_object_for_this_type(id=obj.target_object_id)
                return {
                    'id': str(target.id),
                    'type': obj.target_content_type.model,
                    'repr': str(target),
                }
            except Exception:
                pass
        return None

    def get_action_object(self, obj):
        if obj.action_content_type and obj.action_object_id:
            try:
                action = obj.action_content_type.get_object_for_this_type(id=obj.action_object_id)
                return {
                    'id': str(action.id),
                    'type': obj.action_content_type.model,
                    'repr': str(action),
                }
            except Exception:
                pass
        return None


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    """Notification preference serializer."""
    class Meta:
        model = NotificationPreference
        fields = '__all__'
        read_only_fields = ['id', 'user', 'created', 'modified']


class ReactionSerializer(serializers.ModelSerializer):
    """Reaction serializer."""
    user = UserSimpleSerializer(read_only=True)

    class Meta:
        model = Reaction
        fields = '__all__'
        read_only_fields = ['id', 'user', 'created']


class ReactionSummarySerializer(serializers.Serializer):
    """Reaction summary for an object."""
    emoji = serializers.CharField()
    count = serializers.IntegerField()
    users = UserSimpleSerializer(many=True)
    user_reacted = serializers.BooleanField()


class ActivitySerializer(serializers.ModelSerializer):
    """Activity serializer."""
    actor = UserSimpleSerializer(read_only=True)
    target = serializers.SerializerMethodField()
    action_object = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)
    organization = serializers.SerializerMethodField()

    class Meta:
        model = Activity
        fields = '__all__'
        read_only_fields = '__all__'

    def get_target(self, obj):
        if obj.target_content_type and obj.target_object_id:
            try:
                target = obj.target_content_type.get_object_for_this_type(id=obj.target_object_id)
                return {
                    'id': str(target.id),
                    'type': obj.target_content_type.model,
                    'repr': str(target),
                }
            except Exception:
                pass
        return None

    def get_action_object(self, obj):
        if obj.action_content_type and obj.action_object_id:
            try:
                action = obj.action_content_type.get_object_for_this_type(id=obj.action_object_id)
                return {
                    'id': str(action.id),
                    'type': obj.action_content_type.model,
                    'repr': str(action),
                }
            except Exception:
                pass
        return None

    def get_organization(self, obj):
        if obj.organization:
            return {'id': str(obj.organization.id), 'name': obj.organization.name}
        return None


class WatchSerializer(serializers.ModelSerializer):
    """Watch serializer."""
    user = UserSimpleSerializer(read_only=True)

    class Meta:
        model = Watch
        fields = '__all__'
        read_only_fields = ['id', 'user', 'created']


class AnnouncementSerializer(serializers.ModelSerializer):
    """Announcement serializer."""
    created_by = UserSimpleSerializer(read_only=True)
    project = ProjectSimpleSerializer(read_only=True)
    target_users = UserSimpleSerializer(many=True, read_only=True)
    target_teams = serializers.SerializerMethodField()
    is_read = serializers.SerializerMethodField()
    read_at = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = '__all__'
        read_only_fields = ['id', 'created_by', 'published_at', 'created', 'modified']

    def get_target_teams(self, obj):
        return [{'id': str(t.id), 'name': t.name} for t in obj.target_teams.all()]

    def get_is_read(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            return AnnouncementRead.objects.filter(announcement=obj, user=request.user).exists()
        return False

    def get_read_at(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            read = AnnouncementRead.objects.filter(announcement=obj, user=request.user).first()
            return read.created if read else None
        return None


class AnnouncementCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating announcement."""
    target_user_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    target_team_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)

    class Meta:
        model = Announcement
        fields = ['title', 'content', 'priority', 'is_published', 'expires_at', 'target_user_ids', 'target_team_ids', 'target_roles', 'dismissible']

    def create(self, validated_data):
        target_user_ids = validated_data.pop('target_user_ids', [])
        target_team_ids = validated_data.pop('target_team_ids', [])
        request = self.context['request']
        project = self.context.get('project')
        organization = request.organization

        validated_data['organization'] = organization
        if project:
            validated_data['project'] = project

        announcement = Announcement.objects.create(**validated_data)

        if target_user_ids:
            from accounts.models import User
            users = User.objects.filter(id__in=target_user_ids)
            announcement.target_users.set(users)

        if target_team_ids:
            from accounts.models import Team
            teams = Team.objects.filter(id__in=target_team_ids)
            announcement.target_teams.set(teams)

        if validated_data.get('is_published'):
            announcement.published_at = timezone.now()
            announcement.save(update_fields=['published_at'])

        return announcement


class AnnouncementReadSerializer(serializers.ModelSerializer):
    """Announcement read serializer."""
    class Meta:
        model = AnnouncementRead
        fields = '__all__'
        read_only_fields = '__all__'