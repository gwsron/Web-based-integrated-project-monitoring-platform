"""
WebSocket consumers for Tasks app.
"""
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.utils import timezone


class TaskConsumer(AsyncWebsocketConsumer):
    """Consumer for task real-time updates within a project."""
    
    async def connect(self):
        self.user = self.scope['user']
        if not self.user.is_authenticated:
            await self.close()
            return
        
        self.project_id = self.scope['url_route']['kwargs']['project_id']
        self.project_group = f"project_tasks_{self.project_id}"
        
        # Check permission
        has_access = await self.check_project_access()
        if not has_access:
            await self.close()
            return
        
        await self.channel_layer.group_add(self.project_group, self.channel_name)
        await self.accept()
    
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
    
    async def receive(self, text_data):
        data = json.loads(text_data)
        message_type = data.get('type')
        
        if message_type == 'task_move':
            # Task moved in Kanban board
            await self.channel_layer.group_send(
                self.project_group,
                {
                    'type': 'task_moved',
                    'data': data['data'],
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'task_update':
            # Task field updated
            await self.channel_layer.group_send(
                self.project_group,
                {
                    'type': 'task_updated',
                    'data': data['data'],
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'comment_add':
            # New comment added
            await self.channel_layer.group_send(
                self.project_group,
                {
                    'type': 'comment_added',
                    'data': data['data'],
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'time_log':
            # Time entry logged
            await self.channel_layer.group_send(
                self.project_group,
                {
                    'type': 'time_logged',
                    'data': data['data'],
                    'sender': self.user.id
                }
            )
    
    # Group message handlers
    async def task_created(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'task_created',
                'data': event['data']
            }))
    
    async def task_updated(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'task_updated',
                'data': event['data']
            }))
    
    async def task_moved(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'task_moved',
                'data': event['data']
            }))
    
    async def task_deleted(self, event):
        await self.send(text_data=json.dumps({
            'type': 'task_deleted',
            'data': event['data']
        }))
    
    async def comment_added(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'comment_added',
                'data': event['data']
            }))
    
    async def comment_updated(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'comment_updated',
                'data': event['data']
            }))
    
    async def time_logged(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'time_logged',
                'data': event['data']
            }))
    
    async def subtask_updated(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'subtask_updated',
                'data': event['data']
            }))


class KanbanBoardConsumer(AsyncWebsocketConsumer):
    """Consumer for Kanban board real-time collaboration."""
    
    async def connect(self):
        self.user = self.scope['user']
        if not self.user.is_authenticated:
            await self.close()
            return
        
        self.board_id = self.scope['url_route']['kwargs']['board_id']
        self.board_group = f"kanban_board_{self.board_id}"
        
        # Check permission
        has_access = await self.check_board_access()
        if not has_access:
            await self.close()
            return
        
        await self.channel_layer.group_add(self.board_group, self.channel_name)
        await self.accept()
        
        # Notify others of presence
        await self.channel_layer.group_send(
            self.board_group,
            {
                'type': 'user_joined',
                'data': {
                    'user_id': self.user.id,
                    'name': self.user.get_full_name() or self.user.username,
                    'avatar': self.user.avatar.url if self.user.avatar else None,
                    'color': self.get_user_color(),
                },
                'sender': self.user.id
            }
        )
    
    async def disconnect(self, close_code):
        if hasattr(self, 'board_group'):
            # Notify others of departure
            await self.channel_layer.group_send(
                self.board_group,
                {
                    'type': 'user_left',
                    'data': {'user_id': self.user.id},
                    'sender': self.user.id
                }
            )
            await self.channel_layer.group_discard(self.board_group, self.channel_name)
    
    @database_sync_to_async
    def check_board_access(self):
        from tasks.models import KanbanBoard
        return KanbanBoard.objects.filter(
            id=self.board_id,
            project__members__user=self.user,
            project__members__is_active=True
        ).exists()
    
    def get_user_color(self):
        """Generate consistent color for user."""
        colors = [
            '#3b82f6', '#ef4444', '#10b981', '#f59e0b', '#8b5cf6',
            '#ec4899', '#06b6d4', '#84cc16', '#f97316', '#6366f1'
        ]
        return colors[self.user.id % len(colors)]
    
    async def receive(self, text_data):
        data = json.loads(text_data)
        message_type = data.get('type')
        
        if message_type == 'drag_start':
            await self.channel_layer.group_send(
                self.board_group,
                {
                    'type': 'drag_start',
                    'data': {
                        'task_id': data['data']['task_id'],
                        'user_id': self.user.id,
                        'user_name': self.user.get_full_name() or self.user.username,
                    },
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'drag_end':
            await self.channel_layer.group_send(
                self.board_group,
                {
                    'type': 'drag_end',
                    'data': {
                        'task_id': data['data']['task_id'],
                        'user_id': self.user.id,
                        'column_id': data['data'].get('column_id'),
                        'position': data['data'].get('position'),
                    },
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'column_collapse':
            await self.channel_layer.group_send(
                self.board_group,
                {
                    'type': 'column_collapse',
                    'data': {
                        'column_id': data['data']['column_id'],
                        'collapsed': data['data']['collapsed'],
                        'user_id': self.user.id,
                    },
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'filter_change':
            await self.channel_layer.group_send(
                self.board_group,
                {
                    'type': 'filter_change',
                    'data': {
                        'filters': data['data']['filters'],
                        'user_id': self.user.id,
                    },
                    'sender': self.user.id
                }
            )
        
        elif message_type == 'cursor_position':
            # Throttle cursor updates
            await self.channel_layer.group_send(
                self.board_group,
                {
                    'type': 'cursor_position',
                    'data': {
                        'user_id': self.user.id,
                        'user_name': self.user.get_full_name() or self.user.username,
                        'x': data['data']['x'],
                        'y': data['data']['y'],
                        'color': self.get_user_color(),
                    },
                    'sender': self.user.id
                }
            )
    
    # Group message handlers
    async def user_joined(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'user_joined',
                'data': event['data']
            }))
    
    async def user_left(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'user_left',
                'data': event['data']
            }))
    
    async def drag_start(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'drag_start',
                'data': event['data']
            }))
    
    async def drag_end(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'drag_end',
                'data': event['data']
            }))
    
    async def column_collapse(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'column_collapse',
                'data': event['data']
            }))
    
    async def filter_change(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'filter_change',
                'data': event['data']
            }))
    
    async def cursor_position(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'cursor_position',
                'data': event['data']
            }))
    
    async def task_created(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'task_created',
                'data': event['data']
            }))
    
    async def task_updated(self, event):
        if event.get('sender') != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'task_updated',
                'data': event['data']
            }))
    
    async def task_deleted(self, event):
        await self.send(text_data=json.dumps({
            'type': 'task_deleted',
            'data': event['data']
        }))