"""
Management command to seed database with sample data.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db import transaction

from accounts.models import User, Organization, Membership, Team, TeamMembership
from projects.models import Project, TaskType, Workflow, WorkflowStatus, Component, Version, Label
from agile.models import Sprint, Board, Column, Epic, Roadmap
from resources.models import Resource, Capacity
from finance.models import CostCenter, ExpenseCategory
from documents.models import Folder, WikiPage


class Command(BaseCommand):
    help = 'Seed database with sample data for development'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear existing data before seeding',
        )
        parser.add_argument(
            '--users',
            type=int,
            default=5,
            help='Number of sample users to create',
        )

    def handle(self, *args, **options):
        if options['clear']:
            self.stdout.write('Clearing existing data...')
            self.clear_data()

        with transaction.atomic():
            self.stdout.write('Creating sample data...')
            
            # Create superuser if not exists
            admin_user = self.create_admin_user()
            
            # Create organization
            org = self.create_organization(admin_user)
            
            # Create users
            users = self.create_users(org, options['users'])
            
            # Create teams
            teams = self.create_teams(org, users)
            
            # Create projects
            projects = self.create_projects(org, admin_user, users)
            
            # Create agile data
            self.create_agile_data(projects, users)
            
            # Create resources
            self.create_resources(org, users)
            
            # Create finance data
            self.create_finance_data(org, projects)
            
            # Create documents
            self.create_documents(projects, users)
            
            # Create dashboards
            self.create_dashboards(projects, admin_user)

        self.stdout.write(self.style.SUCCESS('Successfully seeded database!'))

    def clear_data(self):
        """Clear all seeded data."""
        from django.apps import apps
        models_to_clear = [
            'dashboards.Dashboard',
            'dashboards.Widget',
            'dashboards.Report',
            'documents.Document',
            'documents.Folder',
            'documents.WikiPage',
            'finance.Expense',
            'finance.Budget',
            'finance.CostCenter',
            'finance.ExpenseCategory',
            'resources.Resource',
            'resources.Capacity',
            'agile.Sprint',
            'agile.Board',
            'agile.Column',
            'agile.Epic',
            'agile.Roadmap',
            'projects.Task',
            'projects.Project',
            'projects.TaskType',
            'projects.Workflow',
            'projects.Component',
            'projects.Version',
            'projects.Label',
            'accounts.TeamMembership',
            'accounts.Team',
            'accounts.ProjectMembership',
            'accounts.Membership',
            'accounts.Organization',
            'accounts.UserProfile',
        ]
        
        for model_path in models_to_clear:
            try:
                model = apps.get_model(model_path)
                model.objects.all().delete()
            except LookupError:
                pass
        
        # Delete non-superuser users
        User.objects.filter(is_superuser=False).delete()

    def create_admin_user(self):
        """Create or get admin user."""
        user, created = User.objects.get_or_create(
            email='admin@example.com',
            defaults={
                'username': 'admin',
                'first_name': 'Admin',
                'last_name': 'User',
                'is_staff': True,
                'is_superuser': True,
                'is_verified': True,
                'role': User.Role.ADMIN,
                'timezone': 'UTC',
            }
        )
        if created:
            user.set_password('admin123')
            user.save()
            self.stdout.write(f'Created admin user: {user.email}')
        return user

    def create_organization(self, owner):
        """Create sample organization."""
        org, created = Organization.objects.get_or_create(
            slug='acme-corp',
            defaults={
                'name': 'Acme Corporation',
                'description': 'Sample organization for development',
                'owner': owner,
                'plan': Organization.Plan.PROFESSIONAL,
                'max_members': 50,
                'max_projects': 20,
                'max_storage_gb': 10,
            }
        )
        if created:
            Membership.objects.create(
                user=owner,
                organization=org,
                role=Membership.Role.OWNER,
                joined_at=timezone.now(),
            )
            self.stdout.write(f'Created organization: {org.name}')
        return org

    def create_users(self, org, count):
        """Create sample users."""
        users = []
        roles = [
            (User.Role.MANAGER, 'Project Manager'),
            (User.Role.MEMBER, 'Developer'),
            (User.Role.MEMBER, 'Developer'),
            (User.Role.MEMBER, 'QA Engineer'),
            (User.Role.MEMBER, 'Designer'),
        ]
        
        for i, (role, title) in enumerate(roles[:count]):
            email = f'user{i+1}@example.com'
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    'username': f'user{i+1}',
                    'first_name': f'User',
                    'last_name': f'{i+1}',
                    'role': role,
                    'is_verified': True,
                    'timezone': 'UTC',
                }
            )
            if created:
                user.set_password('password123')
                user.save()
                self.stdout.write(f'Created user: {user.email}')
            
            # Add to organization
            Membership.objects.get_or_create(
                user=user,
                organization=org,
                defaults={
                    'role': Membership.Role.MEMBER if role != User.Role.MANAGER else Membership.Role.MANAGER,
                    'joined_at': timezone.now(),
                }
            )
            users.append(user)
        
        return users

    def create_teams(self, org, users):
        """Create sample teams."""
        teams = []
        
        team_data = [
            ('engineering', 'Engineering', users[:3]),
            ('design', 'Design', [users[4]] if len(users) > 4 else []),
            ('qa', 'Quality Assurance', [users[3]] if len(users) > 3 else []),
        ]
        
        for slug, name, leads in team_data:
            team, created = Team.objects.get_or_create(
                slug=slug,
                organization=org,
                defaults={
                    'name': name,
                    'description': f'{name} team',
                }
            )
            if created and leads:
                team.leads.set(leads)
            teams.append(team)
            
            # Add members
            for user in users:
                TeamMembership.objects.get_or_create(
                    user=user,
                    team=team,
                    defaults={'role': TeamMembership.Role.MEMBER}
                )
        
        return teams

    def create_projects(self, org, owner, users):
        """Create sample projects."""
        projects = []
        
        project_data = [
            {
                'name': 'Website Redesign',
                'key': 'WEB',
                'description': 'Complete redesign of company website',
                'methodology': Project.Methodology.SCRUM,
                'start_date': timezone.now().date(),
                'end_date': timezone.now().date() + timezone.timedelta(days=90),
            },
            {
                'name': 'Mobile App',
                'key': 'MOB',
                'description': 'New mobile application for customers',
                'methodology': Project.Methodology.KANBAN,
                'start_date': timezone.now().date(),
                'end_date': timezone.now().date() + timezone.timedelta(days=120),
            },
            {
                'name': 'API Platform',
                'key': 'API',
                'description': 'Internal API platform modernization',
                'methodology': Project.Methodology.SCRUM,
                'start_date': timezone.now().date(),
                'end_date': timezone.now().date() + timezone.timedelta(days=180),
            },
        ]
        
        for data in project_data:
            project, created = Project.objects.get_or_create(
                key=data['key'],
                organization=org,
                defaults={
                    **data,
                    'owner': owner,
                }
            )
            if created:
                # Add members
                for user in users:
                    from accounts.models import ProjectMembership
                    ProjectMembership.objects.get_or_create(
                        user=user,
                        project=project,
                        defaults={
                            'role': ProjectMembership.Role.DEVELOPER,
                        }
                    )
                # Owner as project owner
                from accounts.models import ProjectMembership
                ProjectMembership.objects.get_or_create(
                    user=owner,
                    project=project,
                    defaults={'role': ProjectMembership.Role.OWNER}
                )
                self.stdout.write(f'Created project: {project.key} - {project.name}')
            projects.append(project)
        
        return projects

    def create_agile_data(self, projects, users):
        """Create sprints, boards, epics, etc."""
        for project in projects:
            # Create default workflow
            workflow, _ = Workflow.objects.get_or_create(
                organization=project.organization,
                name=f'{project.name} Workflow',
                defaults={'is_default': True, 'created_by': project.owner}
            )
            
            # Create workflow statuses
            statuses = [
                ('Backlog', 'backlog', '#6b7280', True, False),
                ('To Do', 'todo', '#3b82f6', False, False),
                ('In Progress', 'in_progress', '#f59e0b', False, False),
                ('In Review', 'in_review', '#8b5cf6', False, False),
                ('Done', 'done', '#10b981', False, True),
            ]
            
            for i, (name, category, color, is_initial, is_final) in enumerate(statuses):
                WorkflowStatus.objects.get_or_create(
                    workflow=workflow,
                    name=name,
                    defaults={
                        'category': category,
                        'color': color,
                        'is_initial': is_initial,
                        'is_final': is_final,
                        'order': i,
                        'transitions': [str(s.id) for s in WorkflowStatus.objects.filter(workflow=workflow).exclude(name=name)] if i > 0 else [],
                    }
                )
            
            # Create sprints
            today = timezone.now().date()
            for i in range(3):
                start = today + timezone.timedelta(weeks=i*2)
                end = start + timezone.timedelta(weeks=2)
                Sprint.objects.get_or_create(
                    project=project,
                    name=f'Sprint {i+1}',
                    defaults={
                        'goal': f'Deliver features for {project.name}',
                        'start_date': start,
                        'end_date': end,
                        'status': Sprint.Status.ACTIVE if i == 0 else Sprint.Status.PLANNED,
                        'capacity_hours': 400,
                        'created_by': project.owner,
                    }
                )
            
            # Create board
            board, _ = Board.objects.get_or_create(
                project=project,
                name=f'{project.name} Board',
                defaults={
                    'board_type': Board.Type.SCRUM if project.methodology == Project.Methodology.SCRUM else Board.Type.KANBAN,
                    'is_default': True,
                    'created_by': project.owner,
                }
            )
            
            # Create columns
            column_data = [
                ('Backlog', ['backlog'], True, False),
                ('To Do', ['todo'], False, False),
                ('In Progress', ['in_progress'], False, False),
                ('In Review', ['in_review'], False, False),
                ('Done', ['done', 'closed'], False, True),
            ]
            
            for i, (name, statuses, is_initial, is_done) in enumerate(column_data):
                Column.objects.get_or_create(
                    board=board,
                    name=name,
                    defaults={
                        'statuses': statuses,
                        'color': ['#6b7280', '#3b82f6', '#f59e0b', '#8b5cf6', '#10b981'][i],
                        'is_done_column': is_done,
                        'order': i,
                        'created_by': project.owner,
                    }
                )
            
            # Create epics
            epic_data = [
                ('User Authentication', 'Implement secure user authentication system'),
                ('Dashboard', 'Build main dashboard with metrics and charts'),
                ('Reporting', 'Create reporting module with export capabilities'),
            ]
            
            for i, (name, desc) in enumerate(epic_data):
                Epic.objects.get_or_create(
                    project=project,
                    name=name,
                    defaults={
                        'description': desc,
                        'color': ['#8b5cf6', '#3b82f6', '#10b981'][i],
                        'status': Epic.Status.PLANNING if i > 0 else Epic.Status.IN_PROGRESS,
                        'owner': users[i % len(users)] if users else None,
                        'target_start': today,
                        'target_end': today + timezone.timedelta(days=60),
                        'created_by': project.owner,
                    }
                )
            
            # Create roadmap
            roadmap, _ = Roadmap.objects.get_or_create(
                project=project,
                name=f'{project.name} Roadmap',
                defaults={
                    'start_date': today,
                    'end_date': today + timezone.timedelta(days=180),
                    'is_default': True,
                    'created_by': project.owner,
                }
            )

    def create_resources(self, org, users):
        """Create resources and capacities."""
        for user in users:
            resource, _ = Resource.objects.get_or_create(
                user=user,
                organization=org,
                defaults={
                    'name': user.get_full_name() or user.email,
                    'email': user.email,
                    'resource_type': Resource.Type.PERSON,
                    'role': user.role,
                    'default_capacity_hours': 40.0,
                    'cost_per_hour': 75.00,
                    'is_active': True,
                    'created_by': users[0] if users else None,
                }
            )
            
            # Create capacity
            Capacity.objects.get_or_create(
                resource=resource,
                start_date=timezone.now().date(),
                end_date=timezone.now().date() + timezone.timedelta(weeks=52),
                defaults={
                    'hours_per_week': 40.0,
                    'hours_per_day': {'0': 8, '1': 8, '2': 8, '3': 8, '4': 8, '5': 0, '6': 0},
                    'created_by': users[0] if users else None,
                }
            )

    def create_finance_data(self, org, projects):
        """Create cost centers, budgets, expense categories."""
        # Cost centers
        cc_data = [
            ('ENG', 'Engineering', 'Software development team'),
            ('DES', 'Design', 'Design and UX team'),
            ('OPS', 'Operations', 'Infrastructure and operations'),
        ]
        
        for code, name, desc in cc_data:
            CostCenter.objects.get_or_create(
                code=code,
                organization=org,
                defaults={
                    'name': name,
                    'description': desc,
                    'created_by': projects[0].owner if projects else None,
                }
            )
        
        # Expense categories
        cat_data = [
            ('Software', 'SW', True),
            ('Hardware', 'HW', False),
            ('Services', 'SV', True),
            ('Travel', 'TR', False),
            ('Training', 'TN', True),
        ]
        
        for name, code, billable in cat_data:
            ExpenseCategory.objects.get_or_create(
                code=code,
                organization=org,
                defaults={
                    'name': name,
                    'is_billable': billable,
                    'created_by': projects[0].owner if projects else None,
                }
            )
        
        # Budgets
        for project in projects:
            Budget.objects.get_or_create(
                project=project,
                name=f'{project.name} Budget',
                defaults={
                    'budget_type': Budget.Type.TOTAL,
                    'planned_amount': 50000.00,
                    'approved_amount': 50000.00,
                    'fiscal_year': timezone.now().year,
                    'period_start': timezone.now().date().replace(month=1, day=1),
                    'period_end': timezone.now().date().replace(month=12, day=31),
                    'status': Budget.Status.APPROVED,
                    'created_by': project.owner,
                }
            )

    def create_documents(self, projects, users):
        """Create folders and wiki pages."""
        for project in projects:
            # Create folders
            folders = [
                ('Requirements', None),
                ('Design', None),
                ('Architecture', None),
                ('Meeting Notes', None),
            ]
            
            folder_objs = {}
            for name, parent_name in folders:
                parent = folder_objs.get(parent_name)
                folder, _ = Folder.objects.get_or_create(
                    project=project,
                    name=name,
                    parent=parent,
                    defaults={
                        'description': f'{name} folder',
                        'created_by': users[0] if users else None,
                    }
                )
                folder_objs[name] = folder
            
            # Create wiki pages
            wiki_data = [
                ('Getting Started', 'getting-started', '# Getting Started\n\nWelcome to the project!', folder_objs.get('Requirements')),
                ('Architecture Overview', 'architecture', '# Architecture\n\nSystem architecture documentation.', folder_objs.get('Architecture')),
                ('API Documentation', 'api-docs', '# API Docs\n\nREST API documentation.', folder_objs.get('Architecture')),
            ]
            
            for title, slug, content, folder in wiki_data:
                WikiPage.objects.get_or_create(
                    project=project,
                    slug=slug,
                    defaults={
                        'title': title,
                        'content': content,
                        'content_html': f'<div>{content}</div>',
                        'parent': None,
                        'status': WikiPage.Status.PUBLISHED,
                        'show_in_sidebar': True,
                        'order': 0,
                        'created_by': users[0] if users else None,
                    }
                )

    def create_dashboards(self, projects, admin_user):
        """Create sample dashboards."""
        from dashboards.models import Dashboard, Widget
        
        for project in projects:
            dashboard, _ = Dashboard.objects.get_or_create(
                project=project,
                name=f'{project.name} Dashboard',
                defaults={
                    'dashboard_type': Dashboard.Type.PROJECT,
                    'description': f'Main dashboard for {project.name}',
                    'owner': admin_user,
                    'is_default': True,
                    'layout': {'cols': 12, 'rowHeight': 100},
                    'created_by': admin_user,
                }
            )
            
            # Add widgets
            widgets = [
                ('Task Status', 'pie_chart', 0, 0, 4, 4),
                ('Sprint Burndown', 'burndown', 4, 0, 8, 4),
                ('Velocity', 'velocity', 0, 4, 6, 4),
                ('Team Capacity', 'team_capacity', 6, 4, 6, 4),
            ]
            
            for title, wtype, x, y, w, h in widgets:
                Widget.objects.get_or_create(
                    dashboard=dashboard,
                    title=title,
                    defaults={
                        'widget_type': wtype,
                        'x': x,
                        'y': y,
                        'width': w,
                        'height': h,
                        'data_source': 'tasks' if wtype != 'burndown' else 'sprints',
                        'created_by': admin_user,
                    }
                )