"""
WebSocket consumers for Project Monitoring Platform.
"""
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model

User = get_user_model()


class BaseConsumer(AsyncWebsocketConsumer):
    """Base consumer with common functionality."""

    async def connect(self):
        self.user = self.scope['user']
        if not self.user.is_authenticated:
            await self.close(code=4001)
            return

        # Add to user's personal group
        self.user_group = f'user_{self.user.id}'
        await self.channel_layer.group_add(self.user_group, self.channel_name)

        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, 'user_group'):
            await self.channel_layer.group_discard(self.user_group, self.channel_name)

        # Leave all joined groups
        for group in getattr(self, 'groups', []):
            await self.channel_layer.group_discard(group, self.channel_name)

    async def send_json(self, content):
        await self.send(text_data=json.dumps(content))

    @database_sync_to_async
    def get_user(self, user_id):
        try:
            return User.objects.get(id=user_id)
        except User.DoesNotExist:
            return None


class NotificationConsumer(BaseConsumer):
    """Handle real-time notifications."""

    async def connect(self):
        await super().connect()
        # Join organization notification group
        if hasattr(self.scope, 'organization') and self.scope.organization:
            self.org_group = f'org_{self.scope.organization.id}_notifications'
            await self.channel_layer.group_add(self.org_group, self.channel_name)
            self.groups = [self.org_group]

    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data.get('action')

        if action == 'mark_read':
            notification_id = data.get('notification_id')
            await self.mark_notification_read(notification_id)

    async def mark_notification_read(self, notification_id):
        from notifications.models import Notification
        from channels.db import database_sync_to_async

        @database_sync_to_async
        def mark_read():
            try:
                notification = Notification.objects.get(
                    id=notification_id,
                    recipient=self.user
                )
                notification.mark_as_read()
                return True
            except Notification.DoesNotExist:
                return False

        await mark_read()

    # Event handlers
    async def notification_new(self, event):
        await self.send_json({
            'type': 'notification.new',
            'notification': event['notification'],
        })

    async def notification_update(self, event):
        await self.send_json({
            'type': 'notification.update',
            'notification': event['notification'],
        })


class TaskConsumer(BaseConsumer):
    """Handle real-time task updates."""

    async def connect(self):
        await super().connect()

        # Join project task group
        self.project_id = self.scope['url_route']['kwargs'].get('project_id')
        self.task_id = self.scope['url_route']['kwargs'].get('task_id')

        if self.project_id:
            self.project_group = f'project_{self.project_id}_tasks'
            await self.channel_layer.group_add(self.project_group, self.channel_name)
            self.groups = [self.project_group]

        if self.task_id:
            self.task_group = f'task_{self.task_id}'
            await self.channel_layer.group_add(self.task_group, self.channel_name)
            if not hasattr(self, 'groups'):
                self.groups = []
            self.groups.append(self.task_group)

    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data.get('action')

        if action == 'subscribe_task':
            task_id = data.get('task_id')
            if task_id:
                await self.subscribe_to_task(task_id)

        elif action == 'unsubscribe_task':
            task_id = data.get('task_id')
            if task_id:
                await self.unsubscribe_from_task(task_id)

        elif action == 'typing':
            # Broadcast typing indicator
            await self.channel_layer.group_send(
                f'task_{data.get("task_id")}',
                {
                    'type': 'task_typing',
                    'user_id': str(self.user.id),
                    'user_name': self.user.get_full_name() or self.user.username,
                }
            )

    async def subscribe_to_task(self, task_id):
        group = f'task_{task_id}'
        await self.channel_layer.group_add(group, self.channel_name)
        if not hasattr(self, 'groups'):
            self.groups = []
        self.groups.append(group)

    async def unsubscribe_from_task(self, task_id):
        group = f'task_{task_id}'
        await self.channel_layer.group_discard(group, self.channel_name)
        if hasattr(self, 'groups'):
            self.groups = [g for g in self.groups if g != group]

    # Event handlers
    async def task_created(self, event):
        await self.send_json({
            'type': 'task.created',
            'task': event['task'],
        })

    async def task_updated(self, event):
        await self.send_json({
            'type': 'task.updated',
            'task': event['task'],
            'changes': event.get('changes', {}),
        })

    async def task_deleted(self, event):
        await self.send_json({
            'type': 'task.deleted',
            'task_id': event['task_id'],
        })

    async def task_status_changed(self, event):
        await self.send_json({
            'type': 'task.status_changed',
            'task_id': event['task_id'],
            'old_status': event['old_status'],
            'new_status': event['new_status'],
        })

    async def task_assigned(self, event):
        await self.send_json({
            'type': 'task.assigned',
            'task_id': event['task_id'],
            'assignee': event['assignee'],
        })

    async def task_comment_added(self, event):
        await self.send_json({
            'type': 'task.comment_added',
            'task_id': event['task_id'],
            'comment': event['comment'],
        })

    async def task_typing(self, event):
        await self.send_json({
            'type': 'task.typing',
            'user_id': event['user_id'],
            'user_name': event['user_name'],
        })


class SprintConsumer(BaseConsumer):
    """Handle real-time sprint updates."""

    async def connect(self):
        await super().connect()

        self.project_id = self.scope['url_route']['kwargs'].get('project_id')
        if self.project_id:
            self.group = f'project_{self.project_id}_sprints'
            await self.channel_layer.group_add(self.group, self.channel_name)
            self.groups = [self.group]

    # Event handlers
    async def sprint_created(self, event):
        await self.send_json({
            'type': 'sprint.created',
            'sprint': event['sprint'],
        })

    async def sprint_updated(self, event):
        await self.send_json({
            'type': 'sprint.updated',
            'sprint': event['sprint'],
            'changes': event.get('changes', {}),
        })

    async def sprint_started(self, event):
        await self.send_json({
            'type': 'sprint.started',
            'sprint': event['sprint'],
        })

    async def sprint_completed(self, event):
        await self.send_json({
            'type': 'sprint.completed',
            'sprint': event['sprint'],
        })

    async def sprint_task_added(self, event):
        await self.send_json({
            'type': 'sprint.task_added',
            'sprint_id': event['sprint_id'],
            'task': event['task'],
        })

    async def sprint_task_removed(self, event):
        await self.send_json({
            'type': 'sprint.task_removed',
            'sprint_id': event['sprint_id'],
            'task_id': event['task_id'],
        })


class BoardConsumer(BaseConsumer):
    """Handle real-time board updates (Kanban/Scrum)."""

    async def connect(self):
        await super().connect()

        self.board_id = self.scope['url_route']['kwargs'].get('board_id')
        if self.board_id:
            self.group = f'board_{self.board_id}'
            await self.channel_layer.group_add(self.group, self.channel_name)
            self.groups = [self.group]

    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data.get('action')

        if action == 'card_move':
            await self.handle_card_move(data)

        elif action == 'column_update':
            await self.handle_column_update(data)

    async def handle_card_move(self, data):
        # Validate and broadcast card move
        await self.channel_layer.group_send(
            self.group,
            {
                'type': 'card_moved',
                'card_id': data['card_id'],
                'from_column': data['from_column'],
                'to_column': data['to_column'],
                'position': data['position'],
                'user_id': str(self.user.id),
            }
        )

    async def handle_column_update(self, data):
        await self.channel_layer.group_send(
            self.group,
            {
                'type': 'column_updated',
                'column_id': data['column_id'],
                'changes': data['changes'],
            }
        )

    # Event handlers
    async def card_created(self, event):
        await self.send_json({
            'type': 'card.created',
            'card': event['card'],
        })

    async def card_updated(self, event):
        await self.send_json({
            'type': 'card.updated',
            'card': event['card'],
            'changes': event.get('changes', {}),
        })

    async def card_deleted(self, event):
        await self.send_json({
            'type': 'card.deleted',
            'card_id': event['card_id'],
        })

    async def card_moved(self, event):
        await self.send_json({
            'type': 'card.moved',
            'card_id': event['card_id'],
            'from_column': event['from_column'],
            'to_column': event['to_column'],
            'position': event['position'],
            'user_id': event['user_id'],
        })

    async def column_created(self, event):
        await self.send_json({
            'type': 'column.created',
            'column': event['column'],
        })

    async def column_updated(self, event):
        await self.send_json({
            'type': 'column.updated',
            'column_id': event['column_id'],
            'changes': event['changes'],
        })

    async def column_deleted(self, event):
        await self.send_json({
            'type': 'column.deleted',
            'column_id': event['column_id'],
        })

    async def column_reordered(self, event):
        await self.send_json({
            'type': 'column.reordered',
            'columns': event['columns'],
        })


class DashboardConsumer(BaseConsumer):
    """Handle real-time dashboard widget updates."""

    async def connect(self):
        await super().connect()

        self.dashboard_id = self.scope['url_route']['kwargs'].get('dashboard_id')
        if self.dashboard_id:
            self.group = f'dashboard_{self.dashboard_id}'
            await self.channel_layer.group_add(self.group, self.channel_name)
            self.groups = [self.group]

    # Event handlers
    async def widget_updated(self, event):
        await self.send_json({
            'type': 'widget.updated',
            'widget_id': event['widget_id'],
            'data': event['data'],
        })

    async def widget_refresh(self, event):
        await self.send_json({
            'type': 'widget.refresh',
            'widget_id': event['widget_id'],
        })


class PresenceConsumer(BaseConsumer):
    """Handle user presence in rooms (e.g., collaborative editing)."""

    async def connect(self):
        await super().connect()

        self.room_id = self.scope['url_route']['kwargs'].get('room_id')
        if self.room_id:
            self.room_group = f'presence_{self.room_id}'
            await self.channel_layer.group_add(self.room_group, self.channel_name)
            self.groups = [self.room_group]

            # Notify others of join
            await self.channel_layer.group_send(
                self.room_group,
                {
                    'type': 'user_joined',
                    'user_id': str(self.user.id),
                    'user_name': self.user.get_full_name() or self.user.username,
                    'user_avatar': getattr(self.user, 'avatar_url', None),
                }
            )

    async def disconnect(self, close_code):
        if hasattr(self, 'room_group'):
            # Notify others of leave
            await self.channel_layer.group_send(
                self.room_group,
                {
                    'type': 'user_left',
                    'user_id': str(self.user.id),
                }
            )
        await super().disconnect(close_code)

    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data.get('action')

        if action == 'cursor':
            await self.channel_layer.group_send(
                self.room_group,
                {
                    'type': 'cursor_update',
                    'user_id': str(self.user.id),
                    'user_name': self.user.get_full_name() or self.user.username,
                    'position': data.get('position'),
                    'selection': data.get('selection'),
                }
            )

        elif action == 'activity':
            await self.channel_layer.group_send(
                self.room_group,
                {
                    'type': 'user_activity',
                    'user_id': str(self.user.id),
                    'activity': data.get('activity'),
                }
            )

    # Event handlers
    async def user_joined(self, event):
        if event['user_id'] != str(self.user.id):
            await self.send_json({
                'type': 'presence.joined',
                'user_id': event['user_id'],
                'user_name': event['user_name'],
                'user_avatar': event.get('user_avatar'),
            })

    async def user_left(self, event):
        if event['user_id'] != str(self.user.id):
            await self.send_json({
                'type': 'presence.left',
                'user_id': event['user_id'],
            })

    async def cursor_update(self, event):
        if event['user_id'] != str(self.user.id):
            await self.send_json({
                'type': 'presence.cursor',
                'user_id': event['user_id'],
                'user_name': event['user_name'],
                'position': event['position'],
                'selection': event.get('selection'),
            })

    async def user_activity(self, event):
        if event['user_id'] != str(self.user.id):
            await self.send_json({
                'type': 'presence.activity',
                'user_id': event['user_id'],
                'activity': event['activity'],
            })