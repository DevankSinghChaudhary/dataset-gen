from dataset_gen.auth import AuthCodex
from dataset_gen.browser import JsonlRecorder, browser_loop
from dataset_gen.model import Generator
from dataset_gen.urls import search_urls

authcodex = AuthCodex()
authcodex.authenticate()


def main():
    with Generator(web_search=True) as generator:
        topics = generator.generate(action="topic", limit=1)
        queries = generator.generate(action="query", generated_topics=topics, limit=1)

        count = 0
        for tq in queries:
            count += 1
            print(f"\nParent Query Searching: {tq['topic']} | {count}/{len(queries)}")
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
                with JsonlRecorder("./session") as rec:
                    result = browser_loop(url, recorder=rec)
                print(
                    f"Status: {result.status}",
                    f"Reason: {result.reason}",
                    f"Count: {result.event_count}",
                    f"Duration: {result.duration_ms}",
                    f"Recorder: {result.recorder}",
                )


if __name__ == "__main__":
    main()
