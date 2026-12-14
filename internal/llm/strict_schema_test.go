package llm

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"reflect"
	"testing"
)

// TestStrictSchemaMakesOptionalFieldsNullable: every object requires all of its properties and
// forbids others; a field that was optional accepts null; required fields keep their type.
func TestStrictSchemaMakesOptionalFieldsNullable(t *testing.T) {
	in := `{"type":"object","required":["root_cause"],"properties":{
	  "root_cause":{"type":"string"},
	  "confidence":{"type":"number"},
	  "runbook_id":{"enum":["a","b"]},
	  "evidence":{"type":"array","items":{"type":"object","required":["fact"],"properties":{"fact":{"type":"string"},"ref":{"type":"string"}}}}}}`
	var s any
	if err := json.Unmarshal([]byte(in), &s); err != nil {
		t.Fatal(err)
	}
	got := strictSchema(s).(map[string]any)
	if !allRequired(got) {
		t.Fatalf("strict schema still has optional fields: %v", got)
	}
	if got["additionalProperties"] != false {
		t.Fatalf("additionalProperties = %v", got["additionalProperties"])
	}
	p := got["properties"].(map[string]any)
	if !reflect.DeepEqual(p["root_cause"], map[string]any{"type": "string"}) {
		t.Errorf("required field changed: %v", p["root_cause"])
	}
	if !reflect.DeepEqual(p["confidence"].(map[string]any)["type"], []any{"number", "null"}) {
		t.Errorf("optional field not nullable: %v", p["confidence"])
	}
	if _, ok := p["runbook_id"].(map[string]any)["anyOf"]; !ok {
		t.Errorf("optional enum without type not wrapped in anyOf: %v", p["runbook_id"])
	}
	item := p["evidence"].(map[string]any)["items"].(map[string]any)
	if item["additionalProperties"] != false || len(item["required"].([]any)) != 2 {
		t.Errorf("nested object not strict: %v", item)
	}
	// The input is not modified.
	var again any
	_ = json.Unmarshal([]byte(in), &again)
	if !reflect.DeepEqual(s, again) {
		t.Error("strictSchema modified its input")
	}
}

// TestOpenAICompatibleSendsStrictSchemaAndDropsNulls: the request carries the strict schema, and a
// null for an optional field is removed from the answer.
func TestOpenAICompatibleSendsStrictSchemaAndDropsNulls(t *testing.T) {
	var sent map[string]any
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_ = json.NewDecoder(r.Body).Decode(&sent)
		_, _ = w.Write([]byte(`{"model":"codex","choices":[{"finish_reason":"stop","message":{"content":"{\"root_cause\":\"x\",\"confidence\":null,\"evidence\":[{\"fact\":\"f\",\"ref\":null}]}"}}]}`))
	}))
	defer srv.Close()
	o := &OpenAICompatible{BaseURL: srv.URL + "/v1", Model: "codex"}
	schema := `{"type":"object","required":["root_cause"],"properties":{"root_cause":{"type":"string"},"confidence":{"type":"number"},"evidence":{"type":"array","items":{"type":"object","required":["fact"],"properties":{"fact":{"type":"string"},"ref":{"type":"string"}}}}}}`
	resp, err := o.Complete(context.Background(), Request{System: "s", Prompt: "p", Schema: json.RawMessage(schema)})
	if err != nil {
		t.Fatal(err)
	}
	js := sent["response_format"].(map[string]any)["json_schema"].(map[string]any)
	if js["strict"] != true || !allRequired(js["schema"]) {
		t.Fatalf("request schema not strict: %v", js)
	}
	if string(resp.JSON) != `{"evidence":[{"fact":"f"}],"root_cause":"x"}` {
		t.Fatalf("nulls not dropped: %s", resp.JSON)
	}
}
