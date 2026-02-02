"""
Management command to move draft jobs to pending approval for testing
"""

from django.core.management.base import BaseCommand
from industry_tool.models import BuildJob


class Command(BaseCommand):
    help = "Move all draft jobs to pending approval (for testing)"

    def handle(self, *args, **options):
        draft_jobs = BuildJob.objects.filter(status="DRAFT")
        count = 0
        
        for job in draft_jobs:
            job.status = "PENDING_APPROVAL"
            job.save()
            count += 1
            self.stdout.write(f"✓ Moved to pending: {job.item_name} x{job.quantity}")
        
        if count == 0:
            self.stdout.write(self.style.WARNING("No draft jobs found"))
        else:
            self.stdout.write(
                self.style.SUCCESS(f"\nSuccessfully moved {count} jobs to pending approval")
            )
