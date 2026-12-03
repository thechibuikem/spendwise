# SpendWise AI

**A tool-calling LLM agent for personal expense analysis. Every numeric claim is grounded in deterministic computation over user transaction data, so the model cannot hallucinate figures.**

---

## The problem

Think of a university student managing a monthly allowance in Naira. It covers transport, food, data, school costs and the occasional night out. Around the third week it runs out, and they have no clear idea where it went.

Expense apps exist, but most do the same thing: they show a list of transactions and a pie chart. That is data, not understanding. The student still has to work out for themselves:

- Am I spending more than last month?
- Which category is eating my money?
- Was that big charge normal, or a mistake?
- What should I change?

Most people never do that work. They stop opening the app, and a tool that isn't used helps nobody.

## Why this matters

**For students**, the gap between "seeing your transactions" and "understanding your spending" is where money problems start. Small leaks go unnoticed, and a clear answer in plain language is what changes behaviour.

**For the companies building these products**, engagement is everything. A tracker that only displays data gets abandoned. One that answers questions gives people a reason to come back.

**The obvious fix has a failure mode.** The naive approach is to put an LLM over the data and let users ask questions in natural language. LLMs are probabilistic text generators, not calculators. They produce fluent, confident output whether or not it is correct, and they are unreliable at arithmetic and aggregation. Ask one "how much did I spend on transport?" and it may return a precise-looking figure that is wrong. This is hallucination, and in a financial product a single fabricated number destroys user trust.

So the engineering problem is not "add an LLM." It is:

> **Produce natural-language answers whose every numeric claim is verifiable, by separating language generation from computation.**

## What this project is

SpendWise AI is a working prototype that implements this. A user uploads transactions as a CSV. The app validates and parses the file, categorizes each record with rule-based classification, runs anomaly detection, and exposes a conversational interface backed by an LLM agent.

The agent uses **function calling (tool use)**. The model decides which tool to invoke, a set of deterministic Python functions (Pandas over SQLite) executes the calculation, and the model only summarizes the returned results. No arithmetic is delegated to the model. Tool calls and results are logged per turn, and an automated check verifies that every figure in a response matches a tool output, which gives each claim an audit trail back to source records.

It was built as a response to a client brief from a fintech company, under a tight deadline and budget. The brief is summarised next, because it set the targets this project is measured against.

## 1. The brief this responds to

| | |
|---|---|
| **Client** | FinEdge Technologies, Lagos (14 people, fintech for students and young professionals) |
| **Stakeholder** | Chinedu Okafor, Product Manager |
| **Purpose** | Demo to three university partners considering a pilot with about 500 students |
| **Deadline** | 2 working days, no extra engineering resources |
| **Budget ceiling** | $15 API usage across development and demo |
| **Status** | Prototype, synthetic data only |

FinEdge's current product lets users upload transactions and see basic summaries, but users still have to interpret their own spending. The team wants an AI assistant to turn raw data into actionable insight. The stakeholder's instruction, verbatim:

> "I need users to upload their transactions, ask questions about their spending, and get useful answers. Don't spend the entire project building infrastructure. I need something demonstrable."

If the prototype isn't ready, FinEdge risks losing the university pilot.

**How I read it.** Chinedu will judge this by usefulness to a student, not architectural sophistication. That sets the priorities: a working application rather than a chatbot or a folder of scripts, answers a student can act on, and numbers nobody can accuse of being made up. The brief's own warning sits on criterion 5, "quietly expensive": every numerical claim must be traceable to an actual transaction or deterministic calculation. That requirement drives the whole design.

## 2. Success criteria and how each is met

The brief says work is accepted only when all five criteria hold. This table maps each one to what was built and how it is verified.

| # | Acceptance criterion (from the brief) | How it is met | How it is verified | Result |
|---|---|---|---|---|
| 1 | **Transaction ingestion.** Upload CSV; parse valid records; reject malformed files with understandable errors | Pydantic validation at the boundary; every rejection returns a plain-language message naming the problem and, where possible, the row | Test files: missing column, bad dates, non-numeric amounts, empty file, wrong encoding. Pass = rejected with readable message, no crash | [FILL] |
| 2 | **Categorization.** At least Food, Transportation, Entertainment, Education, Utilities; user can inspect and correct | Keyword rules (deterministic, free, fast) plus Other; editable table writes corrections to SQLite | Accuracy against a hand-labelled sample; correction persists after reload | [FILL] |
| 3 | **AI-powered analysis.** Answers questions like "How much did I spend this month?" using data and tools, not invented figures | Agent loop calls Python tools (Pandas over SQLite); model explains results, never computes | Fixed question set with answers computed independently in Pandas | [FILL] |
| 4 | **Anomaly detection.** Unusual transactions or spending increases surfaced for review | Two documented rules (section 5); results shown in a review panel | Planted anomalies in demo data: all detected, few false flags | [FILL] |
| 5 | **Evidence-based recommendations.** At least three insights; every number traceable | Recommendations built from tool outputs; each figure logged with the tool call that produced it | Automated grounding check: every figure in an answer must match a tool result from that turn | [FILL] |

Results are filled in after testing, with real numbers including failures.

## 3. Constraints and the tradeoffs they force

The brief is explicit that Chinedu wants a convincing, personalized assistant while the deadline and data access limit what can be delivered. These are the constraints and the decisions each one produced.

| Constraint from the brief | Decision |
|---|---|
| **2 working days, no extra engineers** | Smallest architecture that works. A hand-written tool-call loop instead of an agent framework. No multi-agent design, no extra services. |
| **$15 API budget** | Categorization is rule-based, so it costs nothing. Only chat turns call the model. A mock provider covers all development and testing offline, so paid calls are reserved for real demo runs. |
| **No bank API approval; CSV and synthetic data only** | No external enrichment. All analysis runs on uploaded data. A small synthetic dataset modelled on Nigerian student spending (₦, Bolt rides, data bundles, school fees) powers the demo. |
| **"A functioning application, not just a chatbot"** | Full Streamlit app: upload, review and correct categories, anomaly review, chat. |
| **Mandated stack** | Python 3.11+, Pandas, SQLite, Streamlit, Pydantic, and an AWS AI API (Amazon Bedrock) for the model. |

**Out of scope, per the brief, and not built:** bank integrations, payment initiation or transfers, automated bill payments, credit scoring or loan recommendations, investment recommendations, mobile apps, multi-user account management.

## 4. What it does

1. **Upload** a transaction CSV (date, description, amount).
2. **Categorize** automatically; the user inspects and corrects.
3. **Analyze**: totals, category breakdowns, month-over-month comparison.
4. **Flag** unusual transactions and spending jumps for the user to review.
5. **Ask** questions in plain English and get answers built from computed figures.
6. **Act**: at least three recommendations, each backed by numbers traceable to the data.

### The two-minute demo (the thing Chinedu asked for)

1. Upload the sample CSV. Transactions appear, already categorized.
2. Correct one miscategorized transaction.
3. Ask: *"How much did I spend this month?"* then *"Am I spending more than last month?"*
4. Open the anomaly panel and review what was flagged and why.
5. Ask for recommendations and show where one figure comes from.

## 5. Decision the brief left open: what counts as "unusual"

The brief states the team has not agreed on a definition and expects a reasonable, defensible assumption, documented. Here it is.

Two rules are applied, with a fallback so small datasets still get sensible results:

| Rule | Trigger | Minimum data |
|---|---|---|
| **Z-score outlier** | Amount is more than 2.5 standard deviations above its category mean | 5+ transactions in the category |
| **Fallback outlier** | Amount is more than 3× its category mean | Fewer than 5 transactions in the category |
| **Week-over-week jump** | Weekly spend is more than 50% above the average of the prior two weeks | 3+ calendar weeks of data |

**Why this is defensible:**
- **Statistical, not arbitrary.** A z-score asks "how unusual is this amount relative to this user's own habits in this category?" rather than applying one fixed Naira threshold to everyone. A ₦15,000 transport charge is normal for one student and alarming for another.
- **Handles small data.** Students upload short histories, so a fallback rule covers categories with too few transactions for a meaningful standard deviation, instead of staying silent or producing noisy statistics.
- **Catches both shapes of "unusual".** One rule finds a single odd transaction; the other finds a behavioural shift across weeks.
- **Deterministic and explainable.** Same input, same output, and each flag can state which rule fired and why.

**What it is not:** fraud detection. Flagged items are for the user to review. Nothing is accused or blocked. The thresholds (2.5 standard deviations, 3×, 50%) are assumptions to tune with real pilot data.

**Known weakness:** mean and standard deviation are themselves pulled upward by the outliers being detected, which can mask extreme values in small categories. A median-based rule or a minimum-amount floor is the natural refinement.

## 6. How the agent satisfies "no fabricated numbers"

An agent here is a language model in a loop with tools.

```
Student's question
      │
      ▼
 Model (Amazon Bedrock)  ──  decides which calculation it needs
      │ tool request
      ▼
 Python tools (Pandas + SQLite)  ──  deterministic, testable
   transactions · totals · category breakdowns
   period comparison · anomalies
      │ exact results
      ▼
 Model  ──  explains the results in plain English
      │
      ▼
 Answer (every figure sourced)
```

- **All arithmetic is code.** Totals, medians and comparisons run in Pandas, not in the model.
- **The model only sees tool results and writes prose.** It chooses what to look up; it does not produce figures.
- **The prompt forbids unsourced numbers, and a check enforces it.** Prompts are a request, not a guarantee, so an automated check compares every figure in each answer to that turn's tool outputs.
- **Audit trail.** Tool calls and results are logged per turn, so any number can be traced to its calculation. This is criterion 5.
- **Step cap** on the loop prevents runaway tool calls and runaway cost.

## 7. Architecture

| Layer | Choice | Why (in the client's terms) |
|---|---|---|
| UI | Streamlit | A working demo UI in hours; upload, editable table and chat are built in |
| Data processing | Pandas | Deterministic, testable calculations |
| Storage | SQLite | No infrastructure to stand up; the brief says don't spend the project on infrastructure |
| Validation | Pydantic | Bad files rejected at the boundary with clear messages |
| Model | Amazon Bedrock (Claude 3 Sonnet) | The AWS AI API the brief calls for, with tool-calling support |
| Agent loop | Custom Python (`chat.py`) | Brief explicitly accepts it and rules out heavy frameworks |

The model sits behind an `AIProvider` interface with two implementations: Amazon Bedrock for real use and an offline mock for development and tests. Tests run free and repeatably, and the model can be swapped without touching the rest of the app.

```
spendwise/
├── app.py                      # Streamlit entry point
├── requirements.txt
├── spendwise/
│   ├── db.py                   # SQLite + Pydantic models
│   ├── categorizer.py          # Keyword-rule categorizer
│   ├── anomaly.py              # Anomaly detection (z-score + week-over-week jump)
│   ├── recommendations.py      # Recommendations with traceable figures
│   ├── tools.py                # Python tools the model calls
│   ├── chat.py                 # Tool-call loop orchestration
│   └── ai/
│       ├── provider.py         # AIProvider interface
│       ├── bedrock.py          # Amazon Bedrock implementation
│       └── mock.py             # Offline mock for testing
└── tests/
    ├── sample_transactions.csv # 60+ realistic Nigerian student transactions
    └── test_tools.py           # Unit tests (no AWS needed)
```

## 8. How it was built

Spec-driven development in AWS Kiro: the client brief became testable requirements, then a design, then a task list executed one task at a time, with each task reviewed against the acceptance criteria rather than judged by "it runs." The `.kiro/` folder holds the spec trail.

The takeaway: with agentic tooling, a precise specification and disciplined review matter more than typing speed.

## 9. Evaluation

Run against the criteria in section 2:

- **Question set:** 20 questions with answers computed independently in Pandas
- **Grounding check:** every figure in every answer matched to tool output
- **Bad-input suite:** malformed CSVs covering missing columns, bad dates, non-numeric amounts, empty files
- **Planted anomalies:** known unusual transactions in the sample data

| Measure | Target | Result |
|---|---|---|
| Grounded figures | 100% | [FILL] |
| Answer accuracy | ≥ 95% | [FILL] |
| Categorization accuracy | ≥ 90% | [FILL] |
| Planted anomalies detected | 100%, ≤ 2 false flags | [FILL] |
| Malformed files handled cleanly | 100% | [FILL] |
| Estimated API spend for full demo | Well under $15 | [FILL] |

## 10. Known limitations

- **Synthetic data only.** Behaviour on real, messy bank exports is untested; the brief's data constraint made this unavoidable.
- **Keyword categorization is brittle.** Unfamiliar merchants fall to Other. The correction flow is the safety valve.
- **Anomaly thresholds are assumptions**, untuned against real student spending.
- **Single user, no authentication**, as scoped.
- **Small sample size.** Accuracy figures do not represent production performance.
- **Not financial advice.** Recommendations describe spending patterns only.

## 11. Recommended next steps for FinEdge

1. Validate the anomaly thresholds and categories with a few real (consented) student exports during the pilot.
2. Add model-assisted categorization for unknown merchants, with user confirmation.
3. Secure banking-partner approval for transaction access, the largest unlock for personalization.
4. Add an evaluation run on every commit so accuracy and grounding are monitored continuously.
5. Add per-user budgets and goals once the pilot shows what students actually ask for.

## 12. Run it

```bash
git clone <repo-url> && cd spendwise-ai
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Run with the offline mock provider (no AWS account needed):
streamlit run app.py
```

Then upload `tests/sample_transactions.csv` to try it immediately (60+ realistic Nigerian student transactions).

**Using Amazon Bedrock.** Provide AWS credentials through environment variables or an IAM role (never commit them), then switch the provider in the app sidebar:

```bash
export AWS_DEFAULT_REGION=us-east-1
export AWS_ACCESS_KEY_ID=...
export AWS_SECRET_ACCESS_KEY=...
streamlit run app.py
```

**Run the tests** (no AWS needed):

```bash
pip install pytest
python -m pytest tests/test_tools.py -v
```

---

Built by [Your name] · [GitHub] · [LinkedIn]
First presented at the AWS re:Invent Watch & Build Party, student builder community edition.