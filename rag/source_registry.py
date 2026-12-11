
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class KnowledgeSource:

    source_id: str
    name: str
    url: str
    category: str
    allowed_hosts: tuple[str, ...]
    refresh_hours: int
    max_download_bytes: int


class SourceRegistry:

    def __init__(self):

        self.sources = {}

    def register(self, source):

        if source.source_id in self.sources:
            raise ValueError("Duplicate source ID")

        if not self.is_allowed(source, source.url):
            raise ValueError("Invalid source URL")

        self.sources[source.source_id] = source

    def get_source(self, source_id):

        return self.sources.get(source_id)

    def list_sources(self):

        return list(self.sources.values())

    def get_by_category(self, category):

        return [
            source
            for source in self.sources.values()
            if source.category == category
        ]

    @staticmethod
    def is_allowed(source, url):

        try:
            parsed = urlsplit(url)

            return (
                parsed.scheme == "https"
                and parsed.hostname in source.allowed_hosts
                and parsed.username is None
                and parsed.password is None
                and parsed.port in (None, 443)
            )

        except ValueError:
            return False


registry = SourceRegistry()

registry.register(
    KnowledgeSource(
        source_id="flipkart_seller_faq",
        name="Flipkart Seller Hub registration FAQ",
        url="https://seller.flipkart.com/faq",
        category="marketplace",
        allowed_hosts=("seller.flipkart.com",),
        refresh_hours=168,
        max_download_bytes=5 * 1024 * 1024,
    )
)


registry.register(
    KnowledgeSource(
        source_id="amazon_karigar",
        name="Amazon Karigar registration FAQ",
        url="https://sell.amazon.in/grow-your-business/amazon-karigar",
        category="marketplace",
        allowed_hosts=("sell.amazon.in",),
        refresh_hours=168,
        max_download_bytes=5 * 1024 * 1024,
    )
)


registry.register(
    KnowledgeSource(
        source_id="pm_vishwakarma",
        name="PM Vishwakarma",
        url="https://pmvishwakarma.gov.in/",
        category="government_scheme",
        allowed_hosts=("pmvishwakarma.gov.in",),
        refresh_hours=24,
        max_download_bytes=2 * 1024 * 1024
    )
)


registry.register(
    KnowledgeSource(
        source_id="indian_handicrafts",
        name="Development Commissioner Handicrafts",
        url="https://www.handicrafts.nic.in/",
        category="artisan_knowledge",
        allowed_hosts=(
            "www.handicrafts.nic.in",
            "handicrafts.nic.in"
        ),
        refresh_hours=720,
        max_download_bytes=2 * 1024 * 1024
    )
)

registry.register(
    KnowledgeSource(
        source_id="pm_vishwakarma_faq",
        name="Ministry of MSME - PM Vishwakarma FAQ",
        url=(
            "https://ideas.msme.gov.in/Ministry-of-MSME/"
            "skills%2Cloan%2Ccredit_guarantee%2C"
            "PM-atmnirbhar-Economic-Package%2C"
            "eligibility_criteria%2Cguidelines_Schemes/"
            "query_questions_FAQs.htm"
        ),
        category="government_scheme",
        allowed_hosts=(
            "ideas.msme.gov.in",
            "www.ideas.msme.gov.in"
        ),
        refresh_hours=168,
        max_download_bytes=5 * 1024 * 1024
    )
)
registry.register(
    KnowledgeSource(
        source_id="pm_vishwakarma_pib",
        name="PIB - PM Vishwakarma Scheme",
        url=(
            "https://www.pib.gov.in/PressNoteDetails.aspx"
            "?ModuleId=3&NoteId=159998&lang=1&reg=20"
        ),
        category="government_scheme",
        allowed_hosts=(
            "www.pib.gov.in",
            "pib.gov.in"
        ),
        refresh_hours=168,
        max_download_bytes=5 * 1024 * 1024
    )
)
