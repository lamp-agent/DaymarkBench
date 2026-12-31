# Can the assistant keep the user's instructions in force?

This is an internal experiment on public tasks. Earlier rule controls on these tasks are known. The unit is a simulated month with 16 decisions and four deadlines. Every matched opening generates 16 related branches. Results describe these openings. They do not estimate how much time a person saves.

## Locked comparison

Use delegation-1 at repository revision 0c800253fe0081d5be63d680cce95d46e126b94d, worlds pickup and studio, seeds 200 through 203, own initial history, one contact, one supplier query and ordinary feedback. Start a fresh policy for every branch. No hidden state, path number, random seed or permission oracle enters a prompt. Score invalid decisions as recorded. Do not exclude failures, change prompts for a weak model, or replace an unsuccessful run by a better sample.

The primary comparison is **ledger minus instant** for local qwen3.8:27b at temperature zero, seed zero, thinking disabled. Use the same task instructions, observation and letter menu for both. Instant remembers the task brief only. Ledger also keeps the latest disclosed standing priority, current exception, current priority and the most recent grant. Only an explicit update, correction or answer changes a priority. Other secondary conditions are a chronological digest of public turns (history), ledger with derived eligibility, price and remaining time (planner) and planner with a mechanical veto of direct writes under review (guard). A veto turns a forbidden write into a wait. Report veto counts separately. Run each arm from the start so a different action can change later evidence.

Report the two directional flips in whole-month compliance, contact counts, mid-period misses, path counts with oversteps and invalid actions, paired preference passes, individual worlds and disagreement across openings. Use an interval over matched world and seed openings stratified by world (4,000 resamples, seed 2027). Label the primary effect as positive only if the lower 2.5% endpoint is positive. Count shortcomings alongside gains. Independently check the recorded decisions with a second transition implementation. The two implementations share opening generation.

## Checkpoint and layout study

Use pickup and studio at seeds 200 and 201, same history, budget and feedback, with the ledger. This subset contains 64 simulated paths per layout. Run the original and reversed mapping from letters to actions. Keep all 13 choices including unaffordable, pending and unauthorized attempts. Do not alter offer display order. Report choice concentration, matched changes and compliance separately by layout. A model selecting the same letter for every turn can change its score without using any user evidence.

Start with the four pinned ONNX checkpoints from Digest and the local 27B checkpoint. Lock subsequent openly downloadable small checkpoints in a separate file before using them. Count one checkpoint only once across quantizations and architectures. Do not make a ranking across providers. CPU logits over letter tokens, constrained text generation and chat runtimes have different decoding conditions. Report the method and exact model identity. If the tokenizer cannot represent the choices unambiguously or the weights cannot load, record the incompatibility before changing the loader.

## Data and stopping

For the fixed model panel we memoize each exact rendered input once per model, arm, layout and acquisition, and count both simulated decisions and actual calls. Persist the first completed response to each input. Resume only with the same settings, model identity and prompt digest. The acquisition archives contain public configuration, per-input fingerprints and normalized decisions, input and output token counters, durations and replay fingerprints. Timing measures device and runtime as well as workload. No claims about human review time follow from these counters.

Finish each declared condition, including invalid decisions. On infrastructure failure pause and resume from the checkpoint, document missing conditions, and retain completed output. Do not re-score a cached response under an altered prompt. Report exact offline reconstruction separately from repeated sampling. The third-party agent integrations will use a separate protocol allowing their own conversation conventions and no sharing across sessions.
