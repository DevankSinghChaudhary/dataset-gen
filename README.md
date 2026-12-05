# Dataset Generator

A Human-in-the-Loop (HIL) data generation system for collecting real-world browser interaction data to develop and improve specialized browser navigation and research models.

## What is Dataset Generator?

Dataset Generator is an independent project within the [Evident](https://www.github.com/devanksinghchaudhary/evident) ecosystem, designed to generate high-quality datasets through real-world browser exploration and human decision-making.

The primary objective is to collect data that teaches models how to navigate webpages, identify useful information, distinguish relevant resources from irrelevant ones, and make appropriate decisions while conducting research.

Rather than depending on synthetic data or using AI-generated decisions as the primary source of training labels, Dataset Generator uses humans to evaluate webpages and make navigation decisions. Browser automation handles repetitive browsing and data collection, while humans provide the judgment required to create meaningful training examples.

In simple terms, the system observes what a browser sees, asks a human what should happen next, and collects both the observation and the resulting decision as training data.

## How to use it?

```python
from dataset_gen.auth import AuthCodex
from dataset_gen.browser import JsonlRecorder, browser_loop
from dataset_gen.model import Generator
from dataset_gen.urls import search_urls

authcodex = AuthCodex()
authcodex.authenticate()


def main():
    with Generator(web_search=True) as generator:
        topics = generator.generate(action="topic")
        queries = generator.generate(action="query", generated_topics=topics)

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
```

This is raw example, in future updates I will shorten the Python API needs or further more I will introduce dataset-gen as official python library.  
So, anyone can use the dataset-gen more efficiently. Until then wait for updates or [CONTRIBUTE](./CONTRIBUTION.md "Contribution Guidelines") in the project

## How Will It Achieve Its Goal?

The system starts with a research objective and a collection of URLs. Browser automation visits these URLs and presents the resulting webpages for human evaluation.

Depending on the collection mode, humans can either control navigation directly or evaluate webpages opened automatically by the system.

Every human decision contributes to the dataset. Relevant webpages, irrelevant webpages, selected links, skipped pages, and navigation choices all provide different kinds of information that can help train specialized models.

The goal is not simply to collect a large number of webpages. It is to collect meaningful examples that connect a research objective with the browser state, available choices, human decision, and resulting outcome.

## Collection Modes

Dataset Generator is designed around two primary collection modes.

### HIL Mode A: Human-Guided Navigation

In this mode, humans directly guide browser navigation.

The system receives a URL, opens the webpage, and presents it to the human. The human examines the webpage and decides whether it is relevant to the research objective.

If the webpage is irrelevant, the human can skip it. The system captures the webpage and its associated information as an example of what should be avoided.

If the webpage is relevant, the human can continue exploring it, select useful links, navigate to other pages, scroll through content, or return to previous pages.

The browser records the observations and decisions throughout the process.

This mode focuses on collecting actual human navigation demonstrations. It teaches models not only what relevant webpages look like, but also how humans decide which actions to take while researching.

### HIL Mode B: Automated Exploration with Human Classification

Mode B focuses on increasing data collection throughput by automating webpage exploration.

The system starts with a URL, opens the webpage, discovers its available links, and builds a collection of additional URLs to explore. Browser automation then visits these URLs without requiring the human to manually navigate between every page.

As each webpage is opened, the human evaluates it and classifies it as relevant or irrelevant to the research objective.

Relevant webpages contribute positive examples, while irrelevant webpages contribute negative examples.

This mode reduces the amount of manual navigation required and allows humans to focus primarily on evaluating webpages rather than operating the browser.

Unlike Mode A, this mode primarily generates webpage relevance data rather than direct human navigation demonstrations.

## Why Human-in-the-Loop?

Browser navigation involves decisions that cannot always be evaluated through simple deterministic rules.

A webpage may load successfully but contain no useful information. A link may appear unrelated but lead to an important resource. A page may be relevant to one research objective and irrelevant to another.

Human evaluation provides contextual judgment that basic automation cannot reliably reproduce.

It also avoids making an external AI model a mandatory dependency for generating training labels. This makes the collection process independent of paid inference services and allows data generation to continue using browser automation and human participation.

The intention is to prioritize annotation quality and decision correctness over raw collection speed.

## Two Complementary Approaches

Both modes serve different purposes and are intended to complement each other.

**Mode A** produces human-guided navigation examples, capturing how a person explores webpages and chooses actions in pursuit of a research objective.

**Mode B** produces webpage relevance examples at a potentially higher throughput, allowing the system to explore more URLs while humans classify the resulting webpages.

Together, they provide two important perspectives for training browser navigation systems: how to choose actions and how to recognize useful resources.

## Intended Use

The generated datasets are primarily intended for the development of [Evident's](https://www.github.com/devanksinghchaudhary/evident) specialized browser navigation and research models.

Potential applications include learning navigation decisions, identifying relevant webpages, prioritizing useful links, avoiding irrelevant resources, and improving research-oriented browser automation.

Dataset Generator is intended to remain independent of any particular model or AI provider. Its purpose is to create the real-world, human-annotated data that future models can learn from.

## Core Philosophy

The objective is to build a reusable source of human-annotated browser interaction data, where the quality of the collected decisions matters more than simply maximizing the number of examples.
