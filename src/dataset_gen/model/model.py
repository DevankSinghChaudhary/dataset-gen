"""Codex Topic Generating Class"""

import json
import time
from pathlib import Path
from typing import Literal

from openai_codex import Codex, CodexConfig
from pydantic import BaseModel, ConfigDict, Field

from dataset_gen.auth import AuthCodex
from dataset_gen.instructs import query_instruct, topic_instruct


class NoTopicError(TypeError):
    """NoTopic Error"""


class topicsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topics: list[str] = Field(
        description="Generate varietry of topics, not single type"
    )


class queriesSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    queries: list[str] = Field(
        description="Generate Different Angles of same topic for research purpose"
    )


tschema = topicsSchema.model_json_schema()
qschema = queriesSchema.model_json_schema()
authcodex = AuthCodex()
DEFAULT = list(authcodex.models().values())[0]
state_path = Path(__file__).resolve().parent.parent / "session" / "negatives.json"
state_path.parent.mkdir(parents=True, exist_ok=True)


class Generator:
    def __init__(
        self,
        model: str = DEFAULT,
        web_search: bool = False,
    ):
        if web_search is False:
            self.web_search = web_search
            print("Web Search is False, For better result turn to True")
            for i in range(5, 0, -1):
                print(f"\rYou have {i}s to set True", end="", flush=True)
                time.sleep(1)
            print("\rContinuing without web search.")
        else:
            self.web_search = web_search
        self.model = model

        self.codex = Codex(
            config=CodexConfig(
                config_overrides=(
                    ('web_search="live"',) if web_search else ('web_search="disabled"',)
                )
            )
        )

    def _read(self) -> list | None:
        try:
            with open(state_path, "r") as file:
                topics = json.load(file)
            return topics["alr_topics"]
        except FileNotFoundError, NotADirectoryError:
            return None

    def __enter__(self):
        self.codex.__enter__()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return self.codex.__exit__(exc_type, exc_val, exc_tb)

    def generate(
        self,
        action: Literal["topic", "query"],
        _query: str | None = None,
        limit: int = 10,
        generated_topics: list | None = None,
    ):
        codex = self.codex
        if action == "topic":
            alr_topics = self._read()
            BASE, DEV, QUERY = topic_instruct(topic_state=alr_topics, limit=limit)
            thread = codex.thread_start(
                developer_instructions=DEV,
                base_instructions=BASE,
            )
            start = time.perf_counter()
            result = thread.run(
                (_query if _query else QUERY),
                model=self.model,
                output_schema=tschema,
            )
            expanded = topicsSchema.model_validate_json(result.final_response)
            end = time.perf_counter()
            elapsed = end - start
            print(f"Topic Generated: {elapsed:.2f}s")

            if alr_topics:
                print(f"Previous Topic Negatives: {len(alr_topics)}")
                print(f"Session Topic Negatives: {len(expanded.topics)}")

                alr_topics.extend(expanded.topics)
                print(
                    f"Total Topic Negatives: {len(alr_topics)}",
                    f"\nAccess Topic Negatives: {state_path}",
                )
            else:
                alr_topics = expanded.topics

            with open(state_path, "w", encoding="utf-8") as file:
                json.dump({"alr_topics": alr_topics}, file, indent=4)

            return expanded.topics

        if action == "query" and generated_topics:
            topics_and_queries = []
            self.count = 0
            for topic in generated_topics:
                tq = {}
                queries = []
                self.count += 1
                BASE, DEV, QUERY = query_instruct(limit=limit, topic=topic)
                thread = codex.thread_start(
                    developer_instructions=DEV,
                    base_instructions=BASE,
                )
                start = time.perf_counter()
                result = thread.run(
                    (_query if _query else QUERY),
                    model=self.model,
                    output_schema=qschema,
                )
                expanded = queriesSchema.model_validate_json(result.final_response)
                end = time.perf_counter()
                elapsed = end - start
                print(
                    f"Queries Generated: {elapsed:.2f}s | {self.count}/{len(generated_topics)}"
                )
                queries.extend(expanded.queries)
                tq["topic"] = topic
                tq["queries"] = queries
                topics_and_queries.append(tq)
            return topics_and_queries
        else:
            raise NoTopicError("Supply list of topics before running queries agent")
