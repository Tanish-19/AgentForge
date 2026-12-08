# Groq CSV and JSON diagnostics and text-code v2

The development probe uses Qwen 3.8 27B on the first scheduled CSV and JSON validation fixture. It compares the original text-code profile with text-code-v2 on each fixture, at most four task executions with the original per-task limits. Originals use low reasoning effort. The new profile uses Qwen's documented none setting and a concise decoded-data contract. The probe is descriptive because the two changes are bundled, the cases were previously seen and the order is fixed. No probe result enters strategy evidence or the qualification checkpoint.

Start a new 36-task registration only if both v2 tasks verify, their usage is complete and the existing failure and truncation predicates pass. Preserve the original task IDs, budget, scoring, seed, decoding temperature, planned provider retry and pace, and qualification decision. The only behavioral changes are the shared instruction and Qwen's reasoning effort. The sandbox and tools are the same. Apply the chosen profile across all arms if it qualifies. Prior results remain separate. Use the confirmed Free organization at $0.

## Schema-hint follow-up

The two v2 tasks submitted incorrect values with measured usage and no truncation. The CSV code guessed wrong column positions. The JSON code first assumed a root array, then counted the wrong object. Register text-code-v3 with the same v2 prompt and reasoning configuration plus the already accessible CSV header positions or JSON object shape. The hint contains keys and types and no fixture values. Run only the same two diagnostic cases for v3 before deciding whether to start its fresh full screen. Use the same two-diagnostic gate and the unchanged full qualification gate. Apply the schema hint equally to all arms.
