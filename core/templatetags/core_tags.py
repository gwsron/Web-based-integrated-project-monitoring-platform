"""
Custom template tags for Project Monitoring Platform.
"""
import json
from django import template
from django.utils.safestring import mark_safe
from django.utils.html import format_html
from django.templatetags.static import static
from django.urls import reverse, NoReverseMatch

register = template.Library()


@register.simple_tag(takes_context=True)
def active_url(context, url_name, *args, **kwargs):
    """Return 'active' if current URL matches."""
    request = context['request']
    try:
        url = reverse(url_name, args=args, kwargs=kwargs)
        if request.path == url or request.path.startswith(url.rstrip('/') + '/'):
            return 'active'
    except NoReverseMatch:
        pass
    return ''


@register.simple_tag(takes_context=True)
def breadcrumb(context, label, url_name=None, *args, **kwargs):
    """Generate breadcrumb item."""
    request = context['request']
    url = None
    if url_name:
        try:
            url = reverse(url_name, args=args, kwargs=kwargs)
        except NoReverseMatch:
            pass

    active = False
    if url and request.path == url:
        active = True

    return format_html(
        '<li class="breadcrumb-item{}"><a href="{}">{}</a></li>',
        ' active' if active else '',
        url or '#',
        label
    )


@register.inclusion_tag('core/partials/icon.html')
def icon(name, size='md', css_class=''):
    """Render an SVG icon."""
    sizes = {
        'xs': 'w-3 h-3',
        'sm': 'w-4 h-4',
        'md': 'w-5 h-5',
        'lg': 'w-6 h-6',
        'xl': 'w-8 h-8',
    }
    return {
        'name': name,
        'size_class': sizes.get(size, 'w-5 h-5'),
        'css_class': css_class,
    }


@register.inclusion_tag('core/partials/badge.html')
def badge(label, variant='default', icon=None):
    """Render a badge."""
    variants = {
        'default': 'bg-gray-100 text-gray-800',
        'primary': 'bg-primary-100 text-primary-800',
        'success': 'bg-green-100 text-green-800',
        'warning': 'bg-yellow-100 text-yellow-800',
        'danger': 'bg-red-100 text-red-800',
        'info': 'bg-blue-100 text-blue-800',
        'outline': 'border border-gray-300 text-gray-700',
    }
    return {
        'label': label,
        'variant_class': variants.get(variant, variants['default']),
        'icon': icon,
    }


@register.inclusion_tag('core/partials/avatar.html')
def avatar(user, size='md', show_name=False):
    """Render user avatar."""
    sizes = {
        'xs': 'w-6 h-6 text-xs',
        'sm': 'w-8 h-8 text-sm',
        'md': 'w-10 h-10 text-base',
        'lg': 'w-12 h-12 text-lg',
        'xl': 'w-16 h-16 text-xl',
    }
    initials = ''
    if user.get_full_name():
        parts = user.get_full_name().split()
        initials = ''.join([p[0].upper() for p in parts[:2]])
    elif user.username:
        initials = user.username[:2].upper()

    return {
        'user': user,
        'initials': initials,
        'size_class': sizes.get(size, 'w-10 h-10 text-base'),
        'show_name': show_name,
    }


@register.inclusion_tag('core/partials/dropdown.html', takes_context=True)
def dropdown(context, trigger_label, items, align='right', css_class=''):
    """Render a dropdown menu."""
    return {
        'trigger_label': trigger_label,
        'items': items,
        'align': align,
        'css_class': css_class,
        'request': context['request'],
    }


@register.filter
def jsonify(obj):
    """Convert object to JSON."""
    return mark_safe(json.dumps(obj, default=str))


@register.filter
def get_item(dictionary, key):
    """Get item from dictionary."""
    return dictionary.get(key)


@register.filter
def subtract(value, arg):
    """Subtract arg from value."""
    try:
        return value - arg
    except (TypeError, ValueError):
        return value


@register.filter
def percentage(value, total):
    """Calculate percentage."""
    try:
        if total == 0:
            return 0
        return round((value / total) * 100, 1)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


@register.filter
def duration_format(seconds):
    """Format duration in human readable format."""
    if not seconds:
        return '0m'

    seconds = int(seconds)
    if seconds < 60:
        return f'{seconds}s'
    elif seconds < 3600:
        minutes = seconds // 60
        return f'{minutes}m'
    elif seconds < 86400:
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        if minutes:
            return f'{hours}h {minutes}m'
        return f'{hours}h'
    else:
        days = seconds // 86400
        hours = (seconds % 86400) // 3600
        if hours:
            return f'{days}d {hours}h'
        return f'{days}d'


@register.filter
def file_size(bytes_value):
    """Format file size."""
    if not bytes_value:
        return '0 B'

    bytes_value = float(bytes_value)
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_value < 1024:
            return f'{bytes_value:.1f} {unit}'
        bytes_value /= 1024
    return f'{bytes_value:.1f} PB'


@register.simple_tag
def status_badge(status, show_icon=True):
    """Render status badge with appropriate styling."""
    status_config = {
        'draft': {'variant': 'default', 'icon': 'edit', 'label': 'Draft'},
        'active': {'variant': 'primary', 'icon': 'play', 'label': 'Active'},
        'on_hold': {'variant': 'warning', 'icon': 'pause', 'label': 'On Hold'},
        'completed': {'variant': 'success', 'icon': 'check-circle', 'label': 'Completed'},
        'cancelled': {'variant': 'danger', 'icon': 'x-circle', 'label': 'Cancelled'},
        'archived': {'variant': 'outline', 'icon': 'archive', 'label': 'Archived'},
        'pending': {'variant': 'warning', 'icon': 'clock', 'label': 'Pending'},
        'in_progress': {'variant': 'primary', 'icon': 'loader', 'label': 'In Progress'},
        'in_review': {'variant': 'info', 'icon': 'eye', 'label': 'In Review'},
        'approved': {'variant': 'success', 'icon': 'check', 'label': 'Approved'},
        'rejected': {'variant': 'danger', 'icon': 'x', 'label': 'Rejected'},
        'open': {'variant': 'primary', 'icon': 'alert-circle', 'label': 'Open'},
        'closed': {'variant': 'success', 'icon': 'check-circle', 'label': 'Closed'},
        'resolved': {'variant': 'success', 'icon': 'check-circle', 'label': 'Resolved'},
    }

    config = status_config.get(status, {'variant': 'default', 'icon': 'help-circle', 'label': status.title()})
    return format_html(
        '<span class="inline-flex items-center px-2 py-1 rounded-full text-xs font-medium {}">'
        '{}{}</span>',
        {
            'default': 'bg-gray-100 text-gray-800',
            'primary': 'bg-blue-100 text-blue-800',
            'success': 'bg-green-100 text-green-800',
            'warning': 'bg-yellow-100 text-yellow-800',
            'danger': 'bg-red-100 text-red-800',
            'info': 'bg-indigo-100 text-indigo-800',
            'outline': 'border border-gray-300 text-gray-700',
        }.get(config['variant'], 'bg-gray-100 text-gray-800'),
        f'<i data-lucide="{config["icon"]}" class="w-3 h-3 mr-1"></i>' if show_icon else '',
        config['label']
    )


@register.simple_tag
def priority_badge(priority):
    """Render priority badge."""
    priority_config = {
        0: {'variant': 'default', 'label': 'Lowest', 'icon': 'arrow-down'},
        1: {'variant': 'info', 'label': 'Low', 'icon': 'arrow-down'},
        2: {'variant': 'default', 'label': 'Medium', 'icon': 'minus'},
        3: {'variant': 'warning', 'label': 'High', 'icon': 'arrow-up'},
        4: {'variant': 'danger', 'label': 'Highest', 'icon': 'arrow-up'},
        5: {'variant': 'danger', 'label': 'Critical', 'icon': 'alert-triangle'},
    }
    config = priority_config.get(priority, {'variant': 'default', 'label': 'Unknown', 'icon': 'help-circle'})
    return format_html(
        '<span class="inline-flex items-center px-2 py-1 rounded-full text-xs font-medium {}">'
        '<i data-lucide="{}" class="w-3 h-3 mr-1"></i>{}</span>',
        {
            'default': 'bg-gray-100 text-gray-800',
            'primary': 'bg-blue-100 text-blue-800',
            'success': 'bg-green-100 text-green-800',
            'warning': 'bg-yellow-100 text-yellow-800',
            'danger': 'bg-red-100 text-red-800',
            'info': 'bg-indigo-100 text-indigo-800',
        }.get(config['variant'], 'bg-gray-100 text-gray-800'),
        config['icon'],
        config['label']
    )


@register.inclusion_tag('core/partials/table_actions.html', takes_context=True)
def table_actions(context, actions, object_id=None, object_pk=None):
    """Render table action dropdown."""
    pk = object_pk or object_id
    return {
        'actions': actions,
        'object_pk': pk,
        'request': context['request'],
    }


@register.simple_tag(takes_context=True)
def can(context, perm, obj=None):
    """Check if user has permission."""
    user = context['request'].user
    if obj:
        return user.has_perm(perm, obj)
    return user.has_perm(perm)


@register.simple_tag
def model_verbose_name(model):
    """Get verbose name of a model."""
    return model._meta.verbose_name


@register.simple_tag
def model_verbose_name_plural(model):
    """Get plural verbose name of a model."""
    return model._meta.verbose_name_plural


@register.filter
def model_name(obj):
    """Get model name from object."""
    return obj._meta.model_name


@register.filter
def app_label(obj):
    """Get app label from object."""
    return obj._meta.app_label