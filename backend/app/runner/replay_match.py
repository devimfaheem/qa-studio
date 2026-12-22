"""Stricter element matching for replay.

browser-use tries EXACT hash before XPATH. Look-alike siblings with no attributes (e.g. two
bare <label>s in a form) share a hash, so replay can hit the wrong one -- in a real run it typed
the password into the email field. When the hash is ambiguous, the recorded xpath decides;
if that's ambiguous too, return None so the step fails and the LLM heals it instead of guessing.
"""


def install(agent) -> None:
    original = agent._update_action_indices

    async def update(historical, action, state):
        sm = state.dom_state.selector_map if state and state.dom_state else None
        if historical is not None and sm:
            same = [i for i, e in sm.items() if e.element_hash == historical.element_hash]
            if len(same) > 1:
                by_xpath = [i for i in same if historical.x_path and sm[i].xpath == historical.x_path]
                if len(by_xpath) != 1:
                    return None
                action.set_index(by_xpath[0])
                return action
        return await original(historical, action, state)

    agent._update_action_indices = update
