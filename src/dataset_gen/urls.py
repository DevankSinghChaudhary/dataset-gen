import os

from dotenv import load_dotenv
from tinyfish import TinyFish

load_dotenv()


def search_urls(query: str):
    client = TinyFish(api_key=os.environ["TINYFISH_API"])
    response = client.search.query(
        query=query,
        domain_type="research_paper",
    )
    urls = [r.url for r in response.results if r.url and r.url.strip()]
    return list(dict.fromkeys(urls))
