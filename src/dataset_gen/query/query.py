"""Codex Queries Generating Class For Topic"""

import time

from openai_codex import Codex, CodexConfig
from pydantic import BaseModel, ConfigDict, Field

from dataset_gen.auth import AuthCodex
from dataset_gen.instructs import query_instruct

authcodex = AuthCodex()
DEFAULT = list(authcodex.models().values())[0]


class querySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    queries: list[str] = Field(
        description="Generate Different Angles of same topic for research purpose"
    )


schema = querySchema.model_json_schema()


class Query:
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

        def generate(self, _query: str | None, limit: int = 10):

            BASE, DEV, QUERY = query_instruct(limit=limit)
            with self.codex as codex:
                thread = codex.thread_start(
                    developer_instructions=DEV,
                    base_instructions=BASE,
                )
                start = time.perf_counter()
                result = thread.run(
                    (_query if _query else QUERY),
                    model=self.model,
                    output_schema=schema,
                )
            expanded = querySchema.model_validate_json(result.final_response)
            end = time.perf_counter()
            enlapsed = end - start
            print(f"Topic Generated: {enlapsed:.2f}s")

            return expanded.queries
