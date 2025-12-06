from django.core.management.base import BaseCommand
from django.contrib.sites.models import Site

class Command(BaseCommand):
    help = 'Setup default site'

    def handle(self, *args, **options):
        # Get or create site with ID 1
        site, created = Site.objects.get_or_create(
            id=1,
            defaults={
                'domain': 'chakribidda.com',
                'name': 'ChakriBidda'
            }
        )

        if not created:
            site.domain = 'chakribidda.com'
            site.name = 'ChakriBidda'
            site.save()
            self.stdout.write(self.style.SUCCESS(f'Updated site to: {site.domain}'))
        else:
            self.stdout.write(self.style.SUCCESS(f'Created site: {site.domain}'))