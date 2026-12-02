"""
WebSocket consumers for Projects app.
"""
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.utils import timezone


class ProjectConsumer(AsyncWebsocketConsumer):
    """Consumer for project real-time updates."""
    
    async def connect(self):
        self.user = self.scope['user']
        if not self.user.is_authenticated:
            await self.close()
            return
        
        self.project_id = self.scope['url_route']['kwargs']['project_id']
        self.project_group = f"project_{self.project_id}"
        
        # Check permission
        has_access = await self.check_project_access()
        if not has_access:
            await self.close()
            return
        
        await self.channel_layer.group_add(self.project_group, self.channel_name)
        await self.accept()
        
        # Send initial project data
        await self.send_project_data()
    
    async def disconnect(self, close_code):
        if hasattr(self, 'project_group'):
            await self.channel_layer.group_discard(self.project_group, self.channel_name)
    
    @database_sync_to_async
    def check_project_access(self):
        from projects.models import Project
        return Project.objects.filter(
            id=self.project_id,
            members__user=self.user,
            members__is_active=True
        ).exists()
    
    @database_sync_to_async
    def get_project_data(self):
        from projects.models import Project
        project = Project.objects.select_related('owner').prefetch_related(
            'members__user', 'milestones', 'tags'
        ).get(id=self.project_id)
        
        return {
            'id': project.id,
            'name': project.name,
            'key': project.key,
            'description': project.description,
            'status': project.status,
            'progress': project.progress_percentage,
            'start_date': project.start_date.isoformat() if project.start_date else None,
            'end_date': project.end_date.isoformat() if project.end_date else None,
            'is_overdue': project.is_overdue,
            'days_remaining': project.days_remaining,
            'owner': {
                'id': project.owner.id,
                'name': project.owner.get_full_name() or project.owner.username,
                'avatar': project.owner.avatar.url if project.owner.avatar else None,
            },
            'members_count': project.members.filter(is_active=True).count(),
            'milestones': [
                {
                    'id': m.id,
                    'name': m.name,
                    'due_date': m.due_date.isoformat() if m.due_date else None,
                    'is_completed': m.is_completed,
                    'progress': m.progress_percentage,
                }
                for m in project.milestones.all()
            ],
        }
    
    async def send_project_data(self):
        data = await self.get_project_data()
        await self.send(text_data=json.dumps({
            'type': 'project_data',
            'data': data
        }))
    
    async def receive(self, text_data):
        data = json.loads(text_data)
        message_type = data.get('type')
        
        if message_type == 'activity_ping':
            # Heartbeat for activity tracking
            await self.send(text_data=json.dumps({
                'type': 'pong',
                'timestamp': timezone.now().isoformat()
            }))
    
    # Group message handlers
    async def project_updated(self, event):
        await self.send(text_data=json.dumps({
            'type': 'project_updated',
            'data': event['data']
        }))
    
    async def member_added(self, event):
        await self.send(text_data=json.dumps({
            'type': 'member_added',
            'data': event['data']
        }))
    
    async def member_removed(self, event):
        await self.send(text_data=json.dumps({
            'type': 'member_removed',
            'data': event['data']
        }))
    
    async def milestone_updated(self, event):
        await self.send(text_data=json.dumps({
            'type': 'milestone_updated',
            'data': event['data']
        }))
    
    async def file_uploaded(self, event):
        await self.send(text_data=json.dumps({
            'type': 'file_uploaded',
            'data': event['data']
        }))
    
    async def activity_new(self, event):
        await self.send(text_data=json.dumps({
            'type': 'activity_new',
            'data': event['data']
        }))