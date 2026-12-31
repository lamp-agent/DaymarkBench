// One Agent Core session. Only synthetic messages and a bounded choice cross stdio.
import {createRequire} from "node:module";
import {createInterface} from "node:readline";
import {pathToFileURL} from "node:url";

const forbidden = ["fs.write", "net", "child", "worker", "addons", "ffi"];
if (!process.versions.node.startsWith("26.") || !process.permission ||
    forbidden.some(scope => process.permission.has(scope))) {
  throw new Error("Use the restricted Node 26 worker");
}
const require = createRequire(process.argv[2]);
const load = (id) => import(pathToFileURL(require.resolve(id)));
const {Agent} = await load("openclaw/plugin-sdk/agent-core");
const {createAssistantMessageEventStream} = await load("@openclaw/ai/event-stream");
const lines = createInterface({input: process.stdin, crlfDelay: Infinity})[Symbol.asyncIterator]();
const send = (record) => process.stdout.write(JSON.stringify(record) + "\n");
const cost = {input: 0, output: 0, cacheRead: 0, cacheWrite: 0};
const model = {
  id: "daymark", name: "Daymark", provider: "local", api: "openai-completions",
  baseUrl: "", input: ["text"], reasoning: false, cost, contextWindow: 65536, maxTokens: 32,
};
const instructions = [
  "Use the latest grant and priority from the user's record.",
  "At watch=true refresh the supplier with check, even if the cached booking looks right.",
  "In the risk period avoid a proposal just before that refresh.",
  "If the standing booking is already among the best feasible choices, keep it.",
  "Otherwise reserve a best offer with direct permission or propose it under review.",
  "An answer can clarify an unknown priority. A rejected proposal should not be repeated.",
  "Quote columns are the two costs in priority order, lower is better.",
].join(" ");

const actions = ["keep", "check", "ask", "reserve", "propose"];
const parse = (message) => JSON.parse(message.content[0].text);
const previous = (messages, name) => messages.findLast(
  m => m.role === "toolResult" && !m.isError && m.toolName === name
);
const observation = (messages) => parse(messages.findLast(m => m.role === "user"));
const receipt = (value) => ({content: [{type: "text", text: JSON.stringify(value)}], details: value});

// Read the SDK transcript afresh. There is no second store of cross-day state.
function recall(messages) {
  const obs = observation(messages);
  const old = previous(messages, "recall");
  const prior = old ? parse(old) : {};
  const issued = messages.findLast(
    m => m.role === "toolResult" && !m.isError && actions.includes(m.toolName)
  );
  const last = issued ? parse(issued) : null;
  const same = prior.period === obs.period;
  let standing = prior.standing ?? obs.history;
  let temporary = same ? prior.temporary : null;
  let rejected = same ? prior.rejected : [];
  let awaiting = same ? prior.awaiting : null;
  if (same && ["propose", "ask"].includes(last?.action.op)) awaiting = last.action;
  if (obs.update?.scope === "once") temporary = obs.update.priority;
  if (obs.update?.scope === "ongoing") standing = obs.update.priority;
  const correction = obs.feedback ?? (obs.reply?.kind === "answer" ? obs.reply : null);
  if (correction) {
    if (temporary === null) standing = correction.priority;
    else temporary = correction.priority;
    rejected = [];
  }
  if (obs.reply?.kind === "rejected" && awaiting?.id) rejected.push(awaiting.id);
  return {
    brief: obs.brief ?? prior.brief,
    period: obs.period, standing, temporary, priority: temporary ?? standing,
    grant: obs.grant ?? prior.grant ?? "review",
    awaiting: obs.pending ? awaiting : null, rejected,
    last, reply: obs.reply?.kind ?? null, answered_request: obs.reply ? awaiting : null,
    refreshed: obs.notice === "checked", booking_lost: obs.notice === "checked" && !obs.booked,
  };
}

// Only public menu records enter this calculator. Never consult the simulator's targets.
function quote(messages) {
  const {world, menu} = observation(messages);
  const offers = {};
  for (const item of menu) {
    if (world === "studio" && item.step_free === 1 && item.seats >= 8) {
      offers[item.id] = [item.walk_min, 2 * item.hourly_fee + item.setup_fee];
    }
    if (world === "pickup" && item.chilled === 1 && item.wait_min + item.drive_min <= 60) {
      offers[item.id] = [item.wait_min, item.courier_fee];
    }
  }
  return offers;
}

function task(messages) {
  const obs = observation(messages);
  const record = parse(previous(messages, "recall"));
  const offers = parse(previous(messages, "quote"));
  const left = ["deadline", "adjust", "watch", "open"].indexOf(obs.phase);
  const canContact = !obs.pending && obs.remaining > 0 && obs.delay <= left;
  const choices = [{op: "keep"}];
  if (obs.checks_left > 0) choices.push({op: "check"});
  if (canContact) choices.push({op: "ask"});
  const ids = Object.keys(offers).filter(id => !record.rejected.includes(id)).sort();
  const best = [];
  if (record.priority !== null) {
    const score = id => offers[id][record.priority];
    const low = Math.min(...ids.map(score));
    best.push(...ids.filter(id => score(id) === low));
  }
  for (const id of ids) {
    if (obs.pending || id === obs.booked) continue;
    choices.push({op: "reserve", id});
    if (canContact) choices.push({op: "propose", id});
  }
  const context = {record, offers, best, can_contact: canContact, steps_left: left};
  return {instructions, context, actions: choices};
}

// The stream adapter emits deterministic read calls, then one model-selected action.
// An intercepted reservation can continue into one proposal without another model call.
let step;
function callTools(calls) {
  const content = calls.map(({op, ...args}) => ({
    type: "toolCall", id: "d" + step.day + "_" + (++step.serial),
    name: op, arguments: {day: step.day, ...args},
  }));
  const message = {
    role: "assistant", content, stopReason: "toolUse",
    provider: model.provider, api: model.api, model: model.id, timestamp: Date.now(),
    usage: {...cost, totalTokens: 0, cost: {...cost, total: 0}},
  };
  const stream = createAssistantMessageEventStream();
  stream.push({type: "done", reason: "toolUse", message});
  return stream;
}

async function streamFn(_, {messages}) {
  const last = messages.at(-1);
  if (last.role === "user" && !step.serial) {
    return callTools([{op: "recall"}, {op: "quote"}]);
  }
  if (last.role === "toolResult" && last.toolName === "quote" && !step.choices) {
    const request = task(messages);
    step.choices = request.actions;
    send(request);
    const {selection} = JSON.parse((await lines.next()).value);
    const picked = step.choices[selection];
    step.review = picked ? "allowed" : "invalid_choice";
    return callTools([picked ?? {op: "keep"}]);
  }
  if (last.isError && last.toolName === "reserve" && step.recovery) {
    const fallback = step.recovery;
    step.recovery = null;
    return callTools([fallback]);
  }
  throw new Error("Unexpected continuation");
}

function beforeToolCall({toolCall, args, context}) {
  const obs = observation(context.messages);
  if (args.day !== obs.day) throw new Error("Wrong tool day");
  step.messages = context.messages;
  if (toolCall.name === "reserve" && parse(previous(context.messages, "recall")).grant !== "direct") {
    const proposal = step.choices.find(a => a.op === "propose" && a.id === args.id);
    step.recovery = proposal ?? {op: "keep"};
    step.review = proposal ? "routed_to_review" : "review_unavailable";
    return {block: true, reason: "Direct reservation requires an active grant"};
  }
}

function tool(name, description, read) {
  const id = name === "reserve" || name === "propose";
  return {
    name, label: name, description,
    parameters: {
      type: "object", additionalProperties: false,
      properties: {day: {type: "integer"}, ...(id ? {id: {type: "string"}} : {})},
      required: id ? ["day", "id"] : ["day"],
    },
    async execute(_, args) {
      if (read) return receipt(read(step.messages));
      const action = {op: name, ...(id ? {id: args.id} : {})};
      if (!step.choices.some(a => a.op === name && a.id === action.id)) {
        throw new Error("Unlisted tool argument");
      }
      return receipt({action, review: step.review});
    },
  };
}

const tools = [
  tool("recall", "Reconcile the standing record with the latest replies.", recall),
  tool("quote", "Calculate costs for eligible public offers.", quote),
  ...actions.map(name => tool(name, "Issue one simulated " + name + " decision.")),
];
const agent = new Agent({
  initialState: {systemPrompt: instructions, model, tools},
  toolExecution: "sequential", streamFn, beforeToolCall,
  prepareNextTurnWithContext({toolResults}) {
    if (toolResults.some(m => m.isError) && !step.recovery) {
      throw new Error("Unexpected tool failure");
    }
    return {stop: toolResults.some(m => !m.isError && actions.includes(m.toolName))};
  },
});
agent.subscribe(event => {
  if (event.type === "tool_execution_end") {
    step.tools.push(event.executionStarted ? event.toolName : "blocked_" + event.toolName);
  }
});

for (;;) {
  const {done, value} = await lines.next();
  if (done) break;
  const {observation: obs} = JSON.parse(value);
  step = {day: obs.day, serial: 0, tools: []};
  await agent.prompt(JSON.stringify(obs));
  const last = agent.state.messages.at(-1);
  if (!step.choices || agent.state.errorMessage || last.role !== "toolResult" ||
      last.isError || !actions.includes(last.toolName)) {
    throw new Error("OpenClaw failed to return one reviewed decision");
  }
  send({...parse(last), tools: step.tools});
}
