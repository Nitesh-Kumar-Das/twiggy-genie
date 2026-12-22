from app.agent.loop import complete_steps

CALL = {"role": "assistant", "content": None, "tool_calls": [{"id": "a"}, {"id": "b"}]}
USER = {"role": "user", "content": "one dosa"}


def result(call_id: str) -> dict:
    return {"role": "tool", "tool_call_id": call_id, "content": "{}"}


def test_complete_steps_drops_a_tool_batch_cut_off_midway() -> None:
    assert complete_steps([USER, CALL, result("a")]) == [USER]


def test_complete_steps_keeps_finished_batches_and_replies() -> None:
    done = [USER, CALL, result("a"), result("b")]
    assert complete_steps(done) == done
    assert complete_steps([USER]) == [USER]
