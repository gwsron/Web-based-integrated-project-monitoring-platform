"""
WebSocket consumers for real-time updates.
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
            await self.close()
            return
        
        # Add to user-specific group
        self.user_group = f"user_{self.user.id}"
        await self.channel_layer.group_add(self.user_group, self.channel_name)
        
        await self.accept()
        
        # Send connection confirmation
        await self.send(text_data=json.dumps({
            'type': 'connection_established',
            'message': 'Connected to real-time updates'
        }))
    
    async def disconnect(self, close_code):
        if hasattr(self, 'user_group'):
            await self.channel_layer.group_discard(self.user_group, self.channel_name)
        await super().disconnect(close_code)
    
    async def send_notification(self, event):
        """Send notification to client."""
        await self.send(text_data=json.dumps({
            'type': 'notification',
            'data': event['data']
        }))
    
    async def send_update(self, event):
        """Send generic update to client."""
        await self.send(text_data=json.dumps({
            'type': 'update',
            'data': event['data']
        }))


class DashboardConsumer(BaseConsumer):
    """Consumer for main dashboard real-time updates."""
    
    async def connect(self):
        await super().connect()
        
        # Join global dashboard group
        self.dashboard_group = "dashboard_global"
        await self.channel_layer.group_add(self.dashboard_group, self.channel_name)
        
        # Join user's projects groups
        project_ids = await self.get_user_project_ids()
        for pid in project_ids:
            group = f"project_dashboard_{pid}"
            await self.channel_layer.group_add(group, self.channel_name)
    
    async def disconnect(self, close_code):
        if hasattr(self, 'dashboard_group'):
            await self.channel_layer.group_discard(self.dashboard_group, self.channel_name)
        
        project_ids = await self.get_user_project_ids()
        for pid in project_ids:
            group = f"project_dashboard_{pid}"
            await self.channel_layer.group_discard(group, self.channel_name)
        
        await super().disconnect(close_code)
    
    @database_sync_to_async
    def get_user_project_ids(self):
        from projects.models import Project
        return list(Project.objects.filter(
            members__user=self.user,
            members__is_active=True
        ).values_list('id', flat=True))
    
    async def receive(self, text_data):
        data = json.loads(text_data)
        message_type = data.get('type')
        
        if message_type == 'subscribe_project':
            project_id = data.get('project_id')
            if project_id:
                group = f"project_dashboard_{project_id}"
                await self.channel_layer.group_add(group, self.channel_name)
                await self.send(text_data=json.dumps({
                    'type': 'subscribed',
                    'project_id': project_id
                }))
        
        elif message_type == 'unsubscribe_project':
            project_id = data.get('project_id')
            if project_id:
                group = f"project_dashboard_{project_id}"
                await self.channel_layer.group_discard(group, self.channel_name)
        
        elif message_type == 'get_stats':
            # Request current stats
            await self.send_current_stats()
    
    async def send_current_stats(self):
        """Send current dashboard statistics."""
        stats = await self.get_dashboard_stats()
        await self.send(text_data=json.dumps({
            'type': 'dashboard_stats',
            'data': stats
        }))
    
    @database_sync_to_async
    def get_dashboard_stats(self):
        from projects.models import Project
        from tasks.models import Task
        from teams.models import User
        
        user_projects = Project.objects.filter(
            members__user=self.user,
            members__is_active=True,
            is_active=True
        )
        
        return {
            'total_projects': user_projects.count(),
            'active_projects': user_projects.filter(status='active').count(),
            'total_tasks': Task.objects.filter(project__in=user_projects).count(),
            'completed_tasks': Task.objects.filter(
                project__in=user_projects, status='done'
            ).count(),
            'overdue_tasks': Task.objects.filter(
                project__in=user_projects,
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=timezone.now().date()
            ).count(),
            'team_members': User.objects.filter(
                memberships__team__projects__in=user_projects
            ).distinct().count(),
        }
    
    # Group message handlers
    async def dashboard_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'dashboard_update',
            'data': event['data']
        }))
    
    async def project_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'project_update',
            'data': event['data']
        }))
    
    async def task_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'task_update',
            'data': event['data']
        }))
    
    async def notification_new(self, event):
        await self.send(text_data=json.dumps({
            'type': 'notification_new',
            'data': event['data']
        }))


class ProjectDashboardConsumer(BaseConsumer):
    """Consumer for project-specific 3D dashboard."""
    
    async def connect(self):
        await super().connect()
        
        self.project_id = self.scope['url_route']['kwargs']['project_id']
        self.project_group = f"project_3d_{self.project_id}"
        
        # Check permission
        has_access = await self.check_project_access()
        if not has_access:
            await self.close()
            return
        
        await self.channel_layer.group_add(self.project_group, self.channel_name)
    
    async def disconnect(self, close_code):
        if hasattr(self, 'project_group'):
            await self.channel_layer.group_discard(self.project_group, self.channel_name)
        await super().disconnect(close_code)
    
    @database_sync_to_async
    def check_project_access(self):
        from projects.models import Project
        return Project.objects.filter(
            id=self.project_id,
            members__user=self.user,
            members__is_active=True
        ).exists()
    
    async def receive(self, text_data):
        data = json.loads(text_data)
        message_type = data.get('type')
        
        if message_type == 'camera_update':
            # Broadcast camera position to other viewers
            await self.channel_layer.group_send(
                self.project_group,
                {
                    'type': 'camera_update',
                    'data': data['data'],
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'object_select':
            # Broadcast object selection
            await self.channel_layer.group_send(
                self.project_group,
                {
                    'type': 'object_select',
                    'data': data['data'],
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'filter_change':
            # Broadcast filter changes
            await self.channel_layer.group_send(
                self.project_group,
                {
                    'type': 'filter_change',
                    'data': data['data'],
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'request_data':
            # Request 3D data update
            await self.send_3d_data()
    
    async def send_3d_data(self):
        """Send current 3D visualization data."""
        data = await self.get_3d_data()
        await self.send(text_data=json.dumps({
            'type': '3d_data',
            'data': data
        }))
    
    @database_sync_to_async
    def get_3d_data(self):
        from projects.models import Project
        from tasks.models import Task
        from dashboard.models import ThreeDDataSource
        import json
        
        project = Project.objects.get(id=self.project_id)
        
        # Get tasks for 3D visualization
        tasks = Task.objects.filter(project=project).select_related(
            'assignee', 'milestone', 'column'
        ).prefetch_related('tags')
        
        # Format for 3D visualization
        task_data = []
        for task in tasks:
            task_data.append({
                'id': task.id,
                'key': task.task_key,
                'title': task.title,
                'status': task.status,
                'priority': task.priority,
                'assignee': task.assignee.get_full_name() if task.assignee else None,
                'assignee_color': task.assignee.avatar.url if task.assignee and task.assignee.avatar else None,
                'due_date': task.due_date.isoformat() if task.due_date else None,
                'progress': task.progress,
                'position_3d': task.position_3d,
                'color_3d': task.color_3d,
                'milestone': task.milestone.name if task.milestone else None,
                'column': task.column.name if task.column else None,
            })
        
        # Get milestones
        milestones = []
        for ms in project.milestones.all():
            milestones.append({
                'id': ms.id,
                'name': ms.name,
                'due_date': ms.due_date.isoformat() if ms.due_date else None,
                'is_completed': ms.is_completed,
                'progress': ms.progress_percentage,
                'position_3d': ms.position_3d,
                'color': ms.color,
            })
        
        return {
            'project': {
                'id': project.id,
                'name': project.name,
                'key': project.key,
                'progress': project.progress_percentage,
                'primary_color': project.primary_color,
                'secondary_color': project.secondary_color,
            },
            'tasks': task_data,
            'milestones': milestones,
            'timestamp': timezone.now().isoformat(),
        }
    
    # Group message handlers
    async def camera_update(self, event):
        if event['sender'] != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'camera_update',
                'data': event['data']
            }))
    
    async def object_select(self, event):
        if event['sender'] != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'object_select',
                'data': event['data']
            }))
    
    async def filter_change(self, event):
        if event['sender'] != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'filter_change',
                'data': event['data']
            }))
    
    async def task_update_3d(self, event):
        await self.send(text_data=json.dumps({
            'type': 'task_update_3d',
            'data': event['data']
        }))
    
    async def milestone_update_3d(self, event):
        await self.send(text_data=json.dumps({
            'type': 'milestone_update_3d',
            'data': event['data']
        }))