from django.core.management.base import BaseCommand

from apps.jobs.models import JobSource
from apps.jobs.normalize import source_slug

TITLES = ["software", "engineer", "developer", "backend", "back end", "back-end", "full stack", "fullstack",
          "full-stack", "sde", "programmer"]  # fmt: skip
INDIA = ["India", "Bengaluru", "Bangalore", "Pune", "Mumbai", "Hyderabad", "Chennai", "Gurugram", "Gurgaon", "Noida",
         "Delhi"]  # fmt: skip
FILTERS = {"title_keywords": TITLES, "locations": INDIA}

BOARDS = [
    ("greenhouse", "6sense", "6sense"),
    ("greenhouse", "airbnb", "Airbnb"),
    ("greenhouse", "alphasense", "AlphaSense"),
    ("greenhouse", "bitgo", "BitGo"),
    ("greenhouse", "celonis", "Celonis"),
    ("greenhouse", "cloudsek", "CloudSEK"),
    ("greenhouse", "coinbase", "Coinbase"),
    ("greenhouse", "commvault", "Commvault"),
    ("greenhouse", "crunchyroll", "Crunchyroll"),
    ("greenhouse", "databricks", "Databricks"),
    ("greenhouse", "druva", "Druva"),
    ("greenhouse", "fivetran", "Fivetran"),
    ("greenhouse", "gitlab", "GitLab"),
    ("greenhouse", "glance", "Glance"),
    ("greenhouse", "gleanwork", "Glean"),
    ("greenhouse", "gravitonresearchcapital", "Graviton Research Capital"),
    ("greenhouse", "groww", "Groww"),
    ("greenhouse", "hackerrank", "HackerRank"),
    ("greenhouse", "harnessinc", "Harness"),
    ("greenhouse", "highradius", "HighRadius"),
    ("greenhouse", "imc", "IMC Trading"),
    ("greenhouse", "inmobi", "InMobi"),
    ("greenhouse", "jfrog", "JFrog"),
    ("greenhouse", "mongodb", "MongoDB"),
    ("greenhouse", "netskope", "Netskope"),
    ("greenhouse", "newrelic", "New Relic"),
    ("greenhouse", "observeai", "Observe.AI"),
    ("greenhouse", "okta", "Okta"),
    ("greenhouse", "payoneer", "Payoneer"),
    ("greenhouse", "project44", "project44"),
    ("greenhouse", "purestorage", "Everpure"),
    ("greenhouse", "razorpaysoftwareprivatelimited", "Razorpay"),
    ("greenhouse", "roku", "Roku"),
    ("greenhouse", "rubrik", "Rubrik"),
    ("greenhouse", "samsara", "Samsara"),
    ("greenhouse", "sentinellabs", "SentinelOne"),
    ("greenhouse", "sigmoid", "Sigmoid"),
    ("greenhouse", "singlestore", "SingleStore"),
    ("greenhouse", "smartsheet", "Smartsheet"),
    ("greenhouse", "squarepointcapital", "Squarepoint Capital"),
    ("greenhouse", "stripe", "Stripe"),
    ("greenhouse", "sumologic", "Sumo Logic"),
    ("greenhouse", "tide", "Tide"),
    ("greenhouse", "toast", "Toast"),
    ("greenhouse", "towerresearchcapital", "Tower Research Capital"),
    ("greenhouse", "truecaller", "Truecaller"),
    ("greenhouse", "truefoundry", "TrueFoundry"),
    ("greenhouse", "twilio", "Twilio"),
    ("greenhouse", "yugabyte", "Yugabyte"),
    ("greenhouse", "zenoti", "Zenoti"),
    ("greenhouse", "zoominfo", "ZoomInfo"),
    ("greenhouse", "zscaler", "Zscaler"),
    ("greenhouse", "zuora", "Zuora"),
    ("lever", "acceldata", "Acceldata"),
    ("lever", "cred", "CRED"),
    ("lever", "entrata", "Entrata"),
    ("lever", "fampay", "FamPay"),
    ("lever", "gohighlevel", "HighLevel"),
    ("lever", "jumpcloud", "JumpCloud"),
    ("lever", "meesho", "Meesho"),
    ("lever", "mindtickle", "Mindtickle"),
    ("lever", "netomi", "Netomi"),
    ("lever", "nium", "Nium"),
    ("lever", "outreach", "Outreach"),
    ("lever", "paytm", "Paytm"),
    ("lever", "safe", "Safe Security"),
    ("lever", "saviynt", "Saviynt"),
    ("lever", "sysdig", "Sysdig"),
    ("lever", "tala", "Tala"),
    ("lever", "veeva", "Veeva"),
    ("lever", "zeta", "Zeta"),
    ("ashby", "airbound", "Airbound"),
    ("ashby", "airwallex", "Airwallex"),
    ("ashby", "atlan", "Atlan"),
    ("ashby", "cerebras", "Cerebras"),
    ("ashby", "clickhouse", "ClickHouse"),
    ("ashby", "commure", "Commure"),
    ("ashby", "ema", "Ema"),
    ("ashby", "harvey", "Harvey"),
    ("ashby", "kong", "Kong"),
    ("ashby", "lyzr", "Lyzr"),
    ("ashby", "openai", "OpenAI"),
    ("ashby", "redis", "Redis"),
    ("ashby", "sardine", "Sardine"),
    ("ashby", "sarvam", "Sarvam AI"),
    ("ashby", "signoz", "SigNoz"),
    ("ashby", "smallest", "Smallest.ai"),
    ("ashby", "snowflake", "Snowflake"),
    ("ashby", "tekion", "Tekion"),
    ("ashby", "zapier", "Zapier"),
    ("smartrecruiters", "Experian", "Experian"),
    ("smartrecruiters", "Freshworks", "Freshworks"),
    ("smartrecruiters", "Ixigo", "ixigo"),
    ("smartrecruiters", "Swiggy", "Swiggy"),
    ("smartrecruiters", "Wise", "Wise"),
    ("workday", "accenture.wd103/AccentureCareers", "Accenture"),
    ("workday", "amgen.wd1/Careers", "Amgen"),
    ("workday", "barclays.wd3/External_Career_Site_Barclays", "Barclays"),
    ("workday", "gevernova.wd5/Vernova_ExternalSite", "GE Vernova"),
    ("workday", "ms.wd5/External", "Morgan Stanley"),
    ("workday", "salesforce.wd12/External_Career_Site", "Salesforce"),
    ("workday", "spgi.wd5/SPGI_Careers", "S&P Global"),
    ("workday", "visa.wd5/Visa", "Visa"),
    ("workday", "warnerbros.wd5/global", "Warner Bros. Discovery"),
    ("workday", "wf.wd1/WellsFargoJobs", "Wells Fargo"),
    ("oracle", "egug.fa.us2/CX_1", "American Express"),
    ("oracle", "hdpc.fa.us2/LateralHiring", "Goldman Sachs"),
    ("oracle", "ibqbjb.fa.ocs/CX_1", "Honeywell"),
    ("oracle", "jpmc.fa/CX_1001", "JPMorgan Chase"),
    ("eightfold", "microsoft", "Microsoft"),
    ("eightfold", "qualcomm", "Qualcomm"),
    ("rippling", "rippling", "Rippling"),
]


def _board_config(collector, board, name):
    config = {"company": name, "board": board, **FILTERS}
    if collector in ("smartrecruiters", "oracle", "eightfold"):
        config["country"] = "IN"  # Asks only for jobs in India, which is much faster.
    if collector == "eightfold" or name == "Accenture":
        config["search"] = "software engineer"  # Only part of these long lists is read, so ask for the right part.
    return config


class Command(BaseCommand):
    help = "Add public job boards of companies hiring software engineers in India. Existing sources are kept."

    def handle(self, *args, **options):
        sources = [
            (source_slug(collector, board), name, collector, _board_config(collector, board, name))
            for collector, board, name in BOARDS
        ]
        # Himalayas searches by country already, and returns loosely related titles.
        search = {"queries": ["python developer", "java developer", "full stack developer", "backend engineer"],
                  "country": "IN", "title_keywords": TITLES, "locations": []}  # fmt: skip
        sources.append(("himalayas", "Himalayas", "himalayas", search))
        amazon = {"queries": ["software"], "country": "IN", **FILTERS}
        sources.append(("amazon", "Amazon", "amazon", amazon))
        for slug, name, collector, config in sources:
            _, created = JobSource.objects.get_or_create(
                slug=slug, defaults={"name": name, "collector": collector, "config": config}
            )
            self.stdout.write(f"{slug}: {'added' if created else 'already there'}")
