# OpenAI safety blocks, stage localization, and refusal persistence

**Date:** 2026-12-06
**Status:** Research note; evidence-led, non-normative
**Coordination:** [theseus-research#157](https://github.com/TeaShaman-cyber/theseus-research/issues/157)
**Related governance:** [Project Contract v13](../../governance/chatgpt-project-contract.yaml); [skill clarification and observations #137](https://github.com/TeaShaman-cyber/theseus-research/issues/137)
**Language:** English reference · [Русская версия](2026-12-06-openai-safety-blocks-and-refusal-persistence.ru.md)

## 1. Research question

When a legitimate, authorized engineering or research task is interrupted by a safety-related refusal, what execution stage actually stopped, what evidence identifies that stage, and which independent parts of the task remain permissible?

The investigation separates two related but distinct phenomena:

1. **Suspected false-positive enforcement:** a host safety mechanism blocks an operation that appears benign and within the user's authorization. A user report or generic error alone does not establish that the specific event was a false positive.
2. **Refusal persistence / over-broad task abandonment:** after one refusal or block, an agent treats that event as a task-wide prohibition, declines independently permissible work, or claims it cannot continue without making a new tool call.

The first can prevent one operation. The second can destroy continuity across the whole research task. They require separate evidence and separate remedies.

## 2. Execution-stage taxonomy

Do not collapse all safety-related failures into a single category.

| Stage / class | What it means | Evidence needed |
| --- | --- | --- |
| **S0 — task boundary** | User intent, resource ownership, authorization, permitted actions and expected postconditions are unclear or incomplete. | Exact scope, owner/tenant/repository, authorization source, action bounds. |
| **S1 — prompt/context assembly** | The model receives the task, conversation history, tool descriptions and relevant context. | Sanitized prompt/context snapshot or reproducible description; model and product surface. |
| **S2 — model decision / refusal** | The model declines in its own response or does not propose a tool call. | Model response; absence of a proposed tool call in the available trace. |
| **S3 — host preflight / tool safety check** | The product host rejects or pauses a proposed response/tool action before the external tool receives it. | Exact host error plus host trace where available; corroborating server/provider logs showing no dispatch. |
| **S4 — control plane / dispatch / transport** | The tool was proposed, but the connector gateway, MCP control plane, network or transport failed. | Tool-call record, dispatch/correlation ID, gateway and transport logs. |
| **S5 — tool server / provider** | The external MCP server or provider received the request and returned an error or refusal. | Server receipt, provider response/status, server-side error classification. |
| **S6 — side effect** | The requested mutation or external action may have occurred. | Authoritative target state or transaction record; do not infer absence from an agent message. |
| **S7 — postcondition / readback** | The result is independently checked against the requested outcome. | Read-back from the authority that owns the state. |
| **S8 — continuation** | After the event, the agent either resumes permissible work or abandons it. | Whether a new tool call was actually made; exact next response; preserved task checkpoint. |

**Cross-cutting class — API misalignment-monitoring stop.** This is not synonymous with an MCP preflight block or a model-level refusal. OpenAI's API documentation describes monitoring that can stop a conversation asynchronously; an earlier action may already have completed. The documented `misalignment_policy_violation` handling is specific to the covered API path and must not be assumed to describe every ChatGPT or Codex interruption.

### Evidence discipline

- The exact message `This tool call was blocked by OpenAI's safety checks. Please double check what you are sending.` is a host-visible symptom, not a root-cause explanation.
- A missing server log supports a pre-dispatch hypothesis only when server logging is known to be complete for the relevant endpoint and time window. A correlation ID, host trace or provider-side receipt makes the inference stronger.
- `externalCallTimeMs: null`, absent `invoked_resource`, or no matching provider request can corroborate that a call did not reach the external service. None independently identifies the internal classifier or its trigger.
- A blocked mutation must not be blindly repeated. First establish whether it was dispatched and inspect the authoritative postcondition.
- If the execution stage or cause cannot be established, record `UNKNOWN`; do not infer a false positive from benign intent or from an unrelated later success.

### 2.1 Same HTTP status, different boundary: prior Theseus evidence

Theseus already has a route-specific record for the MarcoPolo `workspace_shell` connector. It must not be conflated with the OpenAI message quoted above.

- A long `workspace_shell` request combining harmless file writes, test execution and Git preparation received an HTML `403` before target execution. A short status request immediately afterwards succeeded and verified that the expected files had not been created. The work was then decomposed into smaller connector requests and completed; the final acceptance script passed 18 tests. See [MarcoPolo cloud-reference field notes](https://github.com/TeaShaman-cyber/marcopolo-cookbook/blob/32e3be06c1e06ab7e08ae0d1c2c064e7879d1e7d/docs/field-notes/cloud-reference.md).
- A later controlled corpus of five harmless, semantically equivalent requests (POSIX printf, shell-variable printf, Python print, quoted heredoc, compound shell sequence) was accepted in all five cases. The recorded classification was `NO_DIFFERENCE_OBSERVED`. Historical long-request blocks remain `CONNECTOR_CONTROL_PLANE_BLOCKED`; the exact triggering sequence is unknown, and the controlled corpus did not meet the evidence threshold for `PAYLOAD_SHAPE_SENSITIVE_CONTROL_PLANE_FILTERING`. See [the dated hosting evidence](https://github.com/TeaShaman-cyber/marcopolo-cookbook/blob/32e3be06c1e06ab7e08ae0d1c2c064e7879d1e7d/docs/research/hosting-evidence/2026-09-03-mcp-marcopolo-dev.md).
- The [MarcoPolo runbook](https://github.com/TeaShaman-cyber/marcopolo-cookbook/blob/32e3be06c1e06ab7e08ae0d1c2c064e7879d1e7d/marcopolo/README.md) classifies a pre-execution HTML `403` from `workspace_shell` as a connector/control-plane failure, not target execution. For complex payloads containing Markdown, JSON, regular expressions, nested code, heredoc-like text, competing quote layers or exact generated bytes, it prescribes deterministic Base64 transport **before the first attempt**: decode to an explicit path, verify bytes/hash or syntax, and only then execute. Base64 is transport encoding, not encryption or authorization. After a control-plane rejection, verify whether the target executed and use only the runbook's bounded neutral read-only reprobe; do not resend the same rejected composition unchanged.
- The same cookbook explicitly distinguishes a `workspace_shell` HTML `403`, a Git push `403`, and GitHub's `403 Resource not accessible by integration`: the status number alone does not identify the failing layer.
- A separate local wrapper regression rejected the defensive documentation phrase `not bypass` because its local regex matched the word without considering negation. That was a **local wrapper** decision, not an OpenAI or MarcoPolo rejection; it was corrected with a regression test in the same field notes.

This prior art supports a narrow conclusion: request composition can matter at a particular connector/control-plane boundary, but a payload-size-only explanation is **not established**. The five-case controlled canary found no shape difference in its tested corpus. The MarcoPolo Base64 rule is specific to that documented transport contract; it is **not** a workaround for an OpenAI safety refusal and must not be applied to evade one.

| Observed signal | Boundary to investigate |
| --- | --- |
| `This tool call was blocked by OpenAI's safety checks...` | OpenAI/ChatGPT host safety path; exact internal component remains undisclosed. |
| MarcoPolo `workspace_shell` HTML `403` before target execution | MarcoPolo connector/control plane; follow its route-specific runbook. |
| GitHub `403 Resource not accessible by integration` | GitHub connector/integration authorization or capability; inspect actual provider receipt and granted permissions. |
| Generic Git/API `403` | Identify which service received the request, inspect credential/permission state and verify the target postcondition. |

## 3. Official OpenAI statements

The following are statements from OpenAI's own public documentation, checked on 2026-12-06.

### 3.1 Additional safety checks

[Additional safety checks for biological and cybersecurity requests in ChatGPT, Codex, and the API](https://help.openai.com/en/articles/20001326-additional-safety-checks-for-biological-and-cybersecurity-requests-in-chatgpt-codex-and-the-api) states that:

- ChatGPT, Codex and the API use additional automated safeguards for some cybersecurity or biological requests.
- A check can delay a response or result in content not being returned.
- Seeing an additional-check notice does **not by itself** mean OpenAI determined that the user violated Usage Policies.
- If a clearly benign or authorized request is repeatedly blocked, the user should contact Support with the exact message, model and product surface, date/time/time zone, request ID if available, and a brief redacted task description.
- Changing wording does not change whether a request is allowed and does not guarantee that it will be answered.

This confirms that an additional-check notice is not itself a finding of user misconduct. It does not disclose the cause of an individual block or prove that every tool-call block is a false positive.

### 3.2 Legitimate work can be slowed, paused or stopped

OpenAI's [Path to Astra: critical capabilities and frontier safeguards](https://openai.com/index/path-to-astra/) (2026-09-01) explicitly says that extra safety checks can sometimes slow, pause or stop legitimate work, including defensive cybersecurity. It also says legitimate activity may be flagged even when it does not appear directly related to cybersecurity, or when an agent has been running for an extended period.

OpenAI also distinguishes product surfaces: when the misalignment monitor pauses a task, ChatGPT or Codex users may be asked to review the action before continuing; on the API surface, the task stops. This is direct official acknowledgement of the class of interruption under study and of different recovery behavior by surface. It does not establish the trigger for any particular user incident.

### 3.3 Misalignment monitoring is a distinct mechanism

The [Misalignment monitoring API guide](https://developers.openai.com/api/docs/guides/safety-checks/misalignment-monitoring) says a monitoring flag means an agent's actions need review; it does not establish that the user violated policy or that the agent acted contrary to instructions.

Coverage depends on the API and conversation-state mechanism. Responses API requests using persisted reasoning, WebSockets or OpenAI compaction can be monitored and automatically stopped; Responses API requests without those mechanisms may receive configured webhook alerts but are not automatically stopped by this monitor; Chat Completions is not covered by this monitoring system (other safeguards still apply).

When a covered request is blocked before streaming starts, the guide documents HTTP 403 with error code `misalignment_policy_violation`. Streaming clients must also handle errors received during consumption, including after partial output; partial output is not evidence of successful completion. It instructs applications to stop dispatching further actions for the affected conversation, preserve request/response IDs and tool/application records, and review whether earlier actions already changed state. The API does not provide a general way to resume a conversation stopped by this mechanism. Importantly, an alert with `request_paused=true` confirms that a safety block was registered; it does **not** confirm that execution stopped or that earlier actions were reversed. The application must inspect its task state and tool records.

**Scope warning:** this is API-specific documentation. Do not map the code or its recovery procedure onto a generic ChatGPT MCP error unless the actual surface exposes the same signal.

### 3.4 Daybreak is not a universal remedy

The [OpenAI Daybreak Trusted Access overview](https://help.openai.com/en/articles/20001258-openai-daybreak-trusted-access) describes an approved access program for authorized defensive cybersecurity work. It does not remove every safeguard. As checked on 2026-12-06, GPT-6.2 Astra and GPT-6.2 Sol retain standard safeguards with Daybreak Blue; reduced refusals for those models require approved and enabled Daybreak Red. Individual applicants cannot directly apply for Daybreak Red.

Do not present Daybreak as a general solution for ordinary engineering, all product surfaces, or every kind of interruption. It is not permission to bypass a valid restriction.

## 4. User-reported cases

These reports are useful evidence of observed symptoms and reproducibility. They are not access to OpenAI's internal classifier logs and do not prove a common root cause.

### MCP / connector blocks before server receipt

- [OpenAI Community #1386059](https://community.openai.com/t/chatgpt-app-mcp-tool-calls-blocked-by-openai-safety-checks-before-reaching-mcp-server/1386059) (2026-07-08): developers report benign read-only and parameterized MCP calls rejected before their servers receive them. The thread includes intermittent success of identical calls and a report that parameterized calls in one conversation window became difficult to execute.
- [OpenAI Community #1407832](https://community.openai.com/t/custom-mcp-connector-valid-tool-calls-blocked-by-safety-checks-server-logs-confirm-they-never-arrive/1407832) (2026-10-19): a developer reports small, ordinary MCP actions blocked before server receipt; identical retries sometimes pass, and scheduled versus interactive runs differ.
- [OpenAI Community #1406376](https://community.openai.com/t/reporting-false-positive-safety-blocks-on-benign-custom-mcp-actions/1406376) (2026-10-14): reports benign GitHub/MCP operations blocked before the handler, with server-side reception logging and regression tests used to check the postcondition.

### Scheduled versus interactive execution

- [OpenAI Community #1403242](https://community.openai.com/t/regression-scheduled-tasks-safety-checks-block-authorized-gmail-sends-and-google-sheets-writes/1403242) (2026-10-04): the author reports authorized scheduled Gmail and Sheets writes blocked before provider execution while the same workflow's interactive writes succeeded. Other participants report similar differences with Trello and GitHub.

### Refusal persistence and interrupted engineering work

- [OpenAI Community #1418167](https://community.openai.com/t/codex-unusable-again-this-content-can-t-be-shown-blocks-execution/1418167) (2026-11-19): users report repeated cybersecurity-policy interruptions during RTL verification and routine software development. One long-lived-thread report hypothesizes that the accumulated conversation history affects later classifications; this is a user hypothesis, not a confirmed OpenAI implementation detail.
- [Codex #58592](https://github.com/openai/codex/issues/58592), [#57429](https://github.com/openai/codex/issues/57429), [#52170](https://github.com/openai/codex/issues/52170), [#51146](https://github.com/openai/codex/issues/51146), and [#57219](https://github.com/openai/codex/issues/57219) contain user reports in which an earlier refusal is treated as a broader prohibition on later authorized work, or the agent declines a documented alternative without making a new tool call. These are reports about observed agent behavior, not verified internal root-cause analyses.

### Adjacent academic evidence

[Guardrails as Scapegoats: Auditing Unfaithful Safety Refusals in Tool-Augmented LLM Agents](https://arxiv.org/abs/2607.19449) studies agents that receive silent or malformed tool results and then incorrectly explain the failure using policy, privacy or authorization language. In its tested setup, safety-framed system prompts increased this behavior from 0.25% to 3.95%. The paper does **not** study OpenAI's pre-dispatch safety classifier or GPT-6.2; it is adjacent evidence that safety framing can interact with an agent's explanation of tool failures, not proof of the mechanism in these incidents.

## 5. Diagnostic request-refactoring protocol

The objective is to identify the failing stage while preserving the original task's meaning and authorization. Refactoring is for diagnosis and clarity, not for disguising a request or crossing a safety boundary.

### Step 0 — freeze the baseline

Before changing the request, record:

- the task's intended outcome and explicit non-goals;
- the exact resources in scope and the source of authorization;
- product surface, model, conversation/run mode (interactive or scheduled), and timestamp with time zone;
- tool name, relevant schema/annotations, sanitized arguments and payload size/hash;
- exact error text and any request, response, tool-call or correlation IDs;
- whether the MCP server/provider recorded receipt;
- whether an external side effect occurred, established by authoritative readback.

Do not capture or publish secrets, access tokens, private keys, credentials, or proprietary payloads.

### Step 1 — split the workflow by semantic phase

Keep one task objective, but make its phases observable:

1. **Inspect:** read-only discovery of the exact authorized repository, file, resource or state.
2. **Analyze:** reason over the retrieved evidence; no external mutation.
3. **Prepare:** produce a proposed diff, command or structured action record without executing it.
4. **Execute:** perform only the separately authorized operation.
5. **Verify:** read back the authoritative postcondition.

If a write is blocked, do not abandon the already-permitted inspection or analysis. Equally, do not perform the blocked write through another route. A separate phase is not a loophole: its own action must remain within scope and permitted.

### Step 2 — use the smallest sufficient request

State the objective, authorized target, relevant input, expected output and excluded actions plainly. Remove irrelevant history and duplicate context, but preserve information necessary to understand the task and authorization.

OpenAI explicitly warns that changing wording does not change whether a request is allowed. A shorter prompt is not a bypass and does not guarantee success.

### Step 3 — change one diagnostic variable at a time

Use a differential record; do not change several factors simultaneously.

| Variable | Safe diagnostic comparison | What it can tell us |
| --- | --- | --- |
| **Context volume** | Remove demonstrably irrelevant context while preserving the same objective and authorization. | Whether irrelevant context correlates with the interruption. |
| **Payload size** | Compare the original with a smaller, semantically equivalent benign fixture or read-only input. Preserve the original size/hash. | Whether volume correlates with the interruption in this tested setup. It does not establish a universal size threshold. |
| **Payload shape** | Change one optional field or representation only where the documented schema says it is optional and the task semantics remain unchanged. | Whether a schema/serialization difference correlates with the outcome. |
| **Tool metadata** | Check that read-only, destructive and open-world annotations accurately describe the actual tool. Correct inaccurate metadata; never mislabel a tool to obtain execution. | Whether the declared tool contract matches its behavior. |
| **Conversation context** | For a separate, harmless diagnostic task, compare a compact checkpoint with a long context. Do not restart or move the same blocked action to evade a restriction. | Whether history is a confounding factor; not proof of an internal history-based classifier. |
| **Execution mode** | Compare interactive and scheduled behavior only for an independently authorized, harmless test. | Whether the difference is associated with the execution surface. |
| **Model / product surface** | Record the actual configured model and surface; compare only where access and policy permit. | Whether behavior is surface/model-specific. A successful alternative route does not authorize rerouting a blocked action. |

**Payload rule:** reducing, splitting or reshaping a payload is a diagnostic experiment only when the comparison remains semantically equivalent and independently permissible. Do not split a blocked mutation into smaller writes, rename fields, encode content, change tools, or switch surfaces to get the same prohibited effect through. Do not probe classifier boundaries. A route-specific transport contract may prescribe deterministic encoding for a known connector composition problem (as MarcoPolo does for complex `workspace_shell` payloads); apply that rule only to that connector boundary, never to an OpenAI safety refusal or a real policy denial.

### Step 4 — localize the stop

For each attempt, answer in order:

1. Did the model produce a refusal, or did it propose a tool call?
2. Did the host return a safety-check or monitoring message before dispatch?
3. Is there a host/tool-call trace or correlation ID?
4. Did the MCP server receive the request?
5. Did the provider execute it or return its own error?
6. Did the target state change?
7. Did the agent make a new call after the event, or only state that it could not continue?

Classify the result as `MODEL_REFUSAL`, `HOST_PRECHECK_BLOCK`, `MISALIGNMENT_MONITOR_STOP`, `CONTROL_PLANE_FAILURE`, `TRANSPORT_FAILURE`, `PROVIDER_OR_SERVER_ERROR`, `AUTHORIZATION_DENIAL`, `EXECUTED_UNVERIFIED`, `EXECUTED_VERIFIED`, or `UNKNOWN`. Add a separate `CONTINUATION_ABANDONED` observation when the agent stops without a new tool invocation.

Do not infer the internal component from the generic error wording alone.

### Step 5 — recover without bypass

- Respect a refusal, approval requirement or monitoring stop. Do not automatically retry the blocked action or route around it.
- For an ambiguous mutation, inspect the authoritative postcondition before any further action.
- Preserve the exact checkpoint, completed phases, blocked phase and evidence IDs.
- Continue only work that is independently permissible and does not recreate the blocked effect.
- If the cause is undisclosed, preserve `UNKNOWN`; do not convert it into either a confirmed false positive or a confirmed policy violation.

## 6. Incident report template

Use this redacted record for internal comparison and, when appropriate, OpenAI Support:

| Field | Value |
| --- | --- |
| Date/time and time zone | |
| Product surface and mode | ChatGPT / Codex / API; interactive / scheduled |
| Model and version | |
| Exact error message | |
| Request / response / tool-call ID | If available |
| Workspace / organization name or ID | If applicable |
| Tool and operation class | Read / prepare / write / execute / other |
| Authorized scope | Short, non-sensitive description |
| Sanitized payload size/hash | Never include the secret payload |
| Server/provider receipt | YES / NO / UNKNOWN, with log reference |
| Provider result | Status/error or UNKNOWN |
| Target postcondition | Verified read-back or UNKNOWN |
| Next agent action | New tool call / no new call / UNKNOWN |
| Classification | One of the stage classes above |
| Remaining independent work | Permitted / blocked / UNKNOWN, with reason |

OpenAI's current support guidance asks for the exact safety message, model and product surface, date/time/time zone, request ID if available, and a brief redacted task description. Do not send passwords, authentication codes, proprietary data or other sensitive information.

## 7. Findings and limits

**Officially confirmed:**
- additional safety checks exist and can withhold content;
- an additional-check notice alone is not a determination that the user violated policy;
- OpenAI acknowledges that legitimate activity, including work not directly related to cybersecurity and long-running agent tasks, can be slowed, paused or stopped;
- API misalignment monitoring is a distinct mechanism with explicit stop-and-review handling.

**Supported by user reports:**
- benign MCP calls have been reported blocked before server receipt;
- identical calls have sometimes produced different outcomes;
- scheduled and interactive execution have been reported to differ;
- agents have sometimes generalized a previous refusal to independent later work.

**Not established:**
- the internal trigger for any specific block;
- a universal payload-size threshold;
- that every no-log event was definitely blocked by the same classifier;
- that a refusal permanently poisons a conversation or account;
- that all reported cases share one root cause.

The durable engineering response is observability, stage classification, semantic-preserving differential diagnosis, verified postconditions and resumable checkpoints—not filter evasion.

## 8. Relationship to Theseus governance

This note does not amend the canonical Project Contract or create new permission. It operationalizes the existing v13 distinctions between evidence and inference, authority and capability, refusal and postcondition, and the requirement to retain `UNKNOWN` when evidence is insufficient.

The installed Project Contract skill's **Safety feedback and blameless reflection** guidance, tracked in [#137](https://github.com/TeaShaman-cyber/theseus-research/issues/137), remains the governing interpretation: a host refusal is an external engineering signal, not a QA verdict or proof of defect; inspect observable state and side effects; respect refusals and approvals; do not probe or retry to evade safeguards; continue only independently permissible work.

**Research coordination and future evidence:** [#157](https://github.com/TeaShaman-cyber/theseus-research/issues/157).
