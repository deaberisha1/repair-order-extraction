# repair-order-extraction

Turns free-text messages sent to a device repair shop into validated structured
records, and measures per-field accuracy against a hand-labelled answer key.

## What it does

A customer writes something like:

    hi my dell xps 13 wont turn on since yesterday, can i bring it monday?
    reach me at dea.b@gmail.com

The pipeline returns:

    is_order:            true
    device:              "dell xps 13"
    fault:               "wont turn on"
    preferred_date_raw:  "monday"
    preferred_date:      2026-12-21
    contact:             "dea.b@gmail.com"
    urgency:             null

A field the customer never mentioned stays empty. It is never guessed.

## Running it

These steps assume a machine that has never seen the project. Python 3.10 or
later is required.

1. Clone and enter the project.

       git clone https://github.com/deaberisha1/repair-order-extraction.git
       cd repair-order-extraction

2. Create a virtual environment and activate it.

   Windows:

       python -m venv .venv
       .\.venv\Scripts\Activate.ps1

   macOS or Linux:

       python3 -m venv .venv
       source .venv/bin/activate

3. Install the dependencies.

       pip install -r requirements.txt

4. Get a free Groq API key at https://console.groq.com/keys. No card is needed.

5. Copy `.env.example` to `.env` and paste your key into it.

       GROQ_API_KEY=gsk_your_key_here
       GROQ_MODEL=openai/gpt-oss-20b

6. Run the unit tests. There are 69 of them and they need no API key, because
   the extractor tests use a fake client.

       python -m pytest tests/ -q

7. Run the full extraction and scoring.

       python -m src.cli --delay 7

The free tier allows 10 requests per minute, so `--delay 7` keeps the run inside
that limit. A full run takes about four minutes.

Useful flags: `--limit 5` runs only the first five messages, `--model` picks a
different model, `--save data/predictions.jsonl` writes every prediction next to
its expected answer, and `--no-cache` forces fresh API calls.

Responses are cached in `data/.cache/` by model, prompt and message, so running
the same experiment twice makes no API calls. Changing the prompt changes the
key and the cache refills on the next run.

## How it works

`src/schema.py` defines the record as two pydantic models. `ExtractedFields` is
what the language model is allowed to produce. `Record` adds `preferred_date`,
which only the code fills in.

`src/extract.py` sends one message to the model with the schema attached as a
JSON schema constraint, then validates the reply against the same pydantic
class. If validation fails, it retries once with the error fed back. A second
failure is recorded as a failed extraction rather than crashing the run.

`src/dates.py` turns a date phrase into a calendar date, using only the standard
library.

`src/dataset.py` loads the messages and their expected records.

`src/score.py` compares predictions to expectations field by field.

`src/cli.py` is the command that runs everything and prints the table.

`src/cache.py` stores responses so that repeated runs cost nothing.

`tests/` covers all of this without touching the network.

## The record format

| field | type | may be empty |
| --- | --- | --- |
| is_order | boolean | no |
| device | string | yes |
| fault | string | yes |
| preferred_date_raw | string | yes |
| preferred_date | date | yes |
| contact | string | yes |
| urgency | "urgent" or "flexible" | yes |

Four rules are enforced in code rather than asked for in the prompt:

Values that mean "I don't know" become empty. The model rarely returns `null`;
it returns `"unknown"`, `"N/A"`, `"not specified"` or an empty string. All of
these are mapped to `null` before validation.

A record where `is_order` is false and any other field is filled is rejected as
contradictory.

A `preferred_date` cannot exist without a `preferred_date_raw` it came from, so
a date can never appear that the customer did not express in words.

Unknown keys are rejected, and over-long values are rejected, which catches the
case where the model dumps the whole email into one field.

## Labelling rules

The same rules are used in the answer key and in the prompt, so a disagreement
is a real disagreement and not a misunderstanding about what a field means.

1. `is_order` is true whenever the customer describes a problem with a device of
   theirs. They do not have to ask for a repair explicitly.
2. `device` is the device phrase as written, brand and model included, with "my"
   removed. A phrase like "a device i have at home" names no device.
3. `fault` is the core problem in the customer's words, not a diagnosis. Two
   problems become one comma-separated string.
4. A vague complaint is a fault, not a missing value. "acting weird" is a fault.
5. `preferred_date_raw` is the time expression only, copied verbatim. Vague
   phrases such as "next week" stay here unresolved rather than being guessed or
   dropped. "asap" is urgency, not a date.
6. `urgency` is set only on an explicit signal, never inferred from how serious
   the fault sounds.

## Results

Model: `openai/gpt-oss-20b` unless stated, 30 messages, temperature 0.

The "gold non-empty" column counts only rows where there was something to
extract. Four of the thirty messages are not orders, so every field is empty in
the answer key for those rows, and counting them inflates the score.

The "relaxed" column applies only to `device` and `fault`, the two genuinely
free-text fields. It counts a value as correct when at least half the words
overlap, so that "screen completely black" and "screen is completely black"
count as agreement. Exact match remains the primary number; the relaxed one is
there to show how much of the gap is wording rather than comprehension.

### Before prompt changes, gpt-oss-20b

| field | all rows | gold non-empty |
| --- | --- | --- |
| is_order | 23/30 (76.7%) | - |
| device | 23/30 (76.7%) | 18/25 (72.0%) |
| fault | 6/30 (20.0%) | 2/26 (7.7%) |
| preferred_date_raw | 24/30 (80.0%) | 9/15 (60.0%) |
| preferred_date | 29/30 (96.7%) | 11/12 (91.7%) |
| contact | 28/30 (93.3%) | 13/15 (86.7%) |
| urgency | 30/30 (100%) | 4/4 (100%) |

Records fully correct: 5/30 (16.7%). Failed extractions: 0.

### After prompt changes, gpt-oss-20b

| field | all rows | gold non-empty | relaxed |
| --- | --- | --- | --- |
| is_order | 30/30 (100%) | - | - |
| device | 28/30 (93.3%) | 23/25 (92.0%) | 23/25 (92.0%) |
| fault | 17/30 (56.7%) | 13/26 (50.0%) | 24/26 (92.3%) |
| preferred_date_raw | 29/30 (96.7%) | 14/15 (93.3%) | - |
| preferred_date | 30/30 (100%) | 12/12 (100%) | - |
| contact | 30/30 (100%) | 15/15 (100%) | - |
| urgency | 30/30 (100%) | 4/4 (100%) | - |

Records fully correct: 16/30 (53.3%). Failed extractions: 0.

The baseline above has no relaxed column because the relaxed metric was added
after that run, and re-running the old prompt would have cost a day's quota for
a number that only confirms what the after-run already shows.

### After prompt changes, gpt-oss-120b

| field | all rows | gold non-empty | relaxed |
| --- | --- | --- | --- |
| is_order | 30/30 (100%) | - | - |
| device | 30/30 (100%) | 25/25 (100%) | 25/25 (100%) |
| fault | 13/30 (43.3%) | 9/26 (34.6%) | 21/26 (80.8%) |
| preferred_date_raw | 29/30 (96.7%) | 14/15 (93.3%) | - |
| preferred_date | 30/30 (100%) | 12/12 (100%) | - |
| contact | 30/30 (100%) | 15/15 (100%) | - |
| urgency | 29/30 (96.7%) | 3/4 (75.0%) | - |

Records fully correct: 12/30 (40.0%). Failed extractions: 0.

Both models were run through the same pipeline with the same prompt. The only
difference is the `--model` flag.

### What the comparison shows

Bigger is not simply better here. The larger model is better at the structural
fields: it identified a device on every message, including the vague ones such
as "my phone is acting weird" and "my computer thing", where the smaller model
returned nothing.

The smaller model is better at staying inside the customer's words. On `fault`
it scores 92.3% relaxed against the larger model's 80.8%, because the larger
model paraphrases more freely: it rewrote "faulty charging port" as "charging
port only charges when cable held at an angle". That freedom costs it on a task
whose whole point is copying rather than rewriting.

The net effect is that the smaller model produced more completely correct
records, 16/30 against 12/30. For this task I would keep gpt-oss-20b, which is
also the cheaper and faster of the two, and spend the effort on the device field
rather than on a larger model.

## What went wrong, and what I changed

### Mistake 1: is_order said false when the customer never asked outright

Seven messages were marked as not being orders when they were. All seven errors
went the same way; the model never mistook a non-order for an order.

Two things caused it. Most of the seven describe a broken device without ever
asking for a repair, such as "the charging port on my samsung a54 seems loose",
and the model treated the missing request as meaning no order. The other case,
m05, asked "do you have availability on wednesday?" and the model folded that
into my own instruction that opening-hours and price questions are not orders.
My prompt caused that one.

This mistake was far more expensive than it looks. Because the schema forces
every other field to be empty when `is_order` is false, one wrong boolean
destroys the whole row. Every single `device` error and both `contact` errors
came from these seven rows. On rows where `is_order` was right, `device` was
correct every time.

I rewrote the rule so that describing a broken device is enough, and narrowed
the exclusion so that asking about availability counts as an order.

### Mistake 2: the model copied whole phrases instead of the part asked for

The model returned "noisy fan, overheats after about ten minutes" where the
answer key says "noisy fan, overheats", and "would friday be possible?" where
the key says "friday". The same habit affected `fault` on seventeen rows and
`preferred_date_raw` on five.

The original prompt asked for the fault "in short form", which was too abstract
to act on. I replaced the abstract wording with concrete before-and-after
examples for both fields. The examples are invented rather than taken from the
thirty messages, so the prompt is not fitted to the data it is scored on.

The design absorbed most of this error on the date side. `preferred_date` scored
96.7% while `preferred_date_raw` scored 80%, because the resolver finds the
weekday inside the longer phrase and still returns the right date.

After the change, `preferred_date_raw` reached 93.3% on gpt-oss-120b and
`preferred_date` reached 100%. The `fault` field improved but stayed low, which
led to the third finding below.

### Finding 3: most of the remaining fault errors are the metric, not the model

On both models every field except `fault` scores at or near 100%. On
gpt-oss-120b `is_order`, `device`, `contact` and `preferred_date` are all 30/30;
on gpt-oss-20b four of the seven fields are perfect. A model that reads thirty
messages correctly on five fields has not suddenly stopped understanding faults
on the sixth.

Looking at the remaining mismatches explains it:

    expected 'screen completely black'            got 'screen is completely black'
    expected 'stopped connecting to console'      got 'stopped connecting to the console'
    expected 'gets stuck, everything disappears'  got 'gets stuck and everything disappears'
    expected 'battery drains fast'                got 'battery drains really fast'
    expected 'completely dead'                    got 'dead'

These are the same fault described in slightly different words. Exact string
matching counts every one of them as an error.

I added a relaxed metric for the two free-text fields: a value counts as correct
when at least half of its words overlap with the expected value. `fault` moves
from 50.0% exact to 92.3% relaxed on gpt-oss-20b, and from 34.6% to 80.8% on
gpt-oss-120b. Those gaps are wording, not comprehension.

The relaxed metric is deliberately not a replacement. It still rejects genuine
errors, such as "faulty charging port" against "charging port only charges when
cable held at an angle", and "green line running down the side" against "green
line on screen". Reporting both numbers says more than either alone: how often
the model produced my exact words, and how often it identified the same problem.

A handful of the remaining errors are arguably mine rather than the model's. On
m29 both models returned "next week" where my key says "sometime next week", and
the stricter reading of my own rule, which asks for the time expression only,
favours the model. On m11 gpt-oss-120b returned "acting weird, freezes, screen
goes funny" where my key drops the first clause. A larger project would have a
second labeller and measure agreement between the two keys before blaming the
model.

The two remaining `device` misses on gpt-oss-20b, m11 and m12, are real. Both
messages name the device only loosely, as "my phone" and "my computer thing",
and the smaller model treated them as not naming a device at all even though the
prompt says a loose name still counts. The larger model handled both.

## Decisions and why

**The model never sees the date the message arrived.** It cannot work out a
calendar date because it does not have the information needed to do so. It can
only copy the customer's words. The resolver converts those words to a date
afterwards, in code that is covered by unit tests. Language models are
unreliable at calendar arithmetic and Python is not, so the work is split along
that line.

**Two date fields instead of one.** `preferred_date_raw` holds what the customer
said and `preferred_date` holds the resolved date. A phrase like "sometime after
the holidays" has no correct calendar date, so inventing one would be wrong, but
discarding it would throw away something the shop needs. Keeping both means
nothing is lost and nothing is invented. A record where the raw phrase is
present and the date is empty is exactly the set of orders that need a phone
call, which the `needs_date_followup` property exposes.

**Validation happens after the schema constraint, not instead of it.** The
provider's strict JSON schema mode is useful but cannot express the rule that a
non-order must have every other field empty, and there are open reports of
strict mode being ignored by these models. The pydantic layer is the real
guarantee.

**The prompt lives in one constant.** Changes to it show up as a diff in the
commit history, which is the evidence that the changes followed from the errors.

**Scoring normalises case and whitespace, nothing more.** Anything looser is a
judgement call that belongs in the analysis rather than hidden in the scorer.

**The expected `preferred_date` is derived, not typed by hand.** The answer key
contains the raw phrase, and the resolver computes the date from it. The
resolver's own correctness is established separately by thirty unit tests that
do not touch the dataset, so the derivation does not assume what it is trying to
measure. Hand-computing thirty dates would have introduced arithmetic errors
into the answer key itself.

**Requirements are written by hand, not with pip freeze.** Five direct
dependencies I chose, rather than the fifteen or so transitive ones I did not.

## What I left out

The date resolver handles weekday names, today and tomorrow, "in N days",
explicit numeric dates and month names. Anything vaguer is kept verbatim and
left unresolved. It also reads "before monday" and "after monday" as monday,
since it looks for the weekday and ignores the qualifier.

Numeric dates are read day-first, so 28/12 is 28 December. An American reviewer
would read that the other way round.

Exact string matching is harsh on free text. "back glass is shattered" scores as
wrong against "back glass shattered" even though it is not really wrong. The
`fault` number should be read with that in mind.

`urgency` scored 100%, but only four messages contain an explicit urgency
signal. Four examples is not evidence that the field is solved.

The thirty messages are synthetic and written in one sitting, so they are
cleaner and more uniform than real customer mail.

## What I would do next

Replace token overlap with a better relaxed metric. Half-word overlap is crude
and treats every word as equally important; comparing against a small set of
acceptable paraphrases per row, or scoring by meaning, would be fairer.

Have a second person label a sample of the dataset and measure agreement between
the two keys. Several remaining errors look like disagreements about labelling
rather than extraction failures, and without a second labeller there is no way
to tell those apart.

Resolve more date phrases, and let the shop confirm the ones the resolver
rejects rather than leaving them for a phone call.

Grow the dataset and draw the messages from real mail rather than writing them,
since synthetic messages are cleaner and more uniform than real ones.

Add a separate severity field. Urgency records only what the customer said about
timing, which is the right scope for an extraction task, but a shop also wants
to know how serious the fault is. A phone that stays on for a few minutes is
worse than a loose charging port even when neither customer used the word
urgent. That is a judgement about the fault rather than something stated in the
message, so it belongs in its own field with its own labelling rules rather than
being folded into urgency.

## Extras beyond the brief

Sixty-nine unit tests covering the date resolver, every schema guard, the
validation retry, the provider-error fallback and the cache. The extractor tests
use a fake client, so the whole suite runs offline without an API key and a
reviewer can check the behaviour claims without a Groq account.

Response caching keyed on model, prompt and message. The free tier allows one
hundred requests per day, so re-running an unchanged experiment had to be free.
Changing the prompt changes the key and invalidates the cache automatically.

Recovery from provider errors. When the provider rejects its own generation, the
next attempt drops the strict constraint and relies on the pydantic validator
instead. Rate limits are retried with backoff. A row that cannot be extracted is
counted as a failure rather than ending the run.

A second accuracy column that excludes rows where the answer key is empty.

A `needs_date_followup` property distinguishing "no date mentioned" from "date
mentioned but not resolvable".

A relaxed accuracy metric for the free-text fields, reported beside the exact
one, after the comparison run showed that exact matching was understating the
model.

A model comparison. The same dataset and prompt run through gpt-oss-20b and
gpt-oss-120b with a single flag.

## What is mine, and where AI was used

I used an AI assistant throughout, as a pair programmer rather than a code generator. The work was a back-and-forth: I described what I wanted, we talked through the options, I decided, and we drafted and reviewed the code together.

The dataset is mine. I decided the six labelling rules, wrote the answer key for all thirty messages against them, and reviewed every row again before the final run. Where the model and I disagreed I went back to the message and decided which reading was right, and in a few cases I changed my own label rather than the prompt, because the model had read it better than I had. The thirty customer messages themselves I drafted with a language model and then edited. They are synthetic test input, not ground truth, and the answer key for them is mine.

The design decisions are mine, including the ones where I disagreed with the first suggestion put to me. Resolving relative dates against the received date was my call: the original proposal was to leave phrases like "monday" empty, and I argued that throwing away a date the customer had actually given makes the record worse for the shop. The urgency field was my idea, added because some orders are plainly more pressing than others. The rule that the device is recorded as the customer wrote it, brand and descriptors included, is mine. I also challenged whether a severe fault should count as urgent, which is where the separate severity field in the next steps came from.

The error analysis was worked through together. I ran the experiments, we read the mismatches and worked out what the patterns meant, and I chose which changes to make and which findings to report. The two conclusions that shaped the rest of the project came out of that work: that the is_order errors were cascading into three other fields through the schema rule, and that the remaining fault gap was a problem with the metric rather than the model.


