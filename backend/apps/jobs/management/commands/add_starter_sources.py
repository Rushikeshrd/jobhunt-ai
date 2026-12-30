from django.core.management.base import BaseCommand

from apps.jobs.models import JobSource

TITLES = ["software", "engineer", "developer", "backend", "back end", "back-end", "full stack", "fullstack",
          "full-stack", "sde", "programmer"]  # fmt: skip
INDIA = ["India", "Bengaluru", "Bangalore", "Pune", "Mumbai", "Hyderabad", "Chennai", "Gurugram", "Gurgaon", "Noida",
         "Delhi"]  # fmt: skip
FILTERS = {"title_keywords": TITLES, "locations": INDIA}

BOARDS = [
    ("greenhouse", "druva", "Druva"),
    ("greenhouse", "groww", "Groww"),
    ("greenhouse", "razorpaysoftwareprivatelimited", "Razorpay"),
    ("greenhouse", "rubrik", "Rubrik"),
    ("lever", "cred", "CRED"),
    ("lever", "meesho", "Meesho"),
    ("lever", "mindtickle", "Mindtickle"),
    ("lever", "paytm", "Paytm"),
    ("lever", "zeta", "Zeta"),
]


class Command(BaseCommand):
    help = "Add public job boards of companies hiring software engineers in India. Existing sources are kept."

    def handle(self, *args, **options):
        sources = [
            (f"{collector}-{board}", name, collector, {"company": name, "board": board, **FILTERS})
            for collector, board, name in BOARDS
        ]
        # Himalayas searches by country already, and returns loosely related titles.
        search = {"queries": ["python developer", "java developer", "full stack developer", "backend engineer"],
                  "country": "IN", "title_keywords": TITLES, "locations": []}  # fmt: skip
        sources.append(("himalayas", "Himalayas", "himalayas", search))
        for slug, name, collector, config in sources:
            _, created = JobSource.objects.get_or_create(
                slug=slug, defaults={"name": name, "collector": collector, "config": config}
            )
            self.stdout.write(f"{slug}: {'added' if created else 'already there'}")
