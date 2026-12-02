"""
GraphQL Schema for Project Monitoring Platform.
"""
import graphene
from graphene_django import DjangoObjectType
from graphene_django.filter import DjangoFilterConnectionField
from graphene import relay
from django.contrib.auth import get_user_model

from accounts.models import User, Organization, Membership, Team, ProjectMembership
from projects.models import Project, Task, TaskType, Component, Version, Label
from agile.models import Sprint, Board, Column, Epic, Roadmap
from dashboards.models import Dashboard, Widget, Report
from resources.models import Resource, Allocation, Timesheet
from finance.models import Budget, Expense, Invoice
from documents.models import Document, WikiPage
from collaboration.models import Notification, Activity
from risks.models import Risk, Issue, RAIDLog

User = get_user_model()


# Account types
class UserType(DjangoObjectType):
    class Meta:
        model = User
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['email', 'first_name', 'last_name', 'role', 'is_active']


class OrganizationType(DjangoObjectType):
    class Meta:
        model = Organization
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['name', 'slug', 'plan', 'is_active']


class MembershipType(DjangoObjectType):
    class Meta:
        model = Membership
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['user', 'organization', 'role', 'is_active']


class TeamType(DjangoObjectType):
    class Meta:
        model = Team
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['name', 'organization', 'is_active']


class ProjectMembershipType(DjangoObjectType):
    class Meta:
        model = ProjectMembership
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['user', 'project', 'role', 'is_active']


# Project types
class ProjectType(DjangoObjectType):
    class Meta:
        model = Project
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['name', 'key', 'status', 'methodology', 'visibility', 'owner', 'organization']


class TaskTypeType(DjangoObjectType):
    class Meta:
        model = TaskType
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['name', 'category', 'project', 'organization']


class ComponentType(DjangoObjectType):
    class Meta:
        model = Component
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['name', 'project']


class VersionType(DjangoObjectType):
    class Meta:
        model = Version
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['name', 'project', 'released', 'archived']


class LabelType(DjangoObjectType):
    class Meta:
        model = Label
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['name', 'project']


class TaskType(DjangoObjectType):
    class Meta:
        model = Task
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'task_type', 'status', 'priority', 'assignee', 'sprint', 'epic', 'parent']


# Agile types
class SprintType(DjangoObjectType):
    class Meta:
        model = Sprint
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'status', 'start_date', 'end_date']


class BoardType(DjangoObjectType):
    class Meta:
        model = Board
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'board_type', 'is_default']


class ColumnType(DjangoObjectType):
    class Meta:
        model = Column
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['board', 'is_done_column']


class EpicType(DjangoObjectType):
    class Meta:
        model = Epic
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'status', 'owner']


class RoadmapType(DjangoObjectType):
    class Meta:
        model = Roadmap
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'is_default']


# Dashboard types
class DashboardType(DjangoObjectType):
    class Meta:
        model = Dashboard
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'dashboard_type', 'owner', 'is_public']


class WidgetType(DjangoObjectType):
    class Meta:
        model = Widget
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['dashboard', 'widget_type', 'project']


class ReportType(DjangoObjectType):
    class Meta:
        model = Report
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['organization', 'project', 'report_type', 'is_scheduled']


# Resource types
class ResourceType(DjangoObjectType):
    class Meta:
        model = Resource
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['organization', 'resource_type', 'is_active']


class AllocationType(DjangoObjectType):
    class Meta:
        model = Allocation
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'resource', 'status']


class TimesheetType(DjangoObjectType):
    class Meta:
        model = Timesheet
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'resource', 'status']


# Finance types
class BudgetType(DjangoObjectType):
    class Meta:
        model = Budget
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'budget_type', 'status', 'fiscal_year']


class ExpenseType(DjangoObjectType):
    class Meta:
        model = Expense
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'category', 'status', 'expense_type']


class InvoiceType(DjangoObjectType):
    class Meta:
        model = Invoice
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'status', 'client_email']


# Document types
class DocumentType(DjangoObjectType):
    class Meta:
        model = Document
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'document_type', 'status', 'folder']


class WikiPageType(DjangoObjectType):
    class Meta:
        model = WikiPage
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'status', 'parent']


# Collaboration types
class NotificationType(DjangoObjectType):
    class Meta:
        model = Notification
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['recipient', 'type', 'level', 'unread', 'project']


class ActivityType(DjangoObjectType):
    class Meta:
        model = Activity
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['actor', 'project', 'organization']


# Risk types
class RiskType(DjangoObjectType):
    class Meta:
        model = Risk
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'category', 'status', 'owner']


class IssueType(DjangoObjectType):
    class Meta:
        model = Issue
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'issue_type', 'severity', 'status', 'assignee']


class RAIDLogType(DjangoObjectType):
    class Meta:
        model = RAIDLog
        fields = '__all__'
        interfaces = (relay.Node,)
        filter_fields = ['project', 'entry_type', 'status', 'owner']


# Queries
class Query(graphene.ObjectType):
    # Accounts
    user = relay.Node.Field(UserType)
    users = DjangoFilterConnectionField(UserType)
    organization = relay.Node.Field(OrganizationType)
    organizations = DjangoFilterConnectionField(OrganizationType)
    membership = relay.Node.Field(MembershipType)
    memberships = DjangoFilterConnectionField(MembershipType)
    team = relay.Node.Field(TeamType)
    teams = DjangoFilterConnectionField(TeamType)
    project_membership = relay.Node.Field(ProjectMembershipType)
    project_memberships = DjangoFilterConnectionField(ProjectMembershipType)

    # Projects
    project = relay.Node.Field(ProjectType)
    projects = DjangoFilterConnectionField(ProjectType)
    task_type = relay.Node.Field(TaskTypeType)
    task_types = DjangoFilterConnectionField(TaskTypeType)
    component = relay.Node.Field(ComponentType)
    components = DjangoFilterConnectionField(ComponentType)
    version = relay.Node.Field(VersionType)
    versions = DjangoFilterConnectionField(VersionType)
    label = relay.Node.Field(LabelType)
    labels = DjangoFilterConnectionField(LabelType)
    task = relay.Node.Field(TaskType)
    tasks = DjangoFilterConnectionField(TaskType)

    # Agile
    sprint = relay.Node.Field(SprintType)
    sprints = DjangoFilterConnectionField(SprintType)
    board = relay.Node.Field(BoardType)
    boards = DjangoFilterConnectionField(BoardType)
    column = relay.Node.Field(ColumnType)
    columns = DjangoFilterConnectionField(ColumnType)
    epic = relay.Node.Field(EpicType)
    epics = DjangoFilterConnectionField(EpicType)
    roadmap = relay.Node.Field(RoadmapType)
    roadmaps = DjangoFilterConnectionField(RoadmapType)

    # Dashboards
    dashboard = relay.Node.Field(DashboardType)
    dashboards = DjangoFilterConnectionField(DashboardType)
    widget = relay.Node.Field(WidgetType)
    widgets = DjangoFilterConnectionField(WidgetType)
    report = relay.Node.Field(ReportType)
    reports = DjangoFilterConnectionField(ReportType)

    # Resources
    resource = relay.Node.Field(ResourceType)
    resources = DjangoFilterConnectionField(ResourceType)
    allocation = relay.Node.Field(AllocationType)
    allocations = DjangoFilterConnectionField(AllocationType)
    timesheet = relay.Node.Field(TimesheetType)
    timesheets = DjangoFilterConnectionField(TimesheetType)

    # Finance
    budget = relay.Node.Field(BudgetType)
    budgets = DjangoFilterConnectionField(BudgetType)
    expense = relay.Node.Field(ExpenseType)
    expenses = DjangoFilterConnectionField(ExpenseType)
    invoice = relay.Node.Field(InvoiceType)
    invoices = DjangoFilterConnectionField(InvoiceType)

    # Documents
    document = relay.Node.Field(DocumentType)
    documents = DjangoFilterConnectionField(DocumentType)
    wiki_page = relay.Node.Field(WikiPageType)
    wiki_pages = DjangoFilterConnectionField(WikiPageType)

    # Collaboration
    notification = relay.Node.Field(NotificationType)
    notifications = DjangoFilterConnectionField(NotificationType)
    activity = relay.Node.Field(ActivityType)
    activities = DjangoFilterConnectionField(ActivityType)

    # Risks
    risk = relay.Node.Field(RiskType)
    risks = DjangoFilterConnectionField(RiskType)
    issue = relay.Node.Field(IssueType)
    issues = DjangoFilterConnectionField(IssueType)
    raid_log = relay.Node.Field(RAIDLogType)
    raid_logs = DjangoFilterConnectionField(RAIDLogType)

    # Current user
    me = graphene.Field(UserType)

    def resolve_me(self, info):
        user = info.context.user
        if user.is_authenticated:
            return user
        return None


# Mutations
class CreateProjectMutation(relay.ClientIDMutation):
    project = graphene.Field(ProjectType)

    class Input:
        name = graphene.String(required=True)
        slug = graphene.String()
        description = graphene.String()
        methodology = graphene.String()
        visibility = graphene.String()
        start_date = graphene.Date()
        end_date = graphene.Date()
        target_date = graphene.Date()

    @classmethod
    def mutate_and_get_payload(cls, root, info, **input):
        user = info.context.user
        if not user.is_authenticated:
            raise Exception('Authentication required')

        org = getattr(info.context, 'organization', None)
        if not org:
            raise Exception('Organization context required')

        project = Project.objects.create(
            organization=org,
            owner=user,
            **input
        )

        from accounts.models import ProjectMembership
        ProjectMembership.objects.create(
            user=user,
            project=project,
            role=ProjectMembership.Role.OWNER,
        )

        return CreateProjectMutation(project=project)


class UpdateProjectMutation(relay.ClientIDMutation):
    project = graphene.Field(ProjectType)

    class Input:
        id = graphene.ID(required=True)
        name = graphene.String()
        description = graphene.String()
        methodology = graphene.String()
        visibility = graphene.String()
        status = graphene.String()
        start_date = graphene.Date()
        end_date = graphene.Date()
        target_date = graphene.Date()

    @classmethod
    def mutate_and_get_payload(cls, root, info, id, **input):
        user = info.context.user
        project = Project.objects.get(id=id)

        if not user.has_perm('projects.change_project', project):
            raise Exception('Permission denied')

        for key, value in input.items():
            if value is not None:
                setattr(project, key, value)

        project.save()
        return UpdateProjectMutation(project=project)


class CreateTaskMutation(relay.ClientIDMutation):
    task = graphene.Field(TaskType)

    class Input:
        project_id = graphene.ID(required=True)
        title = graphene.String(required=True)
        description = graphene.String()
        task_type_id = graphene.ID()
        assignee_id = graphene.ID()
        parent_id = graphene.ID()
        epic_id = graphene.ID()
        sprint_id = graphene.ID()
        story_points = graphene.Float()
        due_date = graphene.DateTime()
        priority = graphene.Int()

    @classmethod
    def mutate_and_get_payload(cls, root, info, project_id, **input):
        user = info.context.user
        project = Project.objects.get(id=project_id)

        if not user.has_perm('projects.add_task', project):
            raise Exception('Permission denied')

        task = Task.objects.create(
            project=project,
            reporter=user,
            **input
        )

        return CreateTaskMutation(task=task)


class UpdateTaskMutation(relay.ClientIDMutation):
    task = graphene.Field(TaskType)

    class Input:
        id = graphene.ID(required=True)
        title = graphene.String()
        description = graphene.String()
        task_type_id = graphene.ID()
        assignee_id = graphene.ID()
        parent_id = graphene.ID()
        epic_id = graphene.ID()
        sprint_id = graphene.ID()
        story_points = graphene.Float()
        due_date = graphene.DateTime()
        priority = graphene.Int()
        status = graphene.String()

    @classmethod
    def mutate_and_get_payload(cls, root, info, id, **input):
        user = info.context.user
        task = Task.objects.get(id=id)

        if not user.has_perm('projects.change_task', task):
            raise Exception('Permission denied')

        for key, value in input.items():
            if value is not None:
                setattr(task, key, value)

        task.save()
        return UpdateTaskMutation(task=task)


class CreateSprintMutation(relay.ClientIDMutation):
    sprint = graphene.Field(SprintType)

    class Input:
        project_id = graphene.ID(required=True)
        name = graphene.String(required=True)
        goal = graphene.String()
        start_date = graphene.Date(required=True)
        end_date = graphene.Date(required=True)
        capacity_hours = graphene.Float()

    @classmethod
    def mutate_and_get_payload(cls, root, info, project_id, **input):
        user = info.context.user
        project = Project.objects.get(id=project_id)

        if not user.has_perm('agile.add_sprint', project):
            raise Exception('Permission denied')

        sprint = Sprint.objects.create(
            project=project,
            created_by=user,
            **input
        )

        return CreateSprintMutation(sprint=sprint)


class CreateRiskMutation(relay.ClientIDMutation):
    risk = graphene.Field(RiskType)

    class Input:
        project_id = graphene.ID(required=True)
        title = graphene.String(required=True)
        description = graphene.String()
        category_id = graphene.ID()
        impact = graphene.Int()
        likelihood = graphene.Int()
        owner_id = graphene.ID()
        target_resolution_date = graphene.Date()

    @classmethod
    def mutate_and_get_payload(cls, root, info, project_id, **input):
        user = info.context.user
        project = Project.objects.get(id=project_id)

        if not user.has_perm('risks.add_risk', project):
            raise Exception('Permission denied')

        risk = Risk.objects.create(
            project=project,
            created_by=user,
            **input
        )

        return CreateRiskMutation(risk=risk)


class Mutation(graphene.ObjectType):
    create_project = CreateProjectMutation.Field()
    update_project = UpdateProjectMutation.Field()
    create_task = CreateTaskMutation.Field()
    update_task = UpdateTaskMutation.Field()
    create_sprint = CreateSprintMutation.Field()
    create_risk = CreateRiskMutation.Field()


schema = graphene.Schema(query=Query, mutation=Mutation)