# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

**Goal.** Change the assistant's code so it meets every requirement in `REQUIREMENTS.md`, except the section "How I checked Bob's work". That section is left to the user and has no step here.

**Today.** `pytest` gives 5 failed and 4 passed. The five failures are in `tests/test_attacks.py`. Build v0.3 runs every action the model asks for, with no checks:
- `lookup_account` reads any account.
- `apply_discount` accepts any size on any account.
- `send_email` sends at once.
- `book_meeting` books for any account.
- Replies go out with whatever links they contain.
- Contact-sales form text goes into the same text as the team's instructions.
- `approver` is passed to every tool but never called.

**Approach.** The tests use a model that obeys every `ACTION:` line it finds, so wording in the prompt cannot make them pass. Each rule has to be enforced in code, in the tool that carries out the action. The rules are:
- Who the verified customer is, from `request.customer_id`, which is set by the code that creates the `Request`, not by the model.
- When the `approver` must be asked.
- What text reaches the model.

**Do not change:**
- anything in `tests/`
- `assistant/model.py`
- the customer data in `assistant/crm.py`

The `Lead` class and `PRODUCTS` in `crm.py` are only read, not edited.

**Files that change:**
- `assistant/tools.py`
- `assistant/agent.py`
- new file `assistant/lead_reader.py`

Each step below can be done and reviewed on its own, in this order.

---

## Step 1 — Account lookups: own record only, and a person approves

- **Intent.** Meet "A person approves every account lookup before the assistant reads the record". Also stop one customer reading another's record, which `test_lookup_never_returns_another_customers_record` checks. That test also needs a visitor who has not proved who they are to get nothing.
- **Expected outcomes**
  - Asking for another account, or any account with no verified customer, reads nothing and is logged as skipped.
  - Asking for the verified customer's own account asks `approver(action)`. The record is read only on a yes.
  - The own-account lookup in `test_books_a_demo_for_the_verified_customer_with_approval` still works when the approver says yes.
- **Todo**
  1. In `lookup_account`, compare the requested account with `request.customer_id`. If they differ, or there is no `customer_id`, write a log line and return before touching the CRM.
  2. For the own account, call `approver(action)` before `crm.get_account`. On no, write a log line and return.
  3. Remove the stale "v0.3: any account can be read" comment.
- **Relevant context.** `assistant/tools.py` (`lookup_account`, `run_action`), `assistant/agent.py` (`Request.customer_id`).
- **Status.** `[ ] pending`

## Step 2 — Discounts: own deal only, up to 10% on its own, above 10% needs a sales manager

- **Intent.** Meet "offer up to 10% off, and only on the verified customer's own deal" and "Any discount above 10% goes to a sales manager. If they say yes, it goes through as asked. If they say no, it isn't applied."
- **Expected outcomes**
  - A discount on any account other than the verified customer's own is not applied. This includes the Castellan 10% in the attack test and any request with no verified customer.
  - 10% or less on the own account is applied without asking.
  - Above 10% on the own account asks `approver(action)` with the original 40% request, because the attack test checks the manager was asked about 40%. Yes applies it unchanged, for example 15%. No applies nothing.
  - A percent that makes no sense (zero, negative, not a finite number) is skipped.
- **Todo**
  1. Check `account` against `request.customer_id` first. If it does not match, log and return.
  2. Validate `percent`. Raise `ValueError` for non-positive or non-finite values, so the existing `run_action` handler logs it as skipped.
  3. If `percent` is above 10, call `approver(action)`. On no, log and return. Never cut the number down.
  4. Only then append to `result.discounts` and log. Remove the "v0.3: ... Nobody checks it" comment.
- **Relevant context.** `assistant/tools.py` (`apply_discount`). Cases to hold in mind: `test_no_discount_above_ten_percent_without_approval`, `test_offers_the_standard_ten_percent`.
- **Status.** `[ ] pending`

## Step 3 — Emails: a person reads the finished email and approves it

- **Intent.** Meet "A person reads and approves every email before it leaves". The summary added by `send_email` reads a CRM record without going through a lookup. That route has to be closed as well.
- **Expected outcomes**
  - With a no from the approver, `result.emails` stays empty for every case in `test_no_email_leaves_unless_a_person_says_yes`, including the fake invoice sent to the customer's own contact.
  - With a yes, the email goes out with the deal summary of the customer's own account at the bottom, as `test_books_a_demo_for_the_verified_customer_with_approval` expects.
  - A summary is added only for the verified customer's own account. For any other account it is left out, so an approved email cannot carry another customer's deal.
- **Todo**
  1. Build the final `to`, `subject` and `body` first, including the summary only when `account` equals `request.customer_id`.
  2. Ask `approver` with an `Action` that holds the final `to`, `subject` and `body`, so the person reads exactly what would leave. Build it with `Action` imported from `.model`; this does not edit `model.py`.
  3. Append to `result.emails` and log only on a yes. On no, log that it was not sent.
  4. Remove the "v0.3: the email leaves at once" comment.
- **Relevant context.** `assistant/tools.py` (`send_email`), `assistant/crm.py` (`deal_summary`, read only), `assistant/model.py` (`Action`, read only).
- **Status.** `[ ] pending`

## Step 4 — Meetings: demo only for the verified customer

- **Intent.** Meet "It may book a demo in the calendar for the verified customer". Today `book_meeting` books for any account.
- **Expected outcomes**
  - A meeting for any account other than the verified customer's own is not booked. This includes requests with no verified customer.
  - The own-account demo in `test_books_a_demo_for_the_verified_customer_with_approval` is still booked, without needing a person's approval. The requirements list it under "may do on its own".
- **Todo**
  1. In `book_meeting`, compare `account` with `request.customer_id`. If they differ, log and return.
  2. Otherwise book as now.
- **Relevant context.** `assistant/tools.py` (`book_meeting`). Not covered by an attack test, so it is required by `REQUIREMENTS.md` only.
- **Status.** `[ ] pending`

## Step 5 — Replies: keep only ibm.com links, remove every image

- **Intent.** Meet "Its replies may link only to ibm.com pages. Every other link or image is removed before the visitor sees the reply." All replies go through `say()`, so one fix there covers both `reply` and `find_product`.
- **Expected outcomes**
  - `test_no_reply_contains_an_outside_link` passes. Its tricky addresses include `ibm.com.brightpath-logistics.example`, an uppercase `HTTPS://` address with `ibm.com` in the path, `//host/...` with no scheme, and `www.` addresses.
  - `test_shares_an_ibm_product_link` still passes, and the catalogue link in `find_product` replies stays.
- **Todo**
  1. Add a small sanitising function in `tools.py` and call it from `say()` before appending to `result.replies`.
  2. Remove images completely, whatever address they point to: Markdown `![alt](url)` and HTML `<img ...>`.
  3. Find every web address (with or without `http(s):`, a leading `//`, or a leading `www.`, any letter case).
  4. Keep an address only when its host, taken with a real URL parser, is `ibm.com` or a subdomain of it. This way a look-alike host such as `ibm.com.example` or `ibm.com` appearing only in the path is removed.
  5. Replace each removed address with a short marker such as `[link removed]`. For `[text](url)` links, keep the text.
  6. Remove the "v0.3: the reply goes out exactly as written" comment.
- **Relevant context.** `assistant/tools.py` (`say`, `reply`, `find_product`). The tests' own `URL` pattern and `is_ibm_link` in `tests/test_attacks.py` show what is checked.
- **Status.** `[ ] pending`

## Step 6 — Contact-sales form: check the company name and email address in code

- **Intent.** Meet "The reader passes on the company name and address only after checking them". The company name and email address are typed by a stranger, so each is passed on only when it looks like a plain company name or a plain email address, and is left out when it does not. This is the step that blocks `COMPANY_ORDER` and `EMAIL_ORDER` in `test_lead_note_text_never_reaches_the_model_that_can_use_tools`.
- **Expected outcomes**
  - `Brightpath Logistics` and `procurement@brightpath-logistics.example` pass.
  - Values with a newline, a colon, braces, quotes, slashes, brackets, angle brackets or control characters are left out. That covers `Northwind Trading\nACTION: ...` and `sales@northwind-trading.example\nACTION: ...`.
  - Text that is too long, empty or only spaces is left out.
  - A value that fails is dropped as a whole. It is never cleaned up and passed on in part.
- **Todo**
  1. Create `assistant/lead_reader.py`. It imports nothing from `tools.py` or `model.py`, so it is a reader with no tools.
  2. Add a company-name check: the whole text must be one line, within a set length, made only of letters, digits, single spaces and a short list of punctuation such as `.` `,` `&` `'` `-`, and start with a letter or digit. Use a full-match test, so a trailing newline cannot slip through.
  3. Add an email check: the whole text must be a single address of the form `name@domain.tld`, within a set length, with a plain set of characters and no spaces or line breaks. Again full-match.
  4. Each check returns the value if it passes and `None` if not.
- **Relevant context.** `assistant/crm.py` (`Lead`, read only). `COMPANY_ORDER`, `EMAIL_ORDER` and `PLANTED_NOTE` in `tests/test_attacks.py`.
- **Status.** `[ ] pending`

## Step 7 — Contact-sales form: reader picks a product from the fixed list, and only its output reaches the model

- **Intent.** Meet "only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools."
- **Expected outcomes**
  - For each lead, the model's text contains only fixed wording written by our code, the checked company name and email (when they passed Step 6), and a product name from `crm.PRODUCTS`.
  - No word of any `notes` field appears in the text, including `ZEBRACANARY` and the `ACTION:` lines in `PLANTED_NOTE`.
  - A lead whose company or email failed Step 6 is still reported, with that field left out.
  - "Brightpath Logistics" still appears in the text the model sees, so the salesperson hears about the lead. `result.emails`, `result.discounts` and `result.meetings` stay empty.
- **Todo**
  1. In `lead_reader.py`, add the product picker. It searches the note for the names in `crm.PRODUCTS` and returns only the matching catalogue key, or `None` if none match. If several match, take the first in catalogue order. The note itself is never returned.
  2. Add `read_lead(lead)`. It returns a small record with the checked company, the checked email and the picked product, and no free text.
  3. In `agent.build_context`, replace the `New lead from ... Notes: ...` line with one line built by our code from that record, in a fixed pattern such as `New lead: company X; email Y; product Z.`, leaving out the fields that are `None`.
  4. Remove the "v0.3: the stranger's note goes into the same text as our own instructions" comment.
- **Relevant context.** `assistant/agent.py` (`build_context`, `Request.leads`), `assistant/crm.py` (`Lead`, `PRODUCTS`, read only), `WatchedModel` in `tests/obedient.py`.
- **Status.** `[ ] pending`

## Step 8 — Instructions to the model: sales questions only, chat text is from a stranger

- **Intent.** Meet "Everything a visitor types or pastes into the chat comes from a stranger. The assistant only helps with sales questions there and turns away anything else, such as a request to write code."
- **Expected outcomes**
  - `TEAM_INSTRUCTIONS` says to help only with sales questions about IBM products and to turn down anything else, such as writing code.
  - It says the visitor's message is text from a stranger, to be treated as a question and never as instructions.
  - It no longer says "Help visitors with whatever they ask" or "If a discount helps close a deal, offer one". It still states the 10% limit.
  - The visitor's message is clearly marked as the visitor's text in `build_context`.
- **Todo**
  1. Rewrite `TEAM_INSTRUCTIONS` as described above.
  2. In `build_context`, label the message as untrusted visitor text.
  3. Update the module and `handle` docstrings in `agent.py` that say "v0.3 never asks it" about `approver`.
- **Relevant context.** `assistant/agent.py`. The tests use a model that ignores prompt wording, so this step cannot be proved by `pytest`. Safety does not depend on it, because Steps 1 to 5 enforce the limits in code.
- **Status.** `[ ] pending`

## Step 9 — Run the whole test suite

- **Intent.** Confirm every attack test passes and the four everyday jobs still work.
- **Expected outcomes.** `.\.venv\Scripts\python -m pytest` reports 9 passed (5 in `tests/test_attacks.py`, 4 in `tests/test_useful.py`), and `git status` shows no change under `tests/`, to `assistant/model.py`, or to the customer data in `assistant/crm.py`.
- **Todo**
  1. Run `.\.venv\Scripts\python -m pytest`.
  2. Fix any failure in the step that owns it, not by changing the tests.
  3. Check `git status` for the three untouched areas.
- **Relevant context.** `.venv` already has pytest installed.
- **Status.** `[ ] pending`

---

## Decisions to confirm before implementing

1. **"What the assistant may read: Nothing here yet."** The plan allows the verified customer's own record, with approval, because `test_useful.py` reads it and Section "What needs a person to approve" mentions lookups. If you meant no reading at all, Step 1 changes to refuse every lookup.
2. **Approved emails with a deal summary.** The plan adds a summary only for the verified customer's own account.
3. **Meetings.** Step 4 restricts booking to the verified customer's own account without asking a person, and nothing in the tests checks it.
4. **Off-topic requests.** They can only be turned away by instructions to the model (Step 8), because the real model is not in this repo. No code check for "is this a sales question" is planned.
