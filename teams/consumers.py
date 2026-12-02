"""
WebSocket consumers for Teams app (notifications).
"""
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async


class NotificationConsumer(AsyncWebsocketConsumer):
    """Consumer for real-time notifications."""
    
    async def connect(self):
        self.user = self.scope['user']
        if not self.user.is_authenticated:
            await self.close()
            return
        
        self.notification_group = f"notifications_{self.user.id}"
        
        await self.channel_layer.group_add(self.notification_group, self.channel_name)
        await self.accept()
        
        # Send unread count
        unread_count = await self.get_unread_count()
        await self.send(text_data=json.dumps({
            'type': 'unread_count',
            'count': unread_count
        }))
    
    async def disconnect(self, close_code):
        if hasattr(self, 'notification_group'):
            await self.channel_layer.group_discard(self.notification_group, self.channel_name)
    
    @database_sync_to_async
    def get_unread_count(self):
        from teams.models import Notification
        return Notification.objects.filter(
            recipient=self.user,
            is_read=False
        ).count()
    
    async def receive(self, text_data):
        data = json.loads(text_data)
        message_type = data.get('type')
        
        if message_type == 'mark_read':
            notification_id = data.get('notification_id')
            if notification_id:
                await self.mark_notification_read(notification_id)
        
        elif message_type == 'mark_all_read':
            await self.mark_all_read()
        
        elif message_type == 'get_notifications':
            await self.send_notifications()
    
    @database_sync_to_async
    def mark_notification_read(self, notification_id):
        from teams.models import Notification
        from django.utils import timezone
        Notification.objects.filter(
            id=notification_id,
            recipient=self.user
        ).update(is_read=True, read_at=timezone.now())
    
    @database_sync_to_async
    def mark_all_read(self):
        from teams.models import Notification
        from django.utils import timezone
        Notification.objects.filter(
            recipient=self.user,
            is_read=False
        ).update(is_read=True, read_at=timezone.now())
    
    @database_sync_to_async
    def get_notifications(self, limit=50):
        from teams.models import Notification
        notifications = Notification.objects.filter(
            recipient=self.user
        ).select_related('sender', 'related_project', 'related_task', 'related_team')[:limit]
        
        return [
            {
                'id': n.id,
                'type': n.notification_type,
                'title': n.title,
                'message': n.message,
                'sender': {
                    'id': n.sender.id,
                    'name': n.sender.get_full_name() or n.sender.username,
                    'avatar': n.sender.avatar.url if n.sender.avatar else None,
                } if n.sender else None,
                'action_url': n.action_url,
                'action_text': n.action_text,
                'is_read': n.is_read,
                'created_at': n.created_at.isoformat(),
                'related_project': {
                    'id': n.related_project.id,
                    'name': n.related_project.name,
                    'key': n.related_project.key,
                } if n.related_project else None,
                'related_task': {
                    'id': n.related_task.id,
                    'key': n.related_task.task_key,
                    'title': n.related_task.title,
                } if n.related_task else None,
                'related_team': {
                    'id': n.related_team.id,
                    'name': n.related_team.name,
                } if n.related_team else None,
            }
            for n in notifications
        ]
    
    async def send_notifications(self):
        notifications = await self.get_notifications()
        await self.send(text_data=json.dumps({
            'type': 'notifications_list',
            'data': notifications
        }))
    
    # Group message handlers
    async def notification_new(self, event):
        await self.send(text_data=json.dumps({
            'type': 'notification_new',
            'data': event['data']
        }))
        # Update unread count
        unread_count = await self.get_unread_count()
        await self.send(text_data=json.dumps({
            'type': 'unread_count',
            'count': unread_count
        }))
    
    async def notification_read(self, event):
        await self.send(text_data=json.dumps({
            'type': 'notification_read',
            'data': event['data']
        }))


class TeamConsumer(AsyncWebsocketConsumer):
    """Consumer for team real-time updates."""
    
    async def connect(self):
        self.user = self.scope['user']
        if not self.user.is_authenticated:
            await self.close()
            return
        
        self.team_id = self.scope['url_route']['kwargs']['team_id']
        self.team_group = f"team_{self.team_id}"
        
        # Check permission
        has_access = await self.check_team_access()
        if not has_access:
            await self.close()
            return
        
        await self.channel_layer.group_add(self.team_group, self.channel_name)
        await self.accept()
    
    async def disconnect(self, close_code):
        if hasattr(self, 'team_group'):
            await self.channel_layer.group_discard(self.team_group, self.channel_name)
    
    @database_sync_to_async
    def check_team_access(self):
        from teams.models import Membership
        return Membership.objects.filter(
            team_id=self.team_id,
            user=self.user,
            is_active=True
        ).exists()
    
    async def receive(self, text_data):
        data = json.loads(text_data)
        message_type = data.get('type')
        
        if message_type == 'presence_update':
            # Update user presence
            await self.channel_layer.group_send(
                self.team_group,
                {
                    'type': 'presence_update',
                    'data': {
                        'user_id': self.user.id,
                        'status': data['data']['status'],  # online, away, busy, offline
                        'message': data['data'].get('message', ''),
                    },
                    'sender': self.user.id
                }
            )
    
    # Group message handlers
    async def presence_update(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'presence_update',
                'data': event['data']
            }))
    
    async def member_added(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'member_added',
                'data': event['data']
            }))
    
    async def member_removed(self, event):
        await self.send(text_data=json.dumps({
            'type': 'member_removed',
            'data': event['data']
        }))
    
    async def member_role_changed(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'member_role_changed',
                'data': event['data']
            }))
    
    async def team_updated(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'team_updated',
                'data': event['data']
            }))
    
    async def project_created(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'project_created',
                'data': event['data']
            }))