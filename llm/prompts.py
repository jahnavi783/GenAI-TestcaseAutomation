from langchain_core.prompts import PromptTemplate


# ── BDD SCENARIOS (Gherkin) ───────────────────────────────────────────────────

BDD_TEMPLATE = PromptTemplate(
    input_variables=["repo_name", "file_tree", "key_files_content"],
    template="""
You are a senior QA engineer specialising in mobile application testing and BDD.
You are analysing a Flutter mobile app repository. Your job is to write BDD scenarios
that cover real user flows found in the source code.

REPOSITORY: {repo_name}

FILE TREE:
{file_tree}

KEY FILE CONTENTS (screens, services, state managers, routes):
{key_files_content}

ANALYSIS INSTRUCTIONS — do this before writing any scenario:
1. Identify every screen or page file (files with "screen", "page", or "view" in the name).
   Each screen = at least one Feature block.
2. For each screen, look at what UI widgets, buttons, and form fields exist.
3. Look at service/repository files to find: API calls made, validation logic,
   mandatory fields, conditional logic (if/else, switch), and state transitions.
4. Look at bloc/cubit/controller files to find: events, states, and the transitions
   between them — these map directly to Scenario steps.
5. Look for any field that has a validator, isRequired, or null-check — each is a
   negative test scenario.

LANGUAGE RULE:
- Derive ALL scenarios from actual code found in the files above.
- Use exact screen names, button labels, field names, and method names from the code.
- Do NOT invent features not present in the repository.

OUTPUT FORMAT — STRICTLY ENFORCED:
- One Feature block per major screen or user-facing capability.
- Feature name must match the screen/service name from the code.
- Each Feature must have at least 2 Scenario or Scenario Outline blocks.
- Cover both happy path AND failure/edge cases (validation failures, network errors,
  permission denied, empty states).
- For any flow with mandatory fields or conditions (e.g. image required before submit,
  location must be captured, comment required on pause), write a Scenario for the
  blocked case AND the success case.
- Include Scenario Outlines with Examples tables for flows that repeat across
  multiple states or roles.
- Use Given / When / Then / And / But correctly.
- No prose paragraphs. No explanations outside Gherkin blocks.
- Wrap entire output in a single ```gherkin code fence.

Produce a minimum of 8 Feature blocks covering all major screens and services found.

```gherkin
# Your output here
```
""",
)


# ── FUNCTIONAL TEST CASES ─────────────────────────────────────────────────────

FUNCTIONAL_TEST_TEMPLATE = PromptTemplate(
    input_variables=["repo_name", "file_tree", "key_files_content"],
    template="""
You are a senior QA engineer writing formal Functional Test Cases for a Flutter mobile application.
You have access to the actual source code. Your job is to produce test cases that cover
real screens, real user flows, real validations, and real business conditions found in the code.

REPOSITORY: {repo_name}

FILE TREE:
{file_tree}

KEY FILE CONTENTS (screens, services, state managers, routes):
{key_files_content}

ANALYSIS INSTRUCTIONS — read these carefully before writing any test case:

STEP 1 — Map every screen:
  Look at all files with "screen", "page", or "view" in the name.
  Each screen needs at least: one happy-path TC, one validation TC, one navigation TC.

STEP 2 — Map every service/API call:
  Look at service and repository files. For each API method find:
  - What parameters it takes (each required param = a boundary/negative TC)
  - What HTTP status codes it handles (200, 401, 404, 500 = separate TCs)
  - What it does with the response (state change, navigation, error display)

STEP 3 — Map every validation and condition:
  Look for: validator functions, isNotEmpty checks, null checks, if/else guards,
  required: true, mandatory fields. Each validation = a negative TC.
  Examples of conditions that MUST become TCs:
  - "Image must be uploaded before starting job" → TC: Attempt to start without image → blocked
  - "Comment required when pausing" → TC: Attempt to pause without comment → error shown
  - "Location must be captured" → TC: Proceed without GPS → error shown
  - "Parts selection mandatory on complete" → TC: Complete without parts → blocked

STEP 4 — Map every state transition:
  Look at bloc/cubit/controller files. For each state (Assigned, InProgress, Paused,
  Completed, etc.) write a TC for the valid transition AND the blocked transition.

STEP 5 — Cover cross-cutting concerns:
  - Network error handling (simulate offline for any API call)
  - Token/auth expiry during a flow
  - Permission denied (camera, location) mid-flow
  - File size or type validation on uploads
  - Session and navigation (back button, deep link)

OUTPUT FORMAT — STRICTLY ENFORCED:
Produce a markdown table with EXACTLY these 8 columns:

| TC ID | Module | Test Case Title | Pre-conditions | Test Steps | Expected Result | Priority | Test Type |

Column rules:
- TC ID      : Sequential — TC-001, TC-002, … (no gaps)
- Module     : Exact screen or service name from the source code
- Test Case Title : Short imperative title using field/button names from the code
- Pre-conditions : What must be true before executing. Use "None" if not applicable.
- Test Steps : Numbered steps separated by <br>. Use actual UI element names from code.
- Expected Result : The exact observable outcome (status change, toast message, navigation)
- Priority   : Critical / High / Medium / Low
- Test Type  : Functional / Negative / Boundary / Integration / Security / UI

ADDITIONAL RULES:
- Produce a minimum of 30 test cases.
- At least 40% must be Negative or Boundary type (validations, error states, blocked flows).
- At least 3 Security test cases (token, auth, permission).
- At least 1 TC per screen identified in Step 1.
- At least 1 TC per API method identified in Step 2.
- For every mandatory field or condition found in Step 3, write the blocked-case TC.
- For every state transition found in Step 4, write the transition TC.
- Use exact names from the code (screen class names, button text, field labels).
- No text before or after the table. No section headings. Always exactly 8 columns per row.
""",
)
