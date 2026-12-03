"""Codex Topic Generating Class"""

import json
import time
from pathlib import Path

from openai_codex import Codex, CodexConfig
from pydantic import BaseModel, ConfigDict, Field

from dataset_gen.auth import AuthCodex
from dataset_gen.instructs import topic_instruct


class topicsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topics: list[str] = Field(
        description="Generate varietry of topics, not single type"
    )


schema = topicsSchema.model_json_schema()
codex = Codex()
authcodex = AuthCodex()
DEFAULT = list(authcodex.models().values())[0]
state_path = f"{Path(__file__).resolve().parent}/state.json"


class Topic:
    def __init__(
        self,
        model: str = DEFAULT,
        web_search: bool = False,
    ):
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
            with open("./state.json", "r") as file:
                topics = json.load(file)
                return topics["alr_topics"]
        except FileNotFoundError:
            return None

    def generate(self, _query: str = "", limit: int = 10):
        alr_topics = self._read()
        TOPIC_BASE_INSTRUCT, TOPIC_DEV_INSTRUCT, TOPIC_QUERY = topic_instruct(
            topic_state=alr_topics, limit=limit
        )
        with self.codex as codex:
            thread = codex.thread_start(
                developer_instructions=f"{TOPIC_DEV_INSTRUCT}{limit}",
                base_instructions=TOPIC_BASE_INSTRUCT,
            )
            start = time.perf_counter()
            result = thread.run(
                (_query if _query else TOPIC_QUERY),
                model=self.model,
                output_schema=schema,
            )
            expanded = topicsSchema.model_validate_json(result.final_response)
            end = time.perf_counter()
            enlapsed = end - start
            print(f"Topic Generated: {enlapsed:.2f}s")

            if alr_topics:
                print(f"Previous Topic Negatives: {len(alr_topics)}")
                print(f"Session Topic Negatives: {len(expanded.topics)}")

                alr_topics.extend(expanded.topics)
                print(
                    f"Total Topic Negatives: {len(alr_topics)}",
                    f"Access Topic Negatives: {state_path}",
                )
            else:
                alr_topics = expanded.topics
            with open(state_path, "w", encoding="utf-8") as file:
                json.dump({"alr_topics": alr_topics}, file, indent=4)

            return alr_topics
