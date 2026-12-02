"""
Management command to generate GraphQL schema.
"""
from django.core.management.base import BaseCommand
from graphene_django.views import GraphQLView
from graphql import graphql_sync, print_schema
from api.schema import schema


class Command(BaseCommand):
    help = 'Generate GraphQL schema'

    def add_arguments(self, parser):
        parser.add_argument(
            '--output',
            type=str,
            default='schema.graphql',
            help='Output file path',
        )

    def handle(self, *args, **options):
        output_file = options['output']
        
        # Generate schema
        schema_str = print_schema(schema)
        
        with open(output_file, 'w') as f:
            f.write(schema_str)
        
        self.stdout.write(
            self.style.SUCCESS(f'Successfully generated GraphQL schema to {output_file}')
        )