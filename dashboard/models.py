"""
Models for Dashboard and 3D Visualization.
"""
from django.db import models
from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from teams.models import User
from projects.models import Project


class ThreeDScene(models.Model):
    """
    3D Scene configurations for projects and dashboards.
    """
    SCENE_TYPES = [
        ('project_overview', 'Project Overview'),
        ('task_network', 'Task Dependency Network'),
        ('timeline_3d', '3D Timeline'),
        ('resource_allocation', 'Resource Allocation'),
        ('progress_landscape', 'Progress Landscape'),
        ('team_collaboration', 'Team Collaboration'),
        ('custom', 'Custom Scene'),
    ]
    
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    scene_type = models.CharField(max_length=30, choices=SCENE_TYPES)
    
    # Ownership
    owner = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='owned_3d_scenes'
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='scenes_3d'
    )
    
    # Three.js Configuration
    scene_config = models.JSONField(default=dict, blank=True, help_text="Three.js scene configuration")
    camera_config = models.JSONField(default=dict, blank=True)
    renderer_config = models.JSONField(default=dict, blank=True)
    
    # Objects in scene
    objects_config = models.JSONField(default=list, blank=True, help_text="Array of 3D object configurations")
    
    # Animation
    animation_config = models.JSONField(default=dict, blank=True)
    auto_rotate = models.BooleanField(default=False)
    rotation_speed = models.FloatField(default=0.001)
    
    # Interaction
    enable_controls = models.BooleanField(default=True)
    enable_selection = models.BooleanField(default=True)
    enable_hover = models.BooleanField(default=True)
    
    # Performance
    max_objects = models.PositiveIntegerField(default=1000)
    lod_enabled = models.BooleanField(default=True)
    frustum_culling = models.BooleanField(default=True)
    
    # Sharing
    is_public = models.BooleanField(default=False)
    is_template = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'threed_scenes'
        verbose_name = _('3D Scene')
        verbose_name_plural = _('3D Scenes')
        ordering = ['-updated_at']
    
    def __str__(self):
        return f"{self.name} ({self.get_scene_type_display()})"
    
    def get_default_camera_config(self):
        return {
            'fov': 60,
            'near': 0.1,
            'far': 10000,
            'position': {'x': 0, 'y': 100, 'z': 200},
            'target': {'x': 0, 'y': 0, 'z': 0}
        }
    
    def get_default_renderer_config(self):
        return {
            'antialias': True,
            'alpha': True,
            'shadowMap': {'enabled': True, 'type': 'PCFSoftShadowMap'},
            'toneMapping': 'ACESFilmicToneMapping',
            'toneMappingExposure': 1.0
        }


class ThreeDObject(models.Model):
    """
    Reusable 3D object definitions.
    """
    OBJECT_TYPES = [
        ('box', 'Box/Cube'),
        ('sphere', 'Sphere'),
        ('cylinder', 'Cylinder'),
        ('cone', 'Cone'),
        ('torus', 'Torus'),
        ('plane', 'Plane'),
        ('text', 'Text'),
        ('line', 'Line'),
        ('points', 'Points/Particles'),
        ('mesh', 'Custom Mesh'),
        ('gltf', 'GLTF Model'),
        ('group', 'Group'),
    ]
    
    MATERIAL_TYPES = [
        ('basic', 'MeshBasicMaterial'),
        ('standard', 'MeshStandardMaterial'),
        ('physical', 'MeshPhysicalMaterial'),
        ('phong', 'MeshPhongMaterial'),
        ('lambert', 'MeshLambertMaterial'),
        ('toon', 'MeshToonMaterial'),
        ('normal', 'MeshNormalMaterial'),
        ('depth', 'MeshDepthMaterial'),
    ]
    
    name = models.CharField(max_length=200)
    object_type = models.CharField(max_length=20, choices=OBJECT_TYPES)
    
    # Geometry
    geometry_config = models.JSONField(default=dict, blank=True)
    
    # Material
    material_type = models.CharField(max_length=20, choices=MATERIAL_TYPES, default='standard')
    material_config = models.JSONField(default=dict, blank=True)
    
    # Transform
    position = models.JSONField(default=dict, blank=True)  # {x, y, z}
    rotation = models.JSONField(default=dict, blank=True)  # {x, y, z} in radians
    scale = models.JSONField(default=dict, blank=True)     # {x, y, z}
    
    # Animation
    animation_config = models.JSONField(default=dict, blank=True)
    
    # Interaction
    is_clickable = models.BooleanField(default=False)
    click_action = models.JSONField(default=dict, blank=True)
    hover_config = models.JSONField(default=dict, blank=True)
    
    # Data binding
    data_field = models.CharField(max_length=100, blank=True, help_text="Data field to bind")
    data_mapping = models.JSONField(default=dict, blank=True, help_text="Map data values to visual properties")
    
    # Metadata
    tags = models.JSONField(default=list, blank=True)
    is_template = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'threed_objects'
        verbose_name = _('3D Object')
        verbose_name_plural = _('3D Objects')
        ordering = ['name']
    
    def __str__(self):
        return f"{self.name} ({self.get_object_type_display()})"
    
    def get_default_geometry_config(self):
        configs = {
            'box': {'width': 10, 'height': 10, 'depth': 10},
            'sphere': {'radius': 5, 'widthSegments': 32, 'heightSegments': 32},
            'cylinder': {'radiusTop': 5, 'radiusBottom': 5, 'height': 20, 'radialSegments': 32},
            'cone': {'radius': 5, 'height': 20, 'radialSegments': 32},
            'torus': {'radius': 10, 'tube': 3, 'radialSegments': 32, 'tubularSegments': 32},
            'plane': {'width': 10, 'height': 10, 'widthSegments': 1, 'heightSegments': 1},
        }
        return configs.get(self.object_type, {})


class ThreeDDataSource(models.Model):
    """
    Data sources for 3D visualizations.
    """
    SOURCE_TYPES = [
        ('queryset', 'Django QuerySet'),
        ('api', 'REST API'),
        ('websocket', 'WebSocket'),
        ('static', 'Static JSON'),
        ('computed', 'Computed/Derived'),
    ]
    
    name = models.CharField(max_length=200)
    source_type = models.CharField(max_length=20, choices=SOURCE_TYPES)
    
    # QuerySet source
    model_path = models.CharField(max_length=100, blank=True, help_text="e.g., 'projects.Project'")
    queryset_filters = models.JSONField(default=dict, blank=True)
    queryset_annotations = models.JSONField(default=dict, blank=True)
    queryset_order_by = models.JSONField(default=list, blank=True)
    
    # API source
    api_url = models.URLField(blank=True)
    api_method = models.CharField(max_length=10, default='GET')
    api_headers = models.JSONField(default=dict, blank=True)
    api_params = models.JSONField(default=dict, blank=True)
    
    # Transformation
    transform_script = models.TextField(blank=True, help_text="JavaScript to transform data")
    output_format = models.CharField(
        max_length=20,
        choices=[
            ('array', 'Array of Objects'),
            ('geojson', 'GeoJSON'),
            ('graph', 'Nodes & Edges'),
            ('timeseries', 'Time Series'),
            ('hierarchical', 'Hierarchical'),
        ],
        default='array'
    )
    
    # Caching
    cache_enabled = models.BooleanField(default=True)
    cache_ttl = models.PositiveIntegerField(default=300, help_text="Cache TTL in seconds")
    
    # Real-time
    realtime_enabled = models.BooleanField(default=False)
    websocket_channel = models.CharField(max_length=200, blank=True)
    
    is_active = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'threed_data_sources'
        verbose_name = _('3D Data Source')
        verbose_name_plural = _('3D Data Sources')
        ordering = ['name']
    
    def __str__(self):
        return f"{self.name} ({self.get_source_type_display()})"


class ThreeDViewState(models.Model):
    """
    Saved 3D view states (camera position, filters, etc.).
    """
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='threed_view_states'
    )
    scene = models.ForeignKey(
        ThreeDScene,
        on_delete=models.CASCADE,
        related_name='view_states'
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    
    # Camera state
    camera_position = models.JSONField(default=dict)
    camera_target = models.JSONField(default=dict)
    camera_zoom = models.FloatField(default=1.0)
    
    # Filters
    active_filters = models.JSONField(default=dict, blank=True)
    visible_layers = models.JSONField(default=list, blank=True)
    
    # Selection
    selected_objects = models.JSONField(default=list, blank=True)
    
    is_default = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'threed_view_states'
        verbose_name = _('3D View State')
        verbose_name_plural = _('3D View States')
        ordering = ['-is_default', '-updated_at']
        unique_together = ['user', 'scene', 'is_default']
    
    def __str__(self):
        return f"{self.user} - {self.scene} - {self.name}"


class ThreeDExport(models.Model):
    """
    3D scene exports (images, videos, 3D models).
    """
    EXPORT_TYPES = [
        ('png', 'PNG Image'),
        ('jpg', 'JPEG Image'),
        ('webp', 'WebP Image'),
        ('gif', 'Animated GIF'),
        ('mp4', 'MP4 Video'),
        ('webm', 'WebM Video'),
        ('gltf', 'GLTF Model'),
        ('obj', 'OBJ Model'),
        ('stl', 'STL Model'),
        ('json', 'Scene JSON'),
    ]
    
    scene = models.ForeignKey(
        ThreeDScene,
        on_delete=models.CASCADE,
        related_name='exports'
    )
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='threed_exports'
    )
    
    export_type = models.CharField(max_length=10, choices=EXPORT_TYPES)
    file = models.FileField(upload_to='3d_exports/%Y/%m/')
    file_size = models.PositiveIntegerField()
    
    # Export settings
    width = models.PositiveIntegerField(default=1920)
    height = models.PositiveIntegerField(default=1080)
    quality = models.PositiveIntegerField(default=90)
    duration = models.FloatField(null=True, blank=True, help_text="For video exports (seconds)")
    fps = models.PositiveIntegerField(default=30, help_text="For video exports")
    
    # Status
    status = models.CharField(
        max_length=20,
        choices=[
            ('pending', 'Pending'),
            ('processing', 'Processing'),
            ('completed', 'Completed'),
            ('failed', 'Failed'),
        ],
        default='pending'
    )
    error_message = models.TextField(blank=True)
    
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'threed_exports'
        verbose_name = _('3D Export')
        verbose_name_plural = _('3D Exports')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.scene} - {self.get_export_type_display()}"