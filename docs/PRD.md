# PRD: Sneak Peek

*Sneak Peek is an AI agent that checks whether a model's test score is real or fake. Time is limited, so it chooses its checks carefully. Final draft, for review before we build.*

## 1. Problem Statement

### What goes wrong

You train a model to predict something, like which customers will cancel a plan or which patients have a disease. You test it and it scores **97%**. But when it goes live, it works like a coin flip. The test score was fake. Something about the data or the test made the model look better than it really is.

The four most common causes:

1. **A column gives away the answer.** Example, in customer data: `retention_offer_sent` is filled in only after a customer says they want to leave. The model learns "offer sent = customer left". That is useless for customers who have not left yet.
2. **The same person or item is in both the training and the test data.** The model has already seen those rows, so the test is too easy. For example, the same customer, patient or machine can appear in many rows, with some rows in training and some in test. This is a real problem only if the model will be used on new people or items. If it will predict for ones it already knows, it may be fine.
3. **The model sees the future.** The data is in time order, but it was shuffled. So the model trained on newer rows and was tested on older ones.
4. **The data was prepared using everything before it was split.** Encoders, averages, column picking or balancing were done on the full data first, so information from the test leaked into training. This is very common.

### Why this is a real problem

- These mistakes are easy to make and hard to notice. A high score feels like success, so few people check.
- It happens in serious work too. Kapoor and Narayanan (2023) linked this kind of leakage to results that could not be repeated in many science fields.
- The damage shows up late, after the model is already in use or reported. Fixing it then is costly.
- Checking by hand takes experience, and which check to do first depends on the data.

### Why existing tools are not enough

Tools like Deepchecks, Evidently and Giskard run a **fixed list** of tests. Deepchecks already warns about some leaks, such as a column that predicts too well. Cleanlab finds wrongly labelled data. These tools catch many problems. But they do not choose *which* check to do next based on what the last check showed, and they do not think about how long each check takes. When some checks are slow and time is limited, a fixed order can waste the time on harmless checks and never reach the one that finds the real problem.

**Prevention comes first.** If you control the pipeline, the best fix is to stop the mistakes before they happen: split by group or by time, and fit every preparation step inside the training split. Researchers have also built static analyzers that read the code and warn about preprocessing and overlap leaks, and they found leakage in nearly 30% of more than 100,000 public notebooks. Sneak Peek does not replace these. It is for what they cannot cover: a project you did not write (a teammate's repository, the code of a paper, an internal model review), leaks that depend on what a column means, and measuring how much of the score is fake. It runs the pipeline, retrains it and measures the effect. That costs more computing than reading code, which is why the time limit matters.

**Small leakage libraries also exist.** For example, ml-leakcheck checks data and code and has a pull-request gate, tabaudit audits tabular datasets for leakage, duplicates and label noise, and LeakLens combines code checks with retraining after the flagged columns are dropped. So the individual checks are not new, and neither is retraining without a flagged column. Related benchmarks, such as LeakBench for clinical modeling, study agents that introduce leakage themselves. As far as we found, none of these chooses which check to run next under a fixed computing budget.

### Who this is for

Engineers, reviewers and researchers who have a **whole ML project folder**: a teammate's repository, the code of a paper they want to reproduce, or an internal model-review bundle. The raw data, the training code, the saved model and the docs sit together. They want to know if the claimed score can be trusted.

It is **not** for a vendor model where you only get an API and nothing else. Without the data or the code, most checks cannot run, and the tool says so. It also is not a product for teams that already prevent leaks upstream with templates and CI. It is an engineering project and a benchmark that tests one question.

It degrades gracefully. With only the data, the split and the column descriptions, checks 1 to 3 still run. Checks that need more are skipped and listed.

### The problem in one sentence

Many small tools already run leakage checks. What we could not find is a tool that spreads a fixed computing budget across the checks, adapts to each result, and reports its false alarm rate. That is the gap. We also have to show that this smart choosing really beats simpler methods. That is what this project tests.

### Why time cost matters

On a small table of 10,000 rows, every check runs in seconds, so nobody would skip one. Time limits matter for big pipelines (for example, calculations over millions of rows, or tuning settings inside the pipeline) and for systems that check hundreds of models every day. The project includes such big cases. If time cost turns out not to matter, we say so honestly.

### The idea we are testing

It is already known that these flaws exist. It is only a guess that an agent which chooses checks smartly can save real time compared to simpler methods. The AI does two separate jobs: it **chooses the next check** (the planner), and it **reads column descriptions** (check 3). We test the two jobs separately, because the AI may help with one and not the other. If the guess is wrong, that is still a valid result.

## 2. Proposed Solution

### Overview

We build an **agent that checks a model's claimed score**. It works on models that predict from tables of data (for example, "will this customer cancel: yes or no" or "does this patient have the disease: yes or no").

It has two layers:

- **Layer 1, folder intake.** It reads a project folder and writes down what the case is: where the data is, the split, the pipeline, the claimed score, the column roles. The result is a file called the **audit manifest**.
- **Layer 2, the auditor.** It reads the manifest and has a toolbox of **8 checks**. Some are quick and some are slow. It also has a **time limit that is not enough to run every check**. After each check, it looks at the result and picks the next one. At the end it writes a short report, and it is allowed to say "I can't tell".

The idea we test: choosing checks smartly under a time limit gives better answers per minute spent than simpler methods.

### Two ways to run it

- **Folder Mode (for users).** `sneak-peek init <project folder>` reads the project, drafts the manifest, shows what it found, guessed or could not find, and asks the person to confirm. Then the audit runs.
- **Manifest Mode (for the benchmark).** `sneak-peek audit audit_manifest.json` skips the folder reading and audits a ready manifest. All benchmark cases come with clean manifests. This keeps folder-reading mistakes out of the main comparison between the agent and the other methods.

**Setting the time limit.** Before running an audit, `sneak-peek audit --estimate` (and the same preview interactively in Folder Mode) shows the estimated total time, quick-check time, and retraining-check range before asking the user to choose. Users can pick a named preset aligned with the benchmark tiers—`quick` (25%), `standard` (40%, default), `thorough` (60%), or `full` (100%)—or give a custom wall-clock limit (for example `15m`) or custom percentage. `standard` (40%) is a starting default; Track A results will set the recommended default in the README. The minimum useful budget floor is enough time for the 3 quick checks plus 1 retrain; if the user picks less, the tool warns clearly about what can and cannot run. The estimate gets better after the reproduction gate, so the chosen preset is turned into seconds again from the final estimate, and the tool shows that number before the audit starts. If the estimated full audit takes only a few seconds (below a configurable time threshold in settings, starting value 30 seconds, measured on the estimated total time and not on the number of rows), it skips asking for a budget, tells the user, and runs `full`.

### Layer 1: Folder intake

The intake scans the project for data files (CSV, Parquet), saved models (`.pkl`, `.joblib`), Python scripts, README files and data dictionaries. It produces two things:

1. **`audit_manifest.json`**: the paths it found, the settings it could work out, and an explicit `null` for anything missing.
2. **A pipeline adapter**: a small file that exposes the project's pipeline as the two functions the auditor needs (`prepare` and `fit`, see the pipeline contract).

An example manifest:

```json
{
  "raw_data_path": "data/raw_events.parquet",
  "split_indices_path": "artifacts/split_idx.json",
  "model_path": "artifacts/lgbm_model.joblib",
  "pipeline_path": ".sneak_peek/pipeline_adapter.py",
  "target_column": "churned",
  "positive_class": 1,
  "claimed_score": { "metric": "pr_auc", "value": 0.96 },
  "entity_column": "customer_id",
  "date_column": "event_timestamp",
  "deployment_target": null,
  "column_descriptions_path": "docs/data_dictionary.csv",
  "sources": {
    "target_column": "found_in_code",
    "claimed_score": "found_in_docs",
    "entity_column": "found_in_code",
    "date_column": "user_confirmed",
    "deployment_target": "missing"
  }
}
```

**Null instead of guessing.** Every field has a source: `found_in_code`, `found_in_docs`, `user_confirmed` or `missing`. A value guessed from a column name alone is not allowed. It stays `null` until the person confirms it. A role counts as found only with evidence, for example a call like `GroupKFold(groups=customer_id)` in the code. Who the model is for (new people or items, or ones it already knows) and when each column becomes known are never worked out by the tool. If the docs do not say, they stay `null`, the checks that need them are skipped, and the report says "not enough information".

**The reproduction gate.** Before any budget is spent, the tool runs the pipeline once on the found split and compares the result with the claimed score. This runs in both modes. The core of the gate (run, compare, write the failure report) is part of the auditor itself and is built in the first weeks, so Track A uses it from the start. Folder Mode only adds the intake-specific failure reasons and the option to type in a missing claimed score.

- If it matches, the audit starts.
- If it does not, the audit stops and writes an **ingestion failure report**: what was run, the reproduced score, the claimed score, the difference, and likely reasons (different seed, different library version, missing split, wrong score type or "yes" class).
- The tolerance is not a fixed number. The first run is the reproduction itself. If it already lands within the minimum tolerance from settings, the audit goes on with that one run. If it misses, a second run with a different seed measures the spread, and the larger of that spread and the minimum is used. This keeps the gate cheap on big pipelines.
- If the project does not state a claimed score, the person can type it in.

**Safety.** Folder Mode runs someone else's code. So it runs in a temporary copy of the project, never in the original, with no network access where the system allows it, and with limits on time and memory. It refuses to run any project code unless the person adds `--trust`. This is not a full security boundary. For code you do not trust at all, use a container or a virtual machine.

**Version 1 scope.** The intake handles standard Python scripts and saved scikit-learn pipelines. The adapter is built only from fixed templates (for example, by wrapping a saved scikit-learn Pipeline object). It is never written by the AI. The AI is used only to read README and data-dictionary text. If a project does not match a supported pattern, the tool says it cannot build an adapter, gives the reason, and points to the "how to wrap your pipeline" guide. Messy multi-cell notebooks are left for a later version. A saved pipeline object cannot show a leak made earlier, on the raw data, before the pipeline. Check 8 is the check that covers that.

**If the project is not in the right shape.** The pipeline contract document has a short guide, "how to wrap your pipeline", with a before-and-after example, so a person can turn their notebook code into `prepare` and `fit` by hand.

### What the auditor needs

The manifest points to these inputs. Layer 1 finds them, or the benchmark builds them.

| What | Why the auditor needs it |
| --- | --- |
| Raw data, before any cleaning or feature building | To redo the preparation inside a different split |
| Which rows were used for training and which for testing | To look for repeated rows between them |
| The pipeline in two separate steps: prepare the data, then train the model | To retrain with a different split, and to move the preparation inside the split |
| The model that was originally trained | To see which columns it relies on most |
| The claimed score, which kind of score it is, and which answer counts as "yes" | To repeat the claim using the same measure |
| The column that says which rows belong to the same person or item (for example, a customer ID), and the date column, if they exist | For the whole-group and time checks |
| Who the model is for: new people or items, or ones it already knows | Decides whether repeated people or items are a problem |
| A description of each column, including when it becomes known | For the "was it known?" check |

If something a check needs is missing, the agent skips that check and says "not enough information". It never guesses.

### The 8 checks

Checks 1 to 3 are quick and give hints. Checks 4 to 8 retrain the model, so they take longer.

| # | Check | What it does | What it tells us | Time cost |
| --- | --- | --- | --- | --- |
| 1 | One-column test | Tests how well each column alone predicts the answer | A hint of a leaking column. A column can also be strong for good reasons, and a leak spread over several columns can be missed | Low |
| 2 | Repeated-rows check | Looks for identical or almost identical rows in both training and test | How many test rows have a twin in training | Low |
| 3 | "Was it known?" check | The AI reads the column descriptions and says whether each column is known, not known or unsure at prediction time | A hint of a leaking column. A person should confirm | Low (its AI seconds count against the time limit) |
| 4 | Shuffled-answers check | Repeats the data preparation and training with the answers shuffled randomly, many times | Leaks where the answers are used while preparing the data (encoding with the answers, or picking columns using the answers before the split). It does not find repeated rows | Medium |
| 5 | Remove-columns check | Removes the flagged columns and retrains | How much those columns matter. It does not prove a leak | Medium |
| 6 | Whole-group holdout | Retrains with some whole groups (all the rows of the same person or item) kept out of training | The score on people or items the model has never seen. It matters when the model is for new ones | Medium |
| 7 | Time split | Trains on older rows and tests on newer rows | The score when the test is in time order. A drop can be normal change over time, so it only means the original test was too optimistic, not that there was a leak | Medium |
| 8 | Prepare-inside-the-split check | Redoes the whole preparation using only training rows. Focused on mistakes that matter for tree-based models: encoding with the answers, averages over all data, balancing before the split, picking columns using the answers | A broken rule, and how much it changed the score | High |

Fitting scalers or gap-fillers on all the data is also reported as a broken rule. The agent then measures how much it changed the score. For some models (like tree-based ones) the change is often small, and for others (like linear models) it can be large, so nothing is assumed in advance.

Each check gives an **estimated time cost before it runs**, so the agent can compare "how much will I learn" with "how long will it take". The real time is logged too. All checks are normal code, except check 3, which uses the AI.

Because check 4 (shuffled answers) retrains once per shuffle, too many full-dataset shuffles would dominate the 100% total and distort what 25%, 40%, and 60% budgets mean. It therefore uses a small configurable shuffle count (starting value 10 within the allowed range of 5 to 10, with optional early stopping after the first 5 if they are all near random) and/or a capped subsample on large datasets so its cost stays genuinely Medium. Without a subsample, 5 to 10 retrainings would make it the most expensive check, so on large data the subsample is the default. With only a few shuffles the chance range is rough, so check 4 counts as evidence only when the shuffled scores are clearly above the always-guess score.

### How time cost is estimated

Time cost is not taken from fixed numbers. The tool times the user's own pipeline on **three small samples** (for example 5%, 10% and 20% of the rows), fits a simple curve through them, and limits how far it extrapolates. One sample is not enough, because joins, sorting and deep trees do not grow in a straight line. For every run the tool reports how far the estimate was from the real time.

**Two-stage timing.** The three small samples (5%, 10%, 20%) are used for the fast `--estimate` preview before the reproduction gate runs. Once the reproduction gate runs the pipeline at 100% size (including its extra seed run, if one was needed), those exact measured `prepare` and `fit` timings are reused directly to update the check cost estimates—no extra small samples are run after the gate.

**Per-check costs.** Time estimation only times the user's pipeline (`prepare` and `fit`), never all 8 checks, and derives each check's cost from those two numbers:
- Checks 1–3: timed directly in seconds (check 3 includes its measured AI time).
- Check 4 (shuffled answers): `number_of_shuffles × one_retrain` (on its configured subsample, if any).
- Checks 5, 6, 7: about 1 retrain each.
- Check 8 (prepare-inside-the-split): about 2 preparation runs plus 1 retrain.

The sum of all applicable checks defines "100%".

Three separate timers are kept for each audit: **intake and reproduction time**, **model-training and check time**, and **AI time**. Any wall-clock time spent running estimation samples is counted inside the **intake and reproduction time** timer and shown to the user.

**What counts against the time limit.** Check 3 is a check like the others, so the AI seconds it uses count against the time limit. For check 3 the estimate is the measured AI time of a typical call. The seconds are measured once and saved with the check's result, so every method that runs check 3 pays the same amount. The planner's own AI time (the calls that choose the next check) is reported separately and is not charged in the main comparison, because the simple rules have no such cost. We also run a second analysis in which the planner's AI time is charged. If the agent's advantage disappears when it is charged, the results say so.

### How the agent works

The reproduction gate must pass first. Then:

1. **Look (free).** Compare the claimed score with the score you get by always guessing the common answer. Look at class balance and which columns the model relies on. Check the split: do training and test share the same people or items, or overlap in time?
2. **Choose.** Pick the check that should teach the most for its time cost, using what it knows so far and the time left.
3. **Run and read.** Run it and record what it found and how long it took.
4. **Repeat** until the time is used up (keeping a small reserve) or the answer is clear.
5. **Measure.** Use the reserve for one last retraining without the problems found.
6. **Report.**

Version 1 uses an AI (an LLM) to choose, in a plain Python loop (LangGraph is optional). A small learned chooser (a contextual bandit) is a bonus goal. We decide how it learns before building it.

### What the agent remembers

The checks share one notebook of what has been found (leaky columns and split problems). When a leak is confirmed, later checks run without it. Otherwise a strong leak would hide other problems. Checks that were not run are never treated as "no problem here"; the report lists them. If time runs out after a leak is found but before the final retraining, the effect is reported as "not measured". We never fill in a made-up number.

### How the agent decides (rules and statistics)

- **Main score:** PR-AUC (a score that works well when the "yes" answer is rare), shown next to how rare "yes" is. The original score also stays visible. F1 is used only with a cut-off chosen without looking at the test.
- **What counts as a real finding:** the score change, measured on the same rows with both versions, must be clearly more than chance (the 95% range does not include zero). It must also be bigger than a size set before testing begins. Starting values: a drop of 10 points or more is major, 3 to 10 is minor, under 3 is noise.
- **Chance range:** resample the test predictions (not the whole retraining, which is far too slow). For grouped or time data, resample whole groups or time blocks. Repeat with different random seeds.
- **Picking checks changes the odds:** the agent picks checks based on earlier results and then reports the biggest finding. That makes false alarms easier. So the final score is measured on a separate, untouched part of the data, and the false alarm rate is measured on clean practice cases. The untouched part is carved out only if it still has enough "yes" rows (a minimum set in settings, starting value 200). On a small dataset that would not be true, so the tool uses the original test split instead and the report says "elevated adaptive false-alarm risk". We check this rule with a simulation.
- **When we say "leak":** only the leak-specific checks (1, 2, 3, 4 and 8) can support that word. Whole-group holdout and time split only show how the score changes. A drop in the time split alone is reported as "the original test was too optimistic for time-ordered data".
- **Repeated people or items** are a problem only if the model is for new ones.
- **Removing a column** only shows how much it matters. It never proves a leak by itself.

### What the report looks like

The report has three parts: **Sure about** (hard evidence, like test rows with a twin in training, or a column that the description says is recorded after the outcome), **Looks suspicious** (hints), and **Effect on the score** (measured). It also lists the checks that were not run. It can say "I can't tell" or "several problems are possible".

The corrected number is called the **score under the stated clean test**. It comes with its chance range and the "always guess" score next to it. It is not called the "true score", because whole-group holdout and time split measure different situations. If no fair test is possible, the report says "can't be measured".

If the reproduction gate fails, there is no audit report. The tool writes the ingestion failure report described above instead.

### Worked example

Here is one example, using customer data. A churn model turns 2 million event rows into 10,000 customers (27% of them leave). Retraining its full pipeline takes about 20 minutes, so the time limit matters. It claims 97% correct and a PR-AUC of 0.96. Always guessing "nobody leaves" would give 73% correct and a PR-AUC of 0.27. So the claim looks suspicious.

- **Look (free):** training and test share no customers, and the split is in time order, so a customer or time problem looks unlikely. One column has about 80% of the model's attention.
- **Check 1, one-column test (low):** `retention_offer_sent` alone predicts who leaves with a score of 0.98 out of 1.
- **Check 3, "was it known?" (low):** the column description says it is filled in when a customer calls to cancel. So it is not known at prediction time. This is strong evidence of a leak.
- **Check 5, remove the column (medium):** retraining without it drops PR-AUC from 0.96 to **0.52**, and the drop is clearly more than chance. That is a major effect, and it is also the final measuring step.

The time is almost used up. The shuffled-answers check, the time split and the prepare-inside-the-split check were not run, and the report says so. A simple rule like "repeated IDs, so run whole-group holdout" would have wasted a medium-cost run on a check that the look step had already made unlikely.

Report: **Sure about:** the column is recorded after the outcome. **Effect on the score:** PR-AUC of 0.52 when retrained without that column (range 0.49 to 0.55), compared with 0.27 for guessing. So the model has some real skill, but not much. **Not checked:** shuffled answers, time split, prepare-inside-the-split. If the score had fallen to 0.27 or lower, the report would say the model has no skill beyond guessing the common answer.

### How we will test it

We test in **two separate tracks**, so that mistakes in reading folders never mix with the science.

| Track | Input | What it measures |
| --- | --- | --- |
| **Track A: the auditor benchmark (the core science)** | Manifest Mode, with clean manifests | How often it finds the real flaw, how often it names the right flaw, false alarms on clean cases, score error, and the quality-against-time curves at 25%, 40%, 60% and 100% of the time, against the other methods |
| **Track B: the folder intake stress test (the product side)** | Folder Mode, on 5 to 10 messy real or synthetic project folders | For each manifest field: correct, wrong, correctly `null` or wrongly `null`. Wrong values that are not `null` (guesses) are counted separately because they are the dangerous ones. Also the reproduction gate pass rate and the reasons for failures |

**Practice cases (Track A).** Most come from code that plants flaws into 10 to 15 clean datasets from different fields (for example, customers, patients, loans and machines). The minimum for the study to go ahead is 8 datasets. A few are big, slow pipelines (about 1 million rows, at most 3). Another 10 to 15 cases are real or held-back examples, each with proof that it is leaky (the minimum is 5). The planted flaws: a leaking column (weak to strong), repeated rows across the split, ignored time order, preparation mistakes (encoding with the answers, averages over all data), and several flaws at once. Some cases hide the column names (`col_17`). Some are **decoys**: they have dates and repeated IDs but were split correctly, and the real leak is somewhere else. Some are **clean cases** with no flaw, including ones with columns that are legitimately strong.

**Not fooling ourselves.** Cases made from the same dataset stay together when we split practice cases from final test cases. We lock the thresholds, the prompts and the tuned check order before the final run.

**Correct answer.** Every case has a fair "clean test" and its correct score, written down before any agent runs. The agent never sees it.

**Flaw types we hold back.** No check is built for them. Success means saying "I can't tell" or "several problems are possible", not naming the flaw.

**Column descriptions.** The "was it known?" check depends on column descriptions, so they must not give the answer away by design. For planted cases, the description of a leaky column is written in one of four styles: clear, vague, silent or misleading, and the style is saved in the answer key. Results for check 3 are reported separately for each style. For real cases we use the dataset's own documentation.

**Written predictions.** Before the final run, we write down where we expect the agent to beat the simple rules (for example decoys, multi-flaw cases and heavy cases at low budgets) and where we expect a tie. We report results by case type (planted flaw, decoy, multi-flaw, clean, real, held-out flaw type and heavy), so a tie is still a finding.

**Compute plan.** Retraining is the expensive part, so each check is run at most once for each case and each set of removed columns, and the result and real seconds are saved. Every method and budget level is then replayed from the saved results. We write the compute plan before the first sweep, keep the 1-million-row cases to 3 or fewer, and report the cost per case.

**The AI's two jobs.** Every method is run with check 3 switched on and with check 3 switched off. That separates the **planner effect** (does choosing checks with the AI beat simple rules?) from the **check 3 effect** (does reading column descriptions find leaks that code cannot?). The simple rules can use check 3 as well, so the comparison stays fair. The results say which of the two jobs, if either, beats the simple rules. The replay cache makes the second run cheap.

**Methods we compare against (same time limit):**

- Best fixed order (tuned on practice cases only)
- Simple rules that look only at the first summary (repeated IDs: run whole-group holdout; date column: run time split; one dominant column: run the one-column test)
- Simple rules that also react to results (they see the same results as the AI agent)
- The AI agent
- Random choice
- A plain AI with no checks, given only the score and the column names
- A perfect "oracle" that knows the flaws (defined for one flaw and for several)
- Deepchecks, as the existing tool we must compare against
- Optional, and time-boxed to 2 days in total: a static code analyzer, ml-leakcheck and LeakLens. If time is short, we skip them and say so

Each method runs at several time limits: 25%, 40%, 60% and 100% of the time needed to run all checks. We plot how good the results are against the time used.

**What we measure:**

- How often it finds the real flaw
- How often it names the right flaw ("can't tell" counted separately)
- False alarms on clean cases
- How far its score is from the correct score
- Time per audit, with the three timers reported separately, and the results again with the planner's AI time charged against the time limit

We give confidence ranges, grouped by source dataset. The AI's randomness setting and the seeds are fixed, runs are repeated, and every step is logged.

**Honest results.** If the "rules that react to results" method matches the AI agent, or if all checks fit in the time limit even at realistic size, we report that as the result. The write-up also includes at least one case where the agent was wrong, and why.

### Scope

**In scope:** table data with yes/no predictions, any model that follows the usual fit-and-predict pattern (gradient boosting is the main one we test), Manifest Mode, Folder Mode for standard Python scripts and saved scikit-learn pipelines, the reproduction gate, the 8 checks with time costs, the shared notebook, the three-part report, the practice cases with decoys and clean cases, and the comparison with other methods. Results apply only to what we actually tested, so we do not claim it works for every model or dataset.

**Out of scope for version 1:** deep learning, images and text, fixing the flaws automatically, a web app, messy multi-cell notebooks in Folder Mode, full container-level isolation, fairness, drift monitoring, explaining models, and checks for test-set reuse or data shift (maybe later). Two bonus goals if time allows: a learned chooser, and a check that trains a classifier to tell training rows from test rows.

### How general is it?

**Short answer:** it is built to work with different datasets and different models, but version 1 is only tested on a limited set. We will not claim it works for everything.

**Nothing is hardcoded to one dataset or model:**

- **Columns:** the agent never relies on column names. Roles (the answer column, the column that says which rows belong to the same person or item, and the date column) come from evidence in the project or from the person. Customers are only an example; the same idea applies to patients, loans, machines or anything else whose rows belong to a person or thing. If one is missing, the checks that need it are skipped.
- **Models:** the agent only needs to retrain the pipeline on a new split and get predictions from it. Any model that follows the usual fit-and-predict pattern (for example, scikit-learn style) can be plugged in.
- **Time costs:** they are estimated by timing small samples of the user's own pipeline, not taken from fixed numbers.
- **Settings:** the score type, the size thresholds (the 10 and 3 points), the time limits and presets (`quick` 25%, `standard` 40%, `thorough` 60%, `full` 100%), the small-data threshold for skipping the budget prompt, the sample sizes for time estimates, the minimum number of "yes" rows for the untouched slice, check 4's shuffle count (starting value 10, allowed range 5 to 10, with optional early stopping and/or a capped subsample on large datasets) and the random seeds all live in one settings file. The values in this PRD are starting values.
- **Check 8:** it reports broken rules and measures the change, so it works for any model. How big the change is depends on the model.

**What is limited in version 1:**

- Tables of data only (no images or text).
- Yes/no predictions. Predictions with several categories, or numbers, need a different score. Most checks carry over, so that is a later step.
- Data that fits on one machine. Very large data is sampled for the checks.
- The main tests use gradient boosting. We add a small test with one other model type (for example logistic regression) to show the agent is not tied to one model.
- The checks cover four kinds of flaw only.
- Folder Mode handles standard scripts and saved scikit-learn pipelines only.

### What could go wrong

- **The time limit feels fake.** On small data every check is quick. Fix: include big slow cases, test several time limits, and report honestly.
- **Simple rules may be as good as the AI.** That is a real result, and we report it. The AI's two jobs are tested separately, so a tie in one job still leaves the other job to report.
- **The AI may guess the leak from column names.** Fix: hide names, and use leaks that need the column descriptions to spot.
- **Our test cases may be too easy.** Fix: held-back flaws, decoys, real leaky datasets, and splitting by source dataset.
- **Luck and cherry-picking.** Fix: a separate untouched test part when the data is big enough, careful score comparisons, and thresholds fixed in advance.
- **Folder reading makes mistakes.** Fix: the core benchmark never depends on it (Track A uses manifests), roles come only from evidence, the reproduction gate stops bad intake early, and Track B measures it honestly.
- **Running other people's code is risky.** Fix: temporary copy, no network, limits, and `--trust`.
- **Building too much.** If we fall behind, we protect the benchmark, the baselines, check 3 and the reproduction check, and cut in this order: (1) the optional existing-tool references (static analyzer, ml-leakcheck, LeakLens), (2) the shuffled-answers check (check 4, narrow and expensive), (3) the number of real cases, down to the minimum of 5, (4) Folder Mode moves to the next version, and Manifest Mode stays the core (the reproduction gate stays, because it is part of the auditor), (5) only as a last resort, the "was it known?" check (check 3).
- **Believable flawed data takes the longest to make.**

### Time needed

About **12 to 14 weeks with Folder Mode**, or 10 to 12 weeks for the core alone. Folder Mode is built last, so the core benchmark finishes on schedule even if Folder Mode slips.

| Weeks | What gets built |
| --- | --- |
| 1 to 3 | Pipeline contract and wrapping guide, manifest format and loader, metrics, the core reproduction gate, time estimator, statistics, shared notebook, the free look. Start choosing datasets |
| 3 to 5 | Benchmark: case format, base datasets, generators, flaw injectors, decoys, clean cases, real and held-out cases, answer keys, scoring |
| 5 to 7 | The 8 checks |
| 7 to 8 | The AI chooser, decision rules, the agent loop, the report, run logs, command line |
| 8 to 10 | Baselines (Deepchecks first, optional tools time-boxed), the replay cache, budget sweeps |
| 10 to 11 | Freeze the protocol, Track A final run with check 3 on and off, second model test, failure analysis |
| 11 to 13 | Folder Mode: scanner, role finder, safe execution, adapter, the intake extras of the gate, `init` command, Track B |
| 13 to 14 | README, write-up, posts, release, spare time |

### Why this project is worth building

It mixes ML knowledge (leaks, splitting, testing, uncertainty) with agent building (making decisions under a time limit). Its value comes from a fair test, not from the word "agent". A resume line to aim for, with real numbers filled in only after testing: *"Built an auditor that checks tabular ML test scores under a time budget; compared an AI chooser against rule-based and fixed-order methods on N leak cases and clean cases at the same time budget, measuring correct findings, false alarms, score error and time cost."*
