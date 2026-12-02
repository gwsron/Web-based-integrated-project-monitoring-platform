"""
Signals for Dashboard app.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver
from dashboard.models import ThreeDScene, ThreeDObject


@receiver(post_save, sender=ThreeDScene)
def threed_scene_post_save(sender, instance, created, **kwargs):
    """Handle 3D scene creation/update."""
    if created:
        # Initialize default objects for scene type
        if instance.scene_type == 'project_overview' and instance.project:
            create_project_overview_scene(instance)
        elif instance.scene_type == 'task_network' and instance.project:
            create_task_network_scene(instance)


def create_project_overview_scene(scene):
    """Create default objects for project overview scene."""
    from projects.models import Task, Milestone
    
    if not scene.project:
        return
    
    # This would be populated when the scene is rendered
    # For now, just set up the basic structure
    scene.objects_config = [
        {
            'type': 'project_centerpiece',
            'position': [0, 10, 0],
            'data_field': 'project',
        },
        {
            'type': 'task_columns',
            'position': [-300, 0, 0],
            'data_field': 'tasks_by_status',
        },
        {
            'type': 'milestones',
            'position': [0, 0, 200],
            'data_field': 'milestones',
        }
    ]
    scene.save(update_fields=['objects_config'])


def create_task_network_scene(scene):
    """Create default objects for task dependency network scene."""
    from tasks.models import TaskDependency
    
    if not scene.project:
        return
    
    scene.objects_config = [
        {
            'type': 'network_graph',
            'position': [0, 0, 0],
            'data_field': 'task_dependencies',
            'config': {
                'node_size_field': 'priority',
                'edge_color_field': 'dependency_type',
            }
        }
    ]
    scene.save(update_fields=['objects_config'])