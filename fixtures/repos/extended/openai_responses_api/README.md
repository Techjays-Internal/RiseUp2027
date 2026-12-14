# ticket-classifier

Classifies support tickets with the OpenAI Responses API (`client.responses.create`). The
model may call a `get_customer_tier` function tool; the result goes back as a
`function_call_output` item chained with `previous_response_id`.

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
