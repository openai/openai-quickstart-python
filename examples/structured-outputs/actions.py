"""Extract a checklist from notes and refine it over multiple turns."""

from openai import OpenAI
from openai.types.responses import ResponseInputParam
from pydantic import BaseModel, ValidationError

from quickstart.api import ChatError, answer, append_output, model
from quickstart.cli import run_chat


class ActionItem(BaseModel):
    task: str
    owner: str | None


class Checklist(BaseModel):
    items: list[ActionItem]


def reply(client: OpenAI, turn: ResponseInputParam) -> str:
    try:
        response = client.responses.parse(
            model=model(),
            instructions=(
                "Extract action items from the user's notes. Apply follow-up edits "
                "to the checklist. Use null for an unspecified owner and an empty "
                "list when there are no tasks. Do not invent assignments."
            ),
            input=turn,
            text_format=Checklist,
            store=False,
            include=["reasoning.encrypted_content"],
        )
    except ValidationError as error:
        raise ChatError("Could not parse the checklist. Please try again.") from error

    append_output(turn, response)
    checklist = response.output_parsed
    if checklist is None:
        # A refusal is a message outside the requested schema.
        return answer(response)
    if not checklist.items:
        return "No action items."
    return "\n".join(
        f"- [ ] {item.task} ({item.owner or 'Unassigned'})" for item in checklist.items
    )


if __name__ == "__main__":
    run_chat(reply)
