"""Codex Queries Generating Class For Topic"""

from openai_codex import Codex, CodexConfig
from pydantic import BaseModel, ConfigDict, Field

from dataset_gen.auth import AuthCodex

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

        def generate(self, _query: str = "", limit: int = 10) -> list:
            pass
