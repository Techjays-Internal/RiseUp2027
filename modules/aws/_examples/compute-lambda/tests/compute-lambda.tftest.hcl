# End-to-end: deploy the function behind the HTTP API, then call the API and check the response.
# On the emulator the API is reached through local_invoke_url; on AWS use api_endpoint.
run "deploy" {
  command = apply

  assert {
    condition     = output.function_name == "agc-fn"
    error_message = "function name is wrong"
  }
  assert {
    condition     = length(output.api_endpoint) > 0
    error_message = "API endpoint missing"
  }
}

run "invoke_through_api" {
  command = apply

  module {
    source = "./tests/probe"
  }

  variables {
    url = "${run.deploy.local_invoke_url}/hello"
  }

  assert {
    condition     = data.http.probe.status_code == 200
    error_message = "API did not return 200"
  }
  assert {
    condition     = jsondecode(data.http.probe.response_body).message == "hello from infra-pilot"
    error_message = "unexpected response body from the function"
  }
}
