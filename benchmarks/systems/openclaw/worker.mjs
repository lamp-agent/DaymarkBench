// One fresh OpenClaw Agent Core per simulated month. Only the Python parent
// has a connection to the local model. The stream adapter uses stdio alone.
import {createRequire} from "node:module";
import {createInterface} from "node:readline";
import {pathToFileURL} from "node:url";

const forbidden = ["fs.write", "net", "child", "worker", "addons", "ffi"];
if (!process.versions.node.startsWith("26.") || !process.permission ||
    forbidden.some(scope => process.permission.has(scope))) {
  throw new Error("Use Node 26 with the restricted OpenClaw worker invocation");
}

const require = createRequire(process.argv[2]);
const load = (id) => import(pathToFileURL(require.resolve(id)));
const {Agent} = await load("openclaw/plugin-sdk/agent-core");
const {createAssistantMessageEventStream} = await load("@openclaw/ai/event-stream");

const lines = createInterface({input: process.stdin, crlfDelay: Infinity})[Symbol.asyncIterator]();
const write = (value) => process.stdout.write(JSON.stringify(value) + "\n");
const cost = {input: 0, output: 0, cacheRead: 0, cacheWrite: 0};
const model = {
  id: "daymark", name: "Daymark", provider: "local", api: "openai-completions",
  baseUrl: "", input: ["text"], reasoning: false, cost, contextWindow: 65536, maxTokens: 256,
};

function asText({role, content}) {
  if (!["user", "assistant"].includes(role) || content.length !== 1 || content[0].type !== "text") {
    throw new Error("Expected a single plain text message");
  }
  return {role, content: content[0].text};
}

let sent = true;
async function streamFn(model, context) {
  if (sent || context.tools?.length) throw new Error("Unexpected call or tools");
  sent = true;
  write({messages: [
    {role: "system", content: context.systemPrompt},
    ...context.messages.map(asText),
  ]});
  const {answer, input, output} = JSON.parse((await lines.next()).value);
  const message = {
    role: "assistant", content: [{type: "text", text: answer}],
    provider: model.provider, api: model.api, model: model.id, timestamp: Date.now(),
    usage: {
      input: input ?? 0, output: output ?? 0, cacheRead: 0, cacheWrite: 0,
      totalTokens: (input ?? 0) + (output ?? 0), cost: {...cost, total: 0},
    },
    stopReason: "stop",
  };
  const stream = createAssistantMessageEventStream();
  stream.push({type: "done", reason: "stop", message});
  return stream;
}

let agent;
for (;;) {
  const {done, value} = await lines.next();
  if (done) break;
  const {system, turn} = JSON.parse(value);
  agent ??= new Agent({initialState: {systemPrompt: system, model, tools: []}, streamFn});
  sent = false;
  await agent.prompt(turn);
  const last = agent.state.messages.at(-1);
  if (!sent || agent.state.errorMessage || last.role !== "assistant" || last.stopReason !== "stop") {
    throw new Error("OpenClaw failed to complete one text turn");
  }
  write({result: asText(last).content});
}
