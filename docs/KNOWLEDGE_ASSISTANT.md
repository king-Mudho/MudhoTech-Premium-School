# Knowledge assistant

The assistant is available to signed-in users from the header. By default it
answers from the built-in product guide and only offers topics permitted to the
user. It does not read learner, staff, medical, financial or other school
records. Conversations are held in the browser's current session and can be
cleared in the panel.

## Optional AI answers

To enable AI responses, set these values in the backend environment (`backend/.env`
for local development or the deployment's secret manager/environment):

```dotenv
KNOWLEDGE_AI_ENABLED=True
OPENAI_API_KEY=your-server-side-key
KNOWLEDGE_AI_MODEL=gpt-4.1-mini
```

Restart the backend. Do not put the key in frontend environment variables,
source control or a chat. AI use requires an OpenAI API account with access to
the configured model and may incur charges. Use the organization's approved
data-handling arrangements before enabling it.

When enabled, each submitted question and up to four earlier user questions
are sent to OpenAI with the matching, permission-filtered product guidance.
No school database records, session cookies, user names, or permissions are
automatically included. The interface tells users not to enter private learner
or staff information. The request uses `store: false`; consult the provider's
current data policies for its handling of API data.

The model can answer general educational questions. It is instructed to use
only the supplied guide for claims about this application. It has no tools or
access to the school's database and cannot carry out changes. If the provider
is unavailable, the assistant says so and returns the matching built-in guide.
Users should verify important answers; an AI response is not an authoritative
school record.

The server uses the [OpenAI Responses API](https://platform.openai.com/docs/api-reference/responses)
and applies a per-user request throttle. The key remains server-side.

The built-in guide also describes the student submission view, the linked
guardian portal and the admission application workflow. It does not expose
school records. Personal-portal guidance and staff-link scoping have synthetic
tests; live-provider behavior remains unverified.
