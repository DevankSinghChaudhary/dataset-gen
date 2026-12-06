from dataset_gen.auth import AuthCodex
from dataset_gen.browser import JsonlRecorder, browser_loop
from dataset_gen.model import Generator
from dataset_gen.urls import search_urls


class DataSet:
    def __init__(
        self,
        session_dir: str = "./session",
        topic_limit: int = 10,
        query_limit: int = 10,
        web_search: bool = False,
    ):
        self.session_dir = session_dir
        self.topic_limit = topic_limit
        self.query_limit = query_limit
        self.web_search = web_search

    def __enter__(self):
        authcodex = AuthCodex()
        authcodex.authenticate()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type:
            print(f"DataSet exiting: {exc_value}")
        else:
            print("DataSet exiting, work completed")

    def run(self):
        with Generator(web_search=self.web_search) as generator:
            topics = generator.generate(action="topic", limit=self.topic_limit)
            queries = generator.generate(
                action="query", generated_topics=topics, limit=self.query_limit
            )

            count = 0
            for tq in queries:
                count += 1
                print(
                    f"\nParent Query Searching: {tq['topic']} | {count}/{len(queries)}"
                )
                s_count = 0
                print(f"Recieved: {len(tq['queries'])}")
                for query in tq["queries"]:
                    s_count += 1
                    print(
                        f"Child Query Searching: {query} | {s_count}/{len(tq['queries'])}"
                    )
                    urls = search_urls(query=query)
                    tq.update({"urls": urls})

            for tq in queries:
                for url in tq["urls"]:
                    with JsonlRecorder(self.session_dir) as rec:
                        result = browser_loop(url, recorder=rec)
                    print(
                        f"Status: {result.status}",
                        f"Reason: {result.reason}",
                        f"Count: {result.event_count}",
                        f"Duration: {result.duration_ms}",
                        f"Recorder: {result.recorder}",
                    )


with DataSet(
    session_dir="./session", topic_limit=2, query_limit=2, web_search=True
) as dataset:
    dataset.run()
