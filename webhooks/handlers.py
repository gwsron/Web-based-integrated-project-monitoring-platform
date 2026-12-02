"""
Webhook handlers for Project Monitoring Platform.
Handles incoming webhooks from GitHub, GitLab, Jira, Slack, Teams, etc.
"""
import hmac
import hashlib
import json
import logging
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType

logger = logging.getLogger(__name__)


def handle_webhook(provider, request):
    """
    Main webhook handler dispatcher.
    """
    handlers = {
        'github': handle_github_webhook,
        'gitlab': handle_gitlab_webhook,
        'jira': handle_jira_webhook,
        'slack': handle_slack_webhook,
        'teams': handle_teams_webhook,
        'asana': handle_asana_webhook,
        'trello': handle_trello_webhook,
    }

    handler = handlers.get(provider)
    if not handler:
        raise ValueError(f'Unknown webhook provider: {provider}')

    return handler(request)


def verify_signature(request, secret, header_name='X-Hub-Signature-256'):
    """Verify webhook signature."""
    if not secret:
        return True

    signature = request.headers.get(header_name, '')
    if not signature:
        return False

    # GitHub uses sha256= prefix
    if signature.startswith('sha256='):
        signature = signature[7:]

    expected = hmac.new(
        secret.encode(),
        request.body,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(signature, expected)


def handle_github_webhook(request):
    """Handle GitHub webhook events."""
    from integrations.models import Integration, GitRepository, GitCommit, GitPullRequest, GitBranch
    from projects.models import Task

    event = request.headers.get('X-GitHub-Event', 'unknown')
    payload = json.loads(request.body)

    # Find integration
    repo_data = payload.get('repository', {})
    repo_full_name = repo_data.get('full_name', '')

    try:
        integration = Integration.objects.get(
            integration_type=Integration.Type.GITHUB,
            config__github_repo=repo_full_name,
            is_active=True,
        )
    except Integration.DoesNotExist:
        logger.warning(f'No GitHub integration found for {repo_full_name}')
        return {'status': 'ignored', 'reason': 'no_integration'}

    # Verify signature
    if not verify_signature(request, integration.webhook_secret, 'X-Hub-Signature-256'):
        logger.warning('Invalid GitHub webhook signature')
        return {'status': 'error', 'reason': 'invalid_signature'}

    try:
        repository = GitRepository.objects.get(
            integration=integration,
            full_name=repo_full_name,
        )
    except GitRepository.DoesNotExist:
        logger.warning(f'Repository {repo_full_name} not linked')
        return {'status': 'ignored', 'reason': 'repository_not_linked'}

    if event == 'push':
        handle_github_push(repository, payload)
    elif event == 'pull_request':
        handle_github_pull_request(repository, payload)
    elif event == 'pull_request_review':
        handle_github_pr_review(repository, payload)
    elif event == 'issues':
        handle_github_issues(repository, payload)
    elif event == 'issue_comment':
        handle_github_issue_comment(repository, payload)
    elif event == 'create':
        handle_github_create(repository, payload)
    elif event == 'delete':
        handle_github_delete(repository, payload)

    return {'status': 'processed', 'event': event}


def handle_github_push(repository, payload):
    """Handle GitHub push event."""
    from integrations.models import GitCommit, GitBranch
    from projects.models import Task

    ref = payload.get('ref', '')
    branch_name = ref.replace('refs/heads/', '')
    commits = payload.get('commits', [])

    # Update or create branch
    head_commit = payload.get('head_commit', {})
    if head_commit:
        GitBranch.objects.update_or_create(
            repository=repository,
            name=branch_name,
            defaults={
                'sha': head_commit.get('id', ''),
                'is_default': branch_name == repository.default_branch,
            }
        )

    # Process commits
    for commit_data in commits:
        commit = GitCommit.objects.create(
            repository=repository,
            sha=commit_data.get('id', ''),
            message=commit_data.get('message', ''),
            author_name=commit_data.get('author', {}).get('name', ''),
            author_email=commit_data.get('author', {}).get('email', ''),
            author_date=commit_data.get('timestamp', ''),
            committer_name=commit_data.get('committer', {}).get('name', ''),
            committer_email=commit_data.get('committer', {}).get('email', ''),
            committer_date=commit_data.get('timestamp', ''),
            url=commit_data.get('url', ''),
            additions=0,
            deletions=0,
            files_changed=len(commit_data.get('added', [])) + len(commit_data.get('modified', [])) + len(commit_data.get('removed', [])),
        )

        # Link to tasks
        link_commit_to_tasks(commit, commit_data.get('message', ''))


def handle_github_pull_request(repository, payload):
    """Handle GitHub pull request event."""
    from integrations.models import GitPullRequest

    action = payload.get('action', '')
    pr_data = payload.get('pull_request', {})

    if action in ['opened', 'reopened', 'synchronize', 'closed']:
        pr = GitPullRequest.objects.update_or_create(
            repository=repository,
            external_id=pr_data.get('id'),
            defaults={
                'number': pr_data.get('number'),
                'title': pr_data.get('title', ''),
                'body': pr_data.get('body', '') or '',
                'state': pr_data.get('state', 'open'),
                'head_ref': pr_data.get('head', {}).get('ref', ''),
                'head_sha': pr_data.get('head', {}).get('sha', ''),
                'base_ref': pr_data.get('base', {}).get('ref', ''),
                'base_sha': pr_data.get('base', {}).get('sha', ''),
                'author_name': pr_data.get('user', {}).get('login', ''),
                'author_email': pr_data.get('user', {}).get('email', ''),
                'created_at': pr_data.get('created_at', ''),
                'updated_at': pr_data.get('updated_at', ''),
                'closed_at': pr_data.get('closed_at'),
                'merged_at': pr_data.get('merged_at'),
                'url': pr_data.get('html_url', ''),
                'diff_url': pr_data.get('diff_url', ''),
                'patch_url': pr_data.get('patch_url', ''),
                'additions': pr_data.get('additions', 0),
                'deletions': pr_data.get('deletions', 0),
                'changed_files': pr_data.get('changed_files', 0),
                'commits': pr_data.get('commits', 0),
                'comments': pr_data.get('comments', 0),
                'review_comments': pr_data.get('review_comments', 0),
                'is_draft': pr_data.get('draft', False),
                'mergeable': pr_data.get('mergeable'),
                'mergeable_state': pr_data.get('mergeable_state', ''),
            }
        )[0]

        # Link to tasks
        link_pr_to_tasks(pr, f'{pr.title} {pr.body or ""}')


def handle_github_pr_review(repository, payload):
    """Handle GitHub PR review event."""
    pass


def handle_github_issues(repository, payload):
    """Handle GitHub issues event."""
    pass


def handle_github_issue_comment(repository, payload):
    """Handle GitHub issue comment event."""
    pass


def handle_github_create(repository, payload):
    """Handle GitHub create (branch/tag) event."""
    pass


def handle_github_delete(repository, payload):
    """Handle GitHub delete (branch/tag) event."""
    pass


def handle_gitlab_webhook(request):
    """Handle GitLab webhook events."""
    from integrations.models import Integration, GitRepository

    event = request.headers.get('X-Gitlab-Event', 'unknown')
    payload = json.loads(request.body)

    project_id = payload.get('project_id')
    try:
        integration = Integration.objects.get(
            integration_type=Integration.Type.GITLAB,
            config__gitlab_project_id=str(project_id),
            is_active=True,
        )
        repository = GitRepository.objects.get(integration=integration, external_id=str(project_id))
    except (Integration.DoesNotExist, GitRepository.DoesNotExist):
        return {'status': 'ignored', 'reason': 'no_integration'}

    # Verify signature
    if not verify_signature(request, integration.webhook_secret, 'X-Gitlab-Token'):
        return {'status': 'error', 'reason': 'invalid_signature'}

    if event == 'Push Hook':
        handle_gitlab_push(repository, payload)
    elif event == 'Merge Request Hook':
        handle_gitlab_merge_request(repository, payload)

    return {'status': 'processed', 'event': event}


def handle_gitlab_push(repository, payload):
    """Handle GitLab push event."""
    from integrations.models import GitCommit, GitBranch
    from projects.models import Task

    ref = payload.get('ref', '')
    branch_name = ref.replace('refs/heads/', '')
    commits = payload.get('commits', [])

    if payload.get('after'):
        GitBranch.objects.update_or_create(
            repository=repository,
            name=branch_name,
            defaults={
                'sha': payload.get('after', ''),
                'is_default': branch_name == repository.default_branch,
            }
        )

    for commit_data in commits:
        commit = GitCommit.objects.create(
            repository=repository,
            sha=commit_data.get('id', ''),
            message=commit_data.get('message', ''),
            author_name=commit_data.get('author', {}).get('name', ''),
            author_email=commit_data.get('author', {}).get('email', ''),
            author_date=commit_data.get('timestamp', ''),
            committer_name=commit_data.get('author', {}).get('name', ''),
            committer_email=commit_data.get('author', {}).get('email', ''),
            committer_date=commit_data.get('timestamp', ''),
            url=commit_data.get('url', ''),
        )

        link_commit_to_tasks(commit, commit_data.get('message', ''))


def handle_gitlab_merge_request(repository, payload):
    """Handle GitLab merge request event."""
    from integrations.models import GitPullRequest

    action = payload.get('object_attributes', {}).get('action', '')
    mr_data = payload.get('object_attributes', {})

    if action in ['open', 'reopen', 'update', 'close', 'merge']:
        pr = GitPullRequest.objects.update_or_create(
            repository=repository,
            external_id=mr_data.get('id'),
            defaults={
                'number': mr_data.get('iid'),
                'title': mr_data.get('title', ''),
                'body': mr_data.get('description', '') or '',
                'state': mr_data.get('state', 'open'),
                'head_ref': mr_data.get('source_branch', ''),
                'head_sha': mr_data.get('last_commit', {}).get('id', ''),
                'base_ref': mr_data.get('target_branch', ''),
                'base_sha': '',
                'author_name': mr_data.get('author', {}).get('username', ''),
                'author_email': mr_data.get('author', {}).get('email', ''),
                'created_at': mr_data.get('created_at', ''),
                'updated_at': mr_data.get('updated_at', ''),
                'closed_at': mr_data.get('closed_at'),
                'merged_at': mr_data.get('merged_at'),
                'url': mr_data.get('url', ''),
                'additions': 0,
                'deletions': 0,
                'changed_files': 0,
            }
        )[0]

        link_pr_to_tasks(pr, f'{pr.title} {pr.body or ""}')


def handle_jira_webhook(request):
    """Handle Jira webhook events."""
    from integrations.models import Integration, JiraIssue

    event = request.headers.get('X-Event-Key', 'unknown')
    payload = json.loads(request.body)

    # Find integration by webhook URL or project
    try:
        integration = Integration.objects.filter(
            integration_type=Integration.Type.JIRA,
            is_active=True,
        ).first()
        if not integration:
            return {'status': 'ignored', 'reason': 'no_integration'}
    except Integration.DoesNotExist:
        return {'status': 'ignored', 'reason': 'no_integration'}

    if event == 'jira:issue_created':
        handle_jira_issue_created(integration, payload)
    elif event == 'jira:issue_updated':
        handle_jira_issue_updated(integration, payload)
    elif event == 'jira:issue_deleted':
        handle_jira_issue_deleted(integration, payload)

    return {'status': 'processed', 'event': event}


def handle_jira_issue_created(integration, payload):
    """Handle Jira issue created."""
    from integrations.models import JiraIssue
    from projects.models import Task

    issue_data = payload.get('issue', {})
    project_key = issue_data.get('fields', {}).get('project', {}).get('key')

    try:
        jira_project = integration.jira_projects.get(key=project_key)
    except:
        return

    issue = JiraIssue.objects.create(
        jira_project=jira_project,
        external_id=issue_data.get('id'),
        key=issue_data.get('key'),
        summary=issue_data.get('fields', {}).get('summary', ''),
        description=issue_data.get('fields', {}).get('description', '') or '',
        issue_type=issue_data.get('fields', {}).get('issuetype', {}).get('name', ''),
        status=issue_data.get('fields', {}).get('status', {}).get('name', ''),
        priority=issue_data.get('fields', {}).get('priority', {}).get('name', ''),
        reporter=issue_data.get('fields', {}).get('reporter', {}).get('displayName', ''),
        assignee=issue_data.get('fields', {}).get('assignee', {}).get('displayName', '') if issue_data.get('fields', {}).get('assignee') else '',
        created_at=issue_data.get('fields', {}).get('created'),
        updated_at=issue_data.get('fields', {}).get('updated'),
        url=f'{integration.config.get("jira_url", "")}/browse/{issue_data.get("key")}',
    )

    link_jira_issue_to_tasks(issue, issue.key)


def handle_jira_issue_updated(integration, payload):
    """Handle Jira issue updated."""
    from integrations.models import JiraIssue

    issue_data = payload.get('issue', {})
    issue_key = issue_data.get('key')

    try:
        issue = JiraIssue.objects.get(jira_project__integration=integration, key=issue_key)
    except JiraIssue.DoesNotExist:
        return

    fields = issue_data.get('fields', {})
    issue.summary = fields.get('summary', issue.summary)
    issue.description = fields.get('description', issue.description) or ''
    issue.status = fields.get('status', {}).get('name', issue.status)
    issue.priority = fields.get('priority', {}).get('name', issue.priority)
    issue.assignee = fields.get('assignee', {}).get('displayName', '') if fields.get('assignee') else ''
    issue.resolution = fields.get('resolution', {}).get('name', '') if fields.get('resolution') else ''
    issue.updated_at = fields.get('updated', issue.updated_at)
    issue.custom_fields = fields
    issue.save()


def handle_jira_issue_deleted(integration, payload):
    """Handle Jira issue deleted."""
    from integrations.models import JiraIssue

    issue_key = payload.get('issue', {}).get('key')
    JiraIssue.objects.filter(jira_project__integration=integration, key=issue_key).delete()


def handle_slack_webhook(request):
    """Handle Slack webhook events."""
    from integrations.models import SlackInstallation, SlackChannel

    payload = json.loads(request.body)

    # URL verification
    if payload.get('type') == 'url_verification':
        return {'challenge': payload.get('challenge')}

    event = payload.get('event', {})
    event_type = event.get('type')

    if event_type == 'message':
        handle_slack_message(event, payload)
    elif event_type == 'reaction_added':
        handle_slack_reaction(event, payload)
    elif event_type == 'channel_created':
        handle_slack_channel_created(event, payload)
    elif event_type == 'channel_archive':
        handle_slack_channel_archive(event, payload)

    return {'status': 'processed'}


def handle_slack_message(event, payload):
    """Handle Slack message event."""
    pass


def handle_slack_reaction(event, payload):
    """Handle Slack reaction added."""
    pass


def handle_slack_channel_created(event, payload):
    """Handle Slack channel created."""
    pass


def handle_slack_channel_archive(event, payload):
    """Handle Slack channel archived."""
    pass


def handle_teams_webhook(request):
    """Handle Microsoft Teams webhook events."""
    return {'status': 'processed'}


def handle_asana_webhook(request):
    """Handle Asana webhook events."""
    return {'status': 'processed'}


def handle_trello_webhook(request):
    """Handle Trello webhook events."""
    return {'status': 'processed'}


# Helper functions
def link_commit_to_tasks(commit, message):
    """Link commit to tasks mentioned in message."""
    import re
    from projects.models import Task

    task_keys = re.findall(r'([A-Z]+-\d+)', message)
    for key in task_keys:
        try:
            task = Task.objects.get(key=key, project=commit.project, is_active=True)
            commit.tasks.add(task)
        except Task.DoesNotExist:
            pass


def link_pr_to_tasks(pr, text):
    """Link PR to tasks mentioned in text."""
    import re
    from projects.models import Task

    task_keys = re.findall(r'([A-Z]+-\d+)', text)
    for key in task_keys:
        try:
            task = Task.objects.get(key=key, project=pr.project, is_active=True)
            pr.tasks.add(task)
        except Task.DoesNotExist:
            pass


def link_jira_issue_to_tasks(issue, key):
    """Link Jira issue to tasks."""
    import re
    from projects.models import Task

    task_keys = re.findall(r'([A-Z]+-\d+)', key)
    for key in task_keys:
        try:
            task = Task.objects.get(key=key, project=issue.project, is_active=True)
            issue.tasks.add(task)
        except Task.DoesNotExist:
            pass