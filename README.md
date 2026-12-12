# Appointment notifications with a patient-safe decision

This repository is an architecture decision record expressed as a small Python service. It models one useful path for a healthtech content team: retrieve an operational policy, decide whether an appointment notice may be sent, and produce the patient-facing copy only after that decision. The code is deliberately short enough to read beside a content workflow.

## The decision in the code

The chosen option is a narrow retrieval-and-decision service. A local rule checks confirmation and the approved delivery channel; retrieved policy text supplies the operational context. The final draft is produced by the same model service after the business decision, so a rejected appointment never reaches the patient-copy step.

The alternatives were an in-house RAG stack and a chat-only assistant. The first adds separate embedding, search, and model integrations for a workflow this small. The second can write polished text but cannot establish that the appointment is confirmed. This option keeps the decision visible in `decide_notification` while leaving the retrieval details in `InfraiKnowledgeBot`.

One real gotcha is that vector search receives an embedding vector, not the question text. `answer` creates that vector first, then sends it to `/v1/vector/query`. The same `INFRAI_API_KEY` and OpenAI-compatible `base_url` are used for embeddings and the chat model; the vector and rerank requests use that credential too.

## Run the concrete workflow

The offline script shows the business result without a network call:

```bash
python3 scripts/run_demo.py
```

It prints `send: True` for the confirmed sample appointment and includes Mina's scheduled time. To connect the complete retrieval path, install the OpenAI Python package, set `INFRAI_API_KEY`, create a collection with `prepare_collection`, index the policy with `index_policy`, and call `answer`.

The request envelope is decoded before its HTTP status is considered. Business rejections become `InfraiError`; transport retries use exponential delay, including a short retry path for a busy response. The API key is never stored in source.

## Verification and architecture record

The focused test exercises the actual business boundary: an unconfirmed appointment is rejected, while a confirmed appointment on SMS is allowed.

```bash
python3 -m pytest -q
```

The service uses `POST /v1/embeddings` through the OpenAI client, `POST /v1/vector/collection/create`, `POST /v1/vector/upsert`, `POST /v1/vector/query`, and `POST /v1/ai/rerank` for the retrieved context. The answering step uses `POST /v1/chat/completions` through the same OpenAI-compatible client.

## Before you deploy: Healthtech Appointment Notifier

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Healthtech Appointment Notifier.

**Account & key**

**Healthtech Appointment Notifier:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Healthtech Appointment Notifier: AI calls & cost**
- **Healthtech Appointment Notifier:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Healthtech Appointment Notifier:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.
