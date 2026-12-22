# Persistent mode in the Responses API

```python
from openai import OpenAI
client = OpenAI()

response = client.responses.create(
    model="gpt-6.3-astra",
    background=True,                      # long runs belong in the background
    tools=[{"type": "clock"}],            # required for Persistent
    reasoning={"experimental": {"persistent": {"deadline": "24h"}}},
    # no "effort": pick effort OR persistent, never both
    input="Schedule an 11-week season for 12 teams. Each team plays once a week "
          "and faces every other team once. Balance home and away games. "
          "End with a check of every constraint.",
)
```

- `deadline` accepts `"24h"`.
- Time in the background queue counts toward the deadline.
- A tool result returned after the deadline gets HTTP 400; the response ends `incomplete` with `reasoning_deadline_exceeded`.
- Steering over WebSockets (`ws.response.steer(previous_response_id, input)`) doesn't extend the deadline. To renew it, append a `configuration_update` item with the persistent setting again.
- Not supported with Persistent: the Conversations API, `truncation`, multi-agent in the Responses API.

Source: developers.openai.com/api/docs/guides/persistent-reasoning (read 2026-12-12).
