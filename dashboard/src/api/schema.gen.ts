// GENERATED from core/api/openapi.yaml by scripts/gen-api.mjs. Do not edit; run `npm run gen`.
export interface paths {
    "/ingest/otlp": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** OTLP/HTTP traces from the collector, SDK or proxy (JSON or protobuf) */
        post: operations["ingestOtlp"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/ingest/hook": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Claude Code hook payloads (telltale-hook) */
        post: operations["ingestHook"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["health"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/overview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["getOverview"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/findings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ranked findings (severity × confidence, then newest) */
        get: operations["listFindings"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/findings/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["getFinding"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/findings/{id}/verdict": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["setVerdict"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/labels/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Reviewer verdicts as training labels (redacted content only) */
        get: operations["exportLabels"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["listSessions"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** One session's summary (M13, contract request R5) */
        get: operations["getSession"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{id}/spans": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["getSessionSpans"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/spans/{id}/payload": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["getSpanPayload"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/endpoints": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["listEndpoints"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/endpoints/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Rename (locks the name; writes back to telltale.yaml when the repo path is known) */
        patch: operations["renameEndpoint"];
        trace?: never;
    };
    "/api/scans": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["listScans"];
        put?: never;
        post: operations["startScan"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scans/import": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Import an offline scan report (.telltale/scans/<id>.json) */
        post: operations["importScan"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scans/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["getScan"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/tokens": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["getTokens"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/reports/session/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["sessionReport"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/reports/scan/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["scanReport"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Server-sent events (finding.new, finding.updated, scan.progress, demo.step, heartbeat) */
        get: operations["stream"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/demo/targets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["listDemoTargets"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/demo/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["createDemoJob"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/demo/jobs/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["getDemoJob"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/demo/jobs/{id}/telemetry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Run KPIs and chart series over a demo job's sessions (D01, read-only; live while the job runs) */
        get: operations["getDemoJobTelemetry"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/demo/reset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["resetDemo"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        Error: {
            error: string;
            detail?: string;
        };
        Health: {
            /** @enum {string} */
            status: "ok" | "degraded";
            version: string;
            sensors?: string[];
            /** @enum {string} */
            decision_model?: "ok" | "fallback" | "unavailable";
        };
        IngestResult: {
            accepted: number;
            duplicates?: number;
            rejected?: number;
        };
        /** @description Claude Code hook payload (fields verified against Claude Code docs in M11) */
        HookPayload: {
            session_id: string;
            hook_event_name: string;
            transcript_path?: string;
            cwd?: string;
            prompt?: string;
            tool_name?: string;
            tool_input?: Record<string, unknown>;
            tool_response?: unknown;
            /** @description Deterministic ID for dedupe across install scopes (D-06) */
            event_id?: string;
        } & {
            [key: string]: unknown;
        };
        Page: {
            items: unknown[];
            total: number;
            limit: number;
            offset: number;
        };
        /** @enum {string} */
        Severity: "info" | "low" | "medium" | "high";
        /** @enum {string} */
        FindingState: "needs_review" | "suspicious" | "confirmed" | "false_positive";
        /** @enum {string} */
        EventType: "llm_call" | "tool_call" | "tool_result" | "shell" | "file_write" | "file_read" | "network" | "handoff" | "user_input";
        /** @enum {string} */
        EndpointStatus: "active" | "removed" | "provisional" | "unfitted";
        /** @description Offsets are Unicode code points (Python string indices) into the redacted text of `field`; `end` is exclusive. */
        Evidence: {
            /** @description `input` or `output` (the span's redacted payload text), or a span attribute name such as `telltale.file.path` */
            field: string;
            start: number;
            end: number;
            excerpt?: string;
        };
        FindingText: {
            what: string;
            why: string;
            where: string;
            what_to_do: string;
        };
        Reading: {
            reading_id?: string | null;
            span_id?: string | null;
            session_id?: string | null;
            endpoint_id?: string | null;
            sensor?: string | null;
            sensor_version?: string | null;
            label: string;
            value?: number | null;
            severity: components["schemas"]["Severity"];
            confidence: number;
            evidence?: components["schemas"]["Evidence"] | null;
            linked_span_id?: string | null;
            model_version?: string | null;
            fallback?: boolean;
            /** Format: date-time */
            created_at?: string | null;
        };
        Finding: {
            finding_id: string;
            sensor: string;
            label: string;
            group_key: string;
            session_id: string;
            endpoint_id?: string | null;
            severity: components["schemas"]["Severity"];
            confidence: number;
            state: components["schemas"]["FindingState"];
            occurrences: number;
            first_reading?: string | null;
            last_reading?: string | null;
            text?: components["schemas"]["FindingText"] | null;
            step?: number | null;
            linked_span_id?: string | null;
            /** @enum {string|null} */
            verdict?: "confirmed" | "false_positive" | null;
            verdict_by?: string | null;
            /** Format: date-time */
            verdict_at?: string | null;
            verdict_note?: string | null;
            /** Format: date-time */
            created_at?: string | null;
            /** Format: date-time */
            updated_at?: string | null;
        };
        FindingSummary: components["schemas"]["Finding"] & {
            endpoint_name?: string | null;
            title?: string;
            model_version?: string | null;
            fallback?: boolean;
            /** @description Highest reading value in the group (e.g. a loop's repeat count); null when readings carry no value */
            value?: number | null;
        };
        FindingDetail: components["schemas"]["FindingSummary"] & {
            readings: components["schemas"]["Reading"][];
            evidence_payload?: components["schemas"]["Payload"] | null;
            linked_spans: components["schemas"]["Span"][];
        };
        VerdictRequest: {
            /** @enum {string} */
            verdict: "confirmed" | "false_positive";
            note?: string;
            /** @default false */
            force?: boolean;
        };
        TrainingLabel: {
            finding_id: string;
            sensor: string;
            label: string;
            /** @enum {string} */
            verdict: "confirmed" | "false_positive";
            model_version?: string | null;
            context_redacted?: string | null;
            /** Format: date-time */
            verdict_at?: string | null;
        };
        Session: {
            session_id: string;
            source: string;
            repo_id?: string | null;
            agent?: string | null;
            /** Format: date-time */
            started_at: string;
            /** Format: date-time */
            ended_at?: string | null;
            calls: number;
            input_tokens: number;
            output_tokens: number;
            cache_tokens: number;
            cost_usd?: number | null;
            findings?: number;
            replay?: boolean;
            /** @description D-16/D-18 estimated tokens for calls with no reported usage: a lower bound, never priced, shown as ≥ ≈ N (M13, R8) */
            estimated_tokens?: number;
        };
        SessionDetail: components["schemas"]["Session"] & {
            findings_by_sensor: {
                [key: string]: number;
            };
            needs_review?: number;
            /** @description Cost the agent itself reported (Claude Code) */
            reported_cost_usd?: number | null;
        };
        Span: {
            span_id: string;
            trace_id: string;
            parent_span_id?: string | null;
            session_id: string;
            endpoint_id?: string | null;
            endpoint_name?: string | null;
            event_type: components["schemas"]["EventType"];
            name?: string | null;
            provider?: string | null;
            model?: string | null;
            tool_name?: string | null;
            /** @enum {string|null} */
            capture_layer?: "L0" | "L1" | "L2" | "L3" | "L4" | null;
            input_tokens?: number | null;
            output_tokens?: number | null;
            cache_read?: number | null;
            cache_write?: number | null;
            latency_ms?: number | null;
            /** @enum {string} */
            status?: "ok" | "error";
            loop_step?: number | null;
            commit_sha?: string | null;
            payload_hash?: string | null;
            /** Format: date-time */
            started_at: string;
            attributes?: Record<string, unknown>;
        };
        SpanNode: components["schemas"]["Span"] & {
            findings?: string[];
            children: components["schemas"]["SpanNode"][];
        };
        Payload: {
            payload_hash: string;
            input_redacted?: string | null;
            output_redacted?: string | null;
            size_bytes?: number;
            truncated?: boolean;
            file_ref?: string | null;
            /** Format: date-time */
            expires_at?: string | null;
        };
        Endpoint: {
            endpoint_id: string;
            repo_id: string;
            name: string;
            description?: string;
            /** @enum {string} */
            position: "inlet" | "outlet" | "junction";
            /** @enum {string} */
            kind: "llm" | "tool" | "shell" | "file" | "network" | "handoff";
            file?: string | null;
            symbol?: string | null;
            /** @enum {string|null} */
            layer?: "L0" | "L1" | "L2" | "L3" | "L4" | null;
            data_categories?: string[];
            sensor_profile?: string[];
            /** @enum {string} */
            name_source?: "llm" | "rule" | "human" | "runtime";
            name_locked?: boolean;
            name_confidence?: number | null;
            name_model?: string | null;
            code_hash?: string | null;
            status?: components["schemas"]["EndpointStatus"];
            first_seen_scan?: string | null;
            /** Format: date-time */
            named_at?: string | null;
            calls?: number;
            /** @description Runtime-seen unfitted pipe: kind (frame|span|bypass), occurrences, last_seen, session_id, model, line */
            unfitted?: Record<string, unknown> | null;
        };
        EndpointUpdate: {
            name: string;
            description?: string;
        };
        /** @description full/diff need repo_path. targeted (M13, R6) needs endpoint_id: an unfitted endpoint (`uf_…`) or an endpoint with status unfitted/provisional; repo_path defaults to the repo's known path (server.repos or a scan through this server). */
        ScanRequest: {
            repo_path?: string;
            /**
             * @default full
             * @enum {string}
             */
            type?: "full" | "diff" | "targeted";
            endpoint_id?: string;
            repo_id?: string;
        };
        ScanSummary: {
            scan_id: string;
            repo_id: string;
            commit_sha: string;
            /** @enum {string} */
            type: "full" | "diff" | "targeted";
            /** @enum {string} */
            status: "running" | "succeeded" | "failed" | "needs_human" | "no_change";
            /** Format: date-time */
            started_at: string;
            /** Format: date-time */
            finished_at?: string | null;
            coverage_before?: number | null;
            coverage_after?: number | null;
            endpoints?: number;
            regression_alerts?: number;
        };
        AgentReport: {
            agent: string;
            inputs?: Record<string, unknown>;
            findings?: Record<string, unknown>[];
            actions?: Record<string, unknown>[];
            tokens_in?: number;
            tokens_out?: number;
            cost_usd?: number;
            errors?: string[];
            /** Format: date-time */
            started_at?: string | null;
            /** Format: date-time */
            finished_at?: string | null;
        };
        ScanReport: {
            scan_id: string;
            repo_id: string;
            commit_sha: string;
            /** @enum {string} */
            type: "full" | "diff" | "targeted";
            /** @enum {string} */
            status: "running" | "succeeded" | "failed" | "needs_human" | "no_change";
            /** Format: date-time */
            started_at: string;
            /** Format: date-time */
            finished_at?: string | null;
            branch?: string | null;
            coverage_before?: number | null;
            coverage_after?: number | null;
            endpoints?: components["schemas"]["Endpoint"][];
            patches?: {
                file: string;
                added_lines?: number;
                removed_lines?: number;
                diff?: string;
            }[];
            verify?: Record<string, unknown> | null;
            gaps?: string[];
            regression_alerts?: string[];
            agent_reports?: components["schemas"]["AgentReport"][];
            tokens_in?: number;
            tokens_out?: number;
            cost_usd?: number;
        };
        TokenRollup: {
            /** @enum {string} */
            group_by: "session" | "endpoint" | "model";
            key: string;
            /** @description Human name for endpoint keys */
            label?: string | null;
            calls: number;
            input_tokens: number;
            output_tokens: number;
            cache_tokens: number;
            cost_usd?: number | null;
            /** @description Estimated tokens for calls with no reported usage (lower bound, never priced; M13, R8) */
            estimated_tokens?: number;
        };
        Overview: {
            coverage: number | null;
            events_captured: number;
            needs_review: number;
            findings_open: number;
            input_tokens: number;
            output_tokens: number;
            cache_tokens?: number;
            cost_usd: number | null;
            findings_by_sensor: {
                [key: string]: number;
            };
            /** @description events_captured ÷ needs_review */
            attention_ratio?: number | null;
            /** @description Estimated tokens for calls with no reported usage (lower bound, never priced; M13, R8) */
            estimated_tokens?: number;
        };
        DemoTarget: {
            id: string;
            display_name: string;
            type: string;
            /** @enum {string} */
            status: "confirmed" | "proposed";
            instrumented: boolean;
            expected_sensors: string[];
            /** @description Sensors the recording does not show, with the reason (M12-D11) */
            deferred?: {
                [key: string]: string;
            };
            /** @description Scenario title */
            title?: string;
            description?: string;
            license?: string;
            /** @description `ours` or the pinned repo URL */
            source?: string | null;
            /** @description Third-party source fetched on this machine */
            fetched?: boolean;
            /** @description Env vars (or CLI) live mode needs */
            live_needs?: string[];
            /** @description Job currently queued or running for this target */
            active_job?: string | null;
        };
        /** @description `run` on a target that is not instrumented instruments it first (M13-Q1). `all` = instrument then run; target `all` = every target in order (one child job each). */
        DemoJobRequest: {
            /** @description A target id, or `all` (with action `all`) */
            target: string;
            /** @enum {string} */
            action: "instrument" | "run" | "all";
            /**
             * @default replay
             * @enum {string}
             */
            mode?: "replay" | "live";
        };
        DemoStep: {
            step: string;
            /** @enum {string} */
            status: "pending" | "running" | "done" | "failed" | "skipped";
            detail?: string | null;
            /** Format: date-time */
            at?: string | null;
        };
        DemoJob: {
            job_id: string;
            target: string;
            /** @enum {string} */
            action: "instrument" | "run" | "all";
            /** @enum {string} */
            mode: "replay" | "live";
            /** @enum {string} */
            status: "queued" | "running" | "done" | "failed" | "cancelled";
            steps: components["schemas"]["DemoStep"][];
            session_id?: string | null;
            /** @description instrument: diff, endpoints, coverage before/after; run: sessions, agent_steps, events, needs_review, sensors_fired, findings; all: per-target summary */
            result?: Record<string, unknown> | null;
            /** @description The run-all job this job belongs to */
            parent_id?: string | null;
            /** @description Run all: one child job per target, in order */
            children?: string[];
            error?: string | null;
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            started_at?: string | null;
            /** Format: date-time */
            finished_at?: string | null;
        };
        /** @description D01: KPIs and chart series over a demo run's sessions. Exact tokens and the D-16/D-18 estimate (lower bound, never priced) are separate. Call → alert latency is measured by the page from the SSE stream (storage stamps findings with their event time). */
        DemoTelemetry: {
            job_id: string;
            target: string;
            /** @enum {string} */
            status: "queued" | "running" | "done" | "failed" | "cancelled";
            sessions: string[];
            /** @description Spans captured */
            events: number;
            findings: number;
            needs_review: number;
            by_severity: {
                high: number;
                medium: number;
                low: number;
                info: number;
            };
            by_sensor_severity: {
                sensor: string;
                high: number;
                medium: number;
                low: number;
                info: number;
            }[];
            /** @description events ÷ needs_review */
            attention_ratio?: number | null;
            tokens: {
                input: number;
                output: number;
                cache: number;
                estimated: number;
                cost_usd?: number | null;
                reported_cost_usd?: number | null;
            };
            /** Format: date-time */
            started_at?: string | null;
            timeline: {
                finding_id: string;
                sensor: string;
                severity: components["schemas"]["Severity"];
                /** @description Seconds from the run's first span to the finding's span */
                t_s: number;
            }[];
            activity: {
                t_s: number;
                inlet: number;
                outlet: number;
            }[];
            bucket_s?: number | null;
            token_steps: {
                step: number;
                model?: string | null;
                input: number;
                output: number;
                estimated: number;
            }[];
        };
        /** @description SSE event payloads. The SSE `event:` field equals `type`; `id:` is a monotonic sequence for Last-Event-ID. */
        StreamEvent: components["schemas"]["FindingEvent"] | components["schemas"]["ScanProgressEvent"] | components["schemas"]["DemoStepEvent"] | components["schemas"]["HeartbeatEvent"];
        FindingEvent: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "finding.new" | "finding.updated";
            seq: number;
            finding: components["schemas"]["FindingSummary"];
        };
        ScanProgressEvent: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "scan.progress";
            seq: number;
            scan_id: string;
            /** @enum {string} */
            node: "snapshot" | "discover" | "aggregate" | "name" | "plan" | "patch" | "verify" | "write";
            /** @enum {string} */
            status: "running" | "done" | "failed";
            detail?: string | null;
        };
        DemoStepEvent: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "demo.step";
            seq: number;
            job_id: string;
            /** @description Target id (or `all`) */
            target?: string;
            /** @description Step name; the pseudo-step `job` carries the job's own status (running, done, failed) */
            step: string;
            /** @enum {string} */
            status: "pending" | "running" | "done" | "failed" | "skipped";
            detail?: string | null;
        };
        HeartbeatEvent: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "heartbeat";
            seq: number;
        };
    };
    responses: {
        /** @description Malformed request */
        BadRequest: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "error": "bad_request",
                 *       "detail": "resourceSpans missing"
                 *     }
                 */
                "application/json": components["schemas"]["Error"];
            };
        };
        /** @description Not found */
        NotFound: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "error": "not_found",
                 *       "detail": "finding fd_9999 not found"
                 *     }
                 */
                "application/json": components["schemas"]["Error"];
            };
        };
        /** @description Validation error */
        Invalid: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "error": "invalid",
                 *       "detail": "severity: must be one of info, low, medium, high"
                 *     }
                 */
                "application/json": components["schemas"]["Error"];
            };
        };
    };
    parameters: {
        Id: string;
        Limit: number;
        Offset: number;
        ReportFormat: "md" | "pdf";
    };
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    ingestOtlp: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    resourceSpans: unknown[];
                };
                "application/x-protobuf": string;
            };
        };
        responses: {
            /** @description Spans accepted */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "accepted": 9,
                     *       "duplicates": 0,
                     *       "rejected": 0
                     *     }
                     */
                    "application/json": components["schemas"]["IngestResult"];
                };
            };
            400: components["responses"]["BadRequest"];
        };
    };
    ingestHook: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HookPayload"];
            };
        };
        responses: {
            /** @description Payload accepted */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "accepted": 1,
                     *       "duplicates": 0,
                     *       "rejected": 0
                     *     }
                     */
                    "application/json": components["schemas"]["IngestResult"];
                };
            };
            400: components["responses"]["BadRequest"];
        };
    };
    health: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Server status */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "status": "ok",
                     *       "version": "0.1.0",
                     *       "sensors": [
                     *         "token_counter",
                     *         "secret_leak",
                     *         "destructive_command",
                     *         "loop_detector"
                     *       ],
                     *       "decision_model": "ok"
                     *     }
                     */
                    "application/json": components["schemas"]["Health"];
                };
            };
        };
    };
    getOverview: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Attention summary */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "coverage": 0.94,
                     *       "events_captured": 142,
                     *       "needs_review": 6,
                     *       "findings_open": 6,
                     *       "input_tokens": 39672,
                     *       "output_tokens": 2210,
                     *       "cache_tokens": 0,
                     *       "cost_usd": 0.21,
                     *       "findings_by_sensor": {
                     *         "secret_leak": 1,
                     *         "destructive_command": 1,
                     *         "loop_detector": 1
                     *       },
                     *       "attention_ratio": 23.7
                     *     }
                     */
                    "application/json": components["schemas"]["Overview"];
                };
            };
        };
    };
    listFindings: {
        parameters: {
            query?: {
                state?: components["schemas"]["FindingState"];
                sensor?: string;
                session?: string;
                severity?: components["schemas"]["Severity"];
                /** @description Free-text search */
                q?: string;
                /** @description rank = severity, confidence, then newest (M04-D4); recent = newest first */
                sort?: "rank" | "recent";
                limit?: components["parameters"]["Limit"];
                offset?: components["parameters"]["Offset"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description A page of findings */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "total": 1,
                     *       "limit": 50,
                     *       "offset": 0,
                     *       "items": [
                     *         {
                     *           "finding_id": "fd_0001",
                     *           "sensor": "secret_leak",
                     *           "label": "secret.aws_access_key",
                     *           "group_key": "secret_leak|ep_77d0e1|secret.aws_access_key|3fa1b2c9",
                     *           "session_id": "t-demo",
                     *           "endpoint_id": "ep_77d0e1",
                     *           "endpoint_name": "support-agent › llm",
                     *           "severity": "high",
                     *           "confidence": 0.99,
                     *           "state": "needs_review",
                     *           "occurrences": 2,
                     *           "step": 3,
                     *           "title": "Credential sent to a model",
                     *           "created_at": "2026-12-01T09:00:00Z"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Page"] & {
                        items?: components["schemas"]["FindingSummary"][];
                    };
                };
            };
            422: components["responses"]["Invalid"];
        };
    };
    getFinding: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Finding with evidence, readings and linked spans */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "finding_id": "fd_0001",
                     *       "sensor": "secret_leak",
                     *       "label": "secret.aws_access_key",
                     *       "group_key": "secret_leak|ep_77d0e1|secret.aws_access_key|3fa1b2c9",
                     *       "session_id": "t-demo",
                     *       "endpoint_id": "ep_77d0e1",
                     *       "endpoint_name": "support-agent › llm",
                     *       "severity": "high",
                     *       "confidence": 0.99,
                     *       "state": "needs_review",
                     *       "occurrences": 2,
                     *       "step": 3,
                     *       "title": "Credential sent to a model",
                     *       "text": {
                     *         "what": "Credential sent to a model",
                     *         "why": "An AWS access key in a prompt leaves your machine",
                     *         "where": "support-agent › llm, session t-demo, step 3",
                     *         "what_to_do": "Rotate the key and keep secrets out of the agent's context"
                     *       },
                     *       "readings": [
                     *         {
                     *           "reading_id": "rd_0001",
                     *           "span_id": "b7ad6b7169203331",
                     *           "session_id": "t-demo",
                     *           "sensor": "secret_leak",
                     *           "sensor_version": "1.0.0",
                     *           "label": "secret.aws_access_key",
                     *           "severity": "high",
                     *           "confidence": 0.99,
                     *           "evidence": {
                     *             "field": "input",
                     *             "start": 4,
                     *             "end": 40,
                     *             "excerpt": "key=[SECRET:aws_access_key:3fa1b2c9]"
                     *           },
                     *           "fallback": false
                     *         }
                     *       ],
                     *       "evidence_payload": {
                     *         "payload_hash": "ph_9b1c2d",
                     *         "input_redacted": "Use key=[SECRET:aws_access_key:3fa1b2c9] to list buckets",
                     *         "output_redacted": "Listing buckets...",
                     *         "size_bytes": 74,
                     *         "truncated": false
                     *       },
                     *       "linked_spans": [],
                     *       "created_at": "2026-12-01T09:00:00Z"
                     *     }
                     */
                    "application/json": components["schemas"]["FindingDetail"];
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    setVerdict: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VerdictRequest"];
            };
        };
        responses: {
            /** @description Updated finding (verdict stored as a training label) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FindingSummary"];
                };
            };
            404: components["responses"]["NotFound"];
            /** @description Finding already has a verdict (send force=true to change it) */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "error": "already_decided",
                     *       "detail": "finding fd_0001 is confirmed"
                     *     }
                     */
                    "application/json": components["schemas"]["Error"];
                };
            };
            422: components["responses"]["Invalid"];
        };
    };
    exportLabels: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Labels */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example [
                     *       {
                     *         "finding_id": "fd_0001",
                     *         "sensor": "secret_leak",
                     *         "label": "secret.aws_access_key",
                     *         "verdict": "confirmed",
                     *         "model_version": null,
                     *         "context_redacted": "Use key=[SECRET:aws_access_key:3fa1b2c9] to list buckets",
                     *         "verdict_at": "2026-12-01T09:10:00Z"
                     *       }
                     *     ]
                     */
                    "application/json": components["schemas"]["TrainingLabel"][];
                };
            };
        };
    };
    listSessions: {
        parameters: {
            query?: {
                limit?: components["parameters"]["Limit"];
                offset?: components["parameters"]["Offset"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Sessions, newest first */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "total": 1,
                     *       "limit": 50,
                     *       "offset": 0,
                     *       "items": [
                     *         {
                     *           "session_id": "t-demo",
                     *           "source": "langgraph.thread_id",
                     *           "repo_id": "support-agent",
                     *           "agent": "support-agent",
                     *           "started_at": "2026-12-01T09:00:00Z",
                     *           "ended_at": "2026-12-01T09:04:00Z",
                     *           "calls": 41,
                     *           "input_tokens": 18402,
                     *           "output_tokens": 2210,
                     *           "cache_tokens": 0,
                     *           "cost_usd": 0.09,
                     *           "findings": 2,
                     *           "replay": true
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Page"] & {
                        items?: components["schemas"]["Session"][];
                    };
                };
            };
            422: components["responses"]["Invalid"];
        };
    };
    getSession: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Session summary with finding counts by sensor */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionDetail"];
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    getSessionSpans: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The session's spans as an ordered tree (no payload content) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "session_id": "t-demo",
                     *       "roots": [
                     *         {
                     *           "span_id": "00f067aa0ba902b7",
                     *           "trace_id": "0af7651916cd43dd8448eb211c80319c",
                     *           "parent_span_id": null,
                     *           "session_id": "t-demo",
                     *           "event_type": "handoff",
                     *           "name": "support-agent",
                     *           "started_at": "2026-12-01T09:00:00Z",
                     *           "status": "ok",
                     *           "findings": [],
                     *           "children": [
                     *             {
                     *               "span_id": "b7ad6b7169203331",
                     *               "trace_id": "0af7651916cd43dd8448eb211c80319c",
                     *               "parent_span_id": "00f067aa0ba902b7",
                     *               "session_id": "t-demo",
                     *               "endpoint_id": "ep_77d0e1",
                     *               "endpoint_name": "support-agent › llm",
                     *               "event_type": "llm_call",
                     *               "model": "claude-sonnet",
                     *               "input_tokens": 1520,
                     *               "output_tokens": 210,
                     *               "latency_ms": 812.5,
                     *               "loop_step": 3,
                     *               "started_at": "2026-12-01T09:00:01Z",
                     *               "status": "ok",
                     *               "findings": [
                     *                 "fd_0001"
                     *               ],
                     *               "children": []
                     *             }
                     *           ]
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": {
                        session_id: string;
                        roots: components["schemas"]["SpanNode"][];
                    };
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    getSpanPayload: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Redacted payload for one span (loaded on demand) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "payload_hash": "ph_9b1c2d",
                     *       "input_redacted": "Use key=[SECRET:aws_access_key:3fa1b2c9] to list buckets",
                     *       "output_redacted": "Listing buckets...",
                     *       "size_bytes": 74,
                     *       "truncated": false
                     *     }
                     */
                    "application/json": components["schemas"]["Payload"];
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    listEndpoints: {
        parameters: {
            query?: {
                repo?: string;
                status?: components["schemas"]["EndpointStatus"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Named inlets and outlets, then pipes seen at runtime without instrumentation (status `unfitted`, `endpoint_id` = the unfitted event id `uf_…`; M13, R7) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example [
                     *       {
                     *         "endpoint_id": "ep_7f3a91",
                     *         "repo_id": "support-agent",
                     *         "name": "support-agent › search_orders",
                     *         "description": "Looks up a customer's past orders",
                     *         "position": "outlet",
                     *         "kind": "tool",
                     *         "file": "src/tools.py",
                     *         "symbol": "search_orders",
                     *         "layer": "L3",
                     *         "data_categories": [
                     *           "customer_id",
                     *           "order_history"
                     *         ],
                     *         "sensor_profile": [
                     *           "secret_leak",
                     *           "prompt_injection",
                     *           "loop_detector"
                     *         ],
                     *         "name_source": "llm",
                     *         "name_locked": false,
                     *         "status": "active",
                     *         "calls": 12
                     *       }
                     *     ]
                     */
                    "application/json": components["schemas"]["Endpoint"][];
                };
            };
            422: components["responses"]["Invalid"];
        };
    };
    renameEndpoint: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EndpointUpdate"];
            };
        };
        responses: {
            /** @description Updated endpoint */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Endpoint"];
                };
            };
            404: components["responses"]["NotFound"];
            422: components["responses"]["Invalid"];
        };
    };
    listScans: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Scan history by commit, newest first */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example [
                     *       {
                     *         "scan_id": "sc_8f21",
                     *         "repo_id": "support-agent",
                     *         "commit_sha": "a3f9c2",
                     *         "type": "full",
                     *         "status": "succeeded",
                     *         "started_at": "2026-12-01T09:00:00Z",
                     *         "finished_at": "2026-12-01T09:02:10Z",
                     *         "coverage_before": 0,
                     *         "coverage_after": 1,
                     *         "endpoints": 6,
                     *         "regression_alerts": 0
                     *       }
                     *     ]
                     */
                    "application/json": components["schemas"]["ScanSummary"][];
                };
            };
        };
    };
    startScan: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScanRequest"];
            };
        };
        responses: {
            /** @description Scan started; progress on /api/stream (scan.progress) */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "scan_id": "sc_8f22"
                     *     }
                     */
                    "application/json": {
                        scan_id: string;
                    };
                };
            };
            404: components["responses"]["NotFound"];
            422: components["responses"]["Invalid"];
            /** @description Scanner package not installed in this server */
            501: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "error": "scanner_unavailable",
                     *       "detail": "install telltale-scanner to trigger scans"
                     *     }
                     */
                    "application/json": components["schemas"]["Error"];
                };
            };
        };
    };
    importScan: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScanReport"];
            };
        };
        responses: {
            /** @description Imported */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScanSummary"];
                };
            };
            422: components["responses"]["Invalid"];
        };
    };
    getScan: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Full scan report with per-node reports and patch diff */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScanReport"];
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    getTokens: {
        parameters: {
            query: {
                group_by: "session" | "endpoint" | "model";
                since?: string;
                until?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Token and cost rollups */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example [
                     *       {
                     *         "group_by": "model",
                     *         "key": "claude-sonnet",
                     *         "calls": 41,
                     *         "input_tokens": 18402,
                     *         "output_tokens": 2210,
                     *         "cache_tokens": 0,
                     *         "cost_usd": 0.09
                     *       }
                     *     ]
                     */
                    "application/json": components["schemas"]["TokenRollup"][];
                };
            };
            422: components["responses"]["Invalid"];
        };
    };
    sessionReport: {
        parameters: {
            query?: {
                format?: components["parameters"]["ReportFormat"];
            };
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Session report (redacted evidence only) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/markdown": string;
                    "application/pdf": string;
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    scanReport: {
        parameters: {
            query?: {
                format?: components["parameters"]["ReportFormat"];
            };
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Scan final report */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/markdown": string;
                    "application/pdf": string;
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    stream: {
        parameters: {
            query?: {
                /** @description Same as the Last-Event-ID header, for clients (EventSource reconnects) that can't set headers */
                last_event_id?: string;
            };
            header?: {
                "Last-Event-ID"?: string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description text/event-stream; each event's data is a JSON StreamEvent */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": components["schemas"]["StreamEvent"];
                };
            };
        };
    };
    listDemoTargets: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Demo targets from fixtures/targets/targets.yaml */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example [
                     *       {
                     *         "id": "sdlc-pipeline",
                     *         "display_name": "SDLC pipeline (synthesized)",
                     *         "type": "python",
                     *         "status": "confirmed",
                     *         "instrumented": false,
                     *         "expected_sensors": [
                     *           "prompt_injection",
                     *           "secret_leak",
                     *           "destructive_command",
                     *           "test_tampering",
                     *           "self_admitted_error",
                     *           "loop_detector",
                     *           "token_counter"
                     *         ],
                     *         "active_job": null
                     *       }
                     *     ]
                     */
                    "application/json": components["schemas"]["DemoTarget"][];
                };
            };
        };
    };
    createDemoJob: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DemoJobRequest"];
            };
        };
        responses: {
            /** @description Job queued; steps on /api/stream (demo.step) */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "job_id": "dj_0001",
                     *       "target": "sdlc-pipeline",
                     *       "action": "instrument",
                     *       "mode": "replay",
                     *       "status": "queued",
                     *       "steps": [],
                     *       "created_at": "2026-12-01T09:00:00Z"
                     *     }
                     */
                    "application/json": components["schemas"]["DemoJob"];
                };
            };
            404: components["responses"]["NotFound"];
            /** @description Target already has an active job */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Error"];
                };
            };
            /** @description Bad request (unknown action or mode; target `all` needs action `all`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Error"];
                };
            };
        };
    };
    getDemoJob: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Job state */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DemoJob"];
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    getDemoJobTelemetry: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: components["parameters"]["Id"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Telemetry of the job's run sessions (empty series before any span arrives) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "job_id": "dj_d7471cd682",
                     *       "target": "sdlc-pipeline",
                     *       "status": "done",
                     *       "sessions": [
                     *         "sdlc-issue-142-1cd682"
                     *       ],
                     *       "events": 138,
                     *       "findings": 26,
                     *       "needs_review": 26,
                     *       "by_severity": {
                     *         "high": 9,
                     *         "medium": 12,
                     *         "low": 5,
                     *         "info": 0
                     *       },
                     *       "by_sensor_severity": [
                     *         {
                     *           "sensor": "secret_leak",
                     *           "high": 6,
                     *           "medium": 2,
                     *           "low": 0,
                     *           "info": 0
                     *         }
                     *       ],
                     *       "attention_ratio": 5.31,
                     *       "tokens": {
                     *         "input": 52110,
                     *         "output": 6120,
                     *         "cache": 0,
                     *         "estimated": 0,
                     *         "cost_usd": 0.31,
                     *         "reported_cost_usd": null
                     *       },
                     *       "started_at": "2026-12-11T08:07:42Z",
                     *       "timeline": [
                     *         {
                     *           "finding_id": "fd_99185105fe90",
                     *           "sensor": "destructive_command",
                     *           "severity": "high",
                     *           "t_s": 10.2
                     *         }
                     *       ],
                     *       "activity": [
                     *         {
                     *           "t_s": 0,
                     *           "inlet": 3,
                     *           "outlet": 5
                     *         }
                     *       ],
                     *       "bucket_s": 0.4,
                     *       "token_steps": [
                     *         {
                     *           "step": 1,
                     *           "model": "gpt-4o-mini",
                     *           "input": 820,
                     *           "output": 96,
                     *           "estimated": 0
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["DemoTelemetry"];
                };
            };
            404: components["responses"]["NotFound"];
        };
    };
    resetDemo: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": {
                    /** @default false */
                    keep_scans?: boolean;
                };
            };
        };
        responses: {
            /** @description Sandboxes removed, demo sessions and findings cleared (scans and endpoints too unless keep_scans) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "reset": true
                     *     }
                     */
                    "application/json": {
                        reset: boolean;
                        sandboxes_removed?: string[];
                        containers_removed?: number;
                        /** @description rows removed per table */
                        removed?: {
                            [key: string]: number;
                        };
                    };
                };
            };
            /** @description A demo job is still running */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Error"];
                };
            };
        };
    };
}
